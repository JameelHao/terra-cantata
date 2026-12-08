"""Compose arrival weather over every original world frame, never over place stills."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageStat

from design_date_studies import ROOT, SIZE, Studies, read, sha256, compile_wheel, photo_date
from terra_cantata.weather.arrival import ArrivalWeatherCue
from terra_cantata.presentation.timeline.quarter_wheel import smooth
from terra_cantata.adapters.preview.daylight import apply_daylight


def checked_image(path, expected_hash, size):
    if sha256(path) != expected_hash:
        raise ValueError(f"Changed rendered input: {path}")
    with Image.open(path) as source:
        if source.size != tuple(size):
            raise ValueError(f"Wrong image dimensions: {path}")
        return source.convert("RGBA")


def composite_opacity(base, layer, opacity):
    if opacity <= 0:
        return
    if opacity >= 1:
        base.alpha_composite(layer)
    else:
        faded = layer.copy()
        faded.putalpha(layer.getchannel("A").point([round(v * opacity) for v in range(256)]))
        base.alpha_composite(faded)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, default=ROOT / "artifacts/cloud-arrival-v2/review-spec.json")
    parser.add_argument("--manifest", type=Path, help="Cloud render manifest; default: arrival weather/latest.json")
    parser.add_argument("--date-manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    directory = args.review.resolve().parent
    args.manifest = args.manifest or Path(read(directory / "weather/latest.json")["manifest"])
    args.date_manifest = args.date_manifest or Path(read(directory / "latest.json")["manifest"])
    args.output = args.output or directory / "alps-arrival-cloud-8s-1440p.mp4"
    review, weather, dates = read(args.review), read(args.manifest), read(args.date_manifest)
    preset = read(review["cloud_preset"])
    if weather["status"] != "complete" or dates["status"] != "complete":
        raise ValueError("Native weather/date renders are incomplete")
    if weather["provenance"]["preset"] != sha256(review["cloud_preset"]):
        raise ValueError("Cloud render has the wrong preset")
    if dates["provenance"]["spec"] != sha256(review["date_spec"]) or Path(dates["spec"]).resolve() != Path(review["date_spec"]).resolve():
        raise ValueError("Date render has the wrong timing")
    project = read(ROOT / "examples/alps-six-stops/project.json")
    bindings = read(ROOT / ".local/asset-bindings.json")
    baseline = read(ROOT / "examples/alps-six-stops/expected-cues.json")
    clip_id = review.get("destination_clip_id", "clip-neuschwanstein")
    clip = baseline["clips"][clip_id]
    cue = ArrivalWeatherCue.from_clip(review.get("destination_place_id", "neuschwanstein"), clip, preset)
    date_spec = read(review["date_spec"])
    fps = Fraction(review["fps"])
    start = Fraction(str(review["source_start"]))
    end = Fraction(str(review["source_end"]))
    count = int((end - start) * fps)
    if (end - start) * fps != count or start * fps != int(start * fps):
        raise ValueError("Excerpt boundaries must fall on original frames")
    if preset["fps"] != fps or date_spec["fps"] != fps or dates["frame_count"] != count:
        raise ValueError("Frame rates or counts disagree")
    if end != cue.departure or not start <= Fraction(str(clip["travel_start"])) < cue.arrival:
        raise ValueError("Include the complete journey and stop before the next departure")
    source_manifest = read(review["base_manifest"])
    if source_manifest["status"] != "complete" or tuple(source_manifest["resolution"]) != SIZE:
        raise ValueError("Incomplete original world render")
    base_directory = Path(source_manifest["frames_directory"])
    places = {p["id"]: p for p in project["places"]}
    assets = {a["id"]: a for a in project["assets"]}
    destination_index = next(i for i, c in enumerate(project["sequence"]["clips"]) if c["id"] == clip_id)
    old, new = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json")).stops[destination_index - 1:destination_index + 1]
    renderer = Studies(ROOT / ".local/date-design/fonts")
    layers = {}
    captures = {}
    for index, stop in ((destination_index - 1, old), (destination_index, new)):
        asset_id = project["sequence"]["clips"][index]["photo_asset_ids"][0]
        photo = Path(bindings["assets"][asset_id])
        if sha256(photo) != assets[asset_id]["sha256"]:
            raise ValueError("Original photograph changed")
        captures[asset_id] = photo_date(photo)
        layers[stop.place_id] = renderer.almanac_layers(photo, stop, index, 6, places[stop.place_id])
    for c in date_spec["cues"]:
        if captures[c["asset_id"]]["date"] != c["date"]:
            raise ValueError("Date does not belong to its photo")
    if date_spec["cues"][1]["settled_at"] != float(cue.arrival - start) + date_spec["turn_seconds"]:
        raise ValueError("Calendar must turn at arrival, before photo reveal")
    crop = date_spec["crop"]
    date_images = {}
    for name in set(dates["frame_map"]):
        frame = str(int(Path(name).stem.split("_")[-1]))
        date_images[name] = checked_image(args.date_manifest.parent / name, dates["rendered"][frame]["sha256"],
                                          (crop[2] - crop[0], crop[3] - crop[1]))
    year_pixels = {im.crop((0, 80, 170, 150)).tobytes() for im in date_images.values()}
    if len(year_pixels) != 1:
        raise ValueError("Unchanged year moves during the date turn")
    weather_directory = Path(weather["frames_directory"])
    weather_paths = []
    coverage = []
    center_coverage = []
    for f in range(weather["frame_count"]):
        path = weather_directory / f"cloud_{f:04d}.png"
        image = checked_image(path, weather["rendered"][str(f)]["sha256"], preset["preview_resolution"])
        coverage.append(ImageStat.Stat(image.getchannel("A")).mean[0] / 255)
        w, h = image.size
        center_coverage.append(ImageStat.Stat(image.getchannel("A").crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))).mean[0] / 255)
        weather_paths.append(path)
    limits = preset.get("coverage", {"peak_min": .96, "peak_max": 1, "end_max": .025, "center_max": 1})
    if coverage[0] != 0 or not limits["peak_min"] <= max(coverage) <= limits["peak_max"] or coverage[-1] > limits["end_max"] or max(center_coverage) > limits["center_max"]:
        raise ValueError("Cloud entry, full coverage or exit failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.stem + ".encoding.mp4")
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
               f"{SIZE[0]}x{SIZE[1]}", "-framerate", str(fps), "-i", "-", "-an", "-vf",
               "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
               "-crf", "15", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
               "-color_range", "tv", "-movflags", "+faststart", "-frames:v", str(count), str(temporary)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    frames = []
    wash = Image.new("RGBA", SIZE, (246, 242, 233, 34))
    old_layers, new_layers = layers[old.place_id], layers[new.place_id]
    try:
        for frame in range(count):
            time = start + Fraction(frame, 1) / fps
            source_frame = int(start * fps) + frame + 1
            path = base_directory / f"frame_{source_frame:04d}.png"
            with Image.open(path) as source:
                image = source.convert("RGBA")
            if image.size != SIZE:
                raise ValueError("Original world frame has incorrect dimensions")
            state = cue.evaluate(time)
            weather_frame, cloud = None, None
            if state.weather_time is not None:
                weather_frame = int(state.weather_time * fps)
                with Image.open(weather_paths[weather_frame]) as weather_source:
                    cloud = weather_source.convert("RGBA").resize(SIZE, Image.Resampling.LANCZOS)
                if "daylight" in preset:
                    image = apply_daylight(image, cloud, preset["daylight"], float(state.weather_time))
            image.alpha_composite(wash)
            old_opacity = 1 - smooth((time - old.photo_end) / (old.photo_exit - old.photo_end))
            caption_opacity = smooth((time - cue.arrival) / Fraction(2, 5))
            for key in ("photo", "caption"):
                composite_opacity(image, old_layers[key], old_opacity)
            composite_opacity(image, new_layers["photo"], state.photo_opacity)
            composite_opacity(image, new_layers["caption"], caption_opacity)
            image.alpha_composite(new_layers["chrome"])
            image.alpha_composite(date_images[dates["frame_map"][frame]], tuple(crop[:2]))
            if cloud is not None:
                image.alpha_composite(cloud)
            frames.append({"frame": frame, "source_frame": source_frame, "source_sha256": sha256(path),
                           "source_seconds": float(time), "weather_frame": weather_frame,
                           "photo_opacity": round(state.photo_opacity, 6), "old_photo_opacity": round(old_opacity, 6),
                           "weather_place_id": state.place_id if weather_frame is not None else None})
            process.stdin.write(image.convert("RGB").tobytes())
            if (frame + 1) % 24 == 0:
                print("ARRIVAL_ASSEMBLY_PROGRESS", frame + 1, count, flush=True)
    except BaseException:
        process.kill(); process.wait()
        raise
    finally:
        process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError("FFmpeg failed to encode arrival review")
    travel = [f for f in frames if clip["travel_start"] <= f["source_seconds"] < float(cue.arrival)]
    if any(f["weather_frame"] is not None or f["photo_opacity"] or f["old_photo_opacity"] for f in travel):
        raise ValueError("The original flight is obscured by weather or photos")
    import math
    expected = list(range(math.ceil(Fraction(str(clip["travel_start"])) * fps) + 1, math.ceil(cue.arrival * fps) + 1))
    if [f["source_frame"] for f in travel] != expected:
        raise ValueError("Original travel frames were skipped or reordered")
    decode = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(temporary), "-vf",
        "blackdetect=d=0.04:pix_th=0.10:pic_th=0.98", "-an", "-f", "null", "-"], check=True, capture_output=True, text=True)
    if "black_start:" in decode.stderr:
        raise ValueError("Unexpected black interval")
    metadata = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,avg_frame_rate,nb_frames,duration", "-of", "json", str(temporary)], text=True))["streams"][0]
    if (metadata["width"], metadata["height"]) != SIZE or Fraction(metadata["avg_frame_rate"]) != fps or int(metadata["nb_frames"]) != count:
        raise ValueError("Encoded output does not match the review")
    temporary.replace(args.output)
    receipt = {"status": "complete", "video": str(args.output.resolve()), "sha256": sha256(args.output), "metadata": metadata,
        "kind": "Continuous original route, arrival flag, destination cloud/photo reveal",
        "source_seconds": [float(start), float(end)], "source_frames": [frames[0]["source_frame"], frames[-1]["source_frame"]],
        "world_policy": review["world_policy"], "review_spec_sha256": sha256(args.review),
        "cloud_native_resolution": preset["preview_resolution"], "weather_fingerprint": weather["fingerprint"],
        "date_fingerprint": dates["fingerprint"], "source_base_manifest_sha256": sha256(review["base_manifest"]),
        "cloud_start_after_arrival": float(cue.cloud_start - cue.arrival), "weather_place_id": cue.place_id,
        "preserved_travel_frames": len(travel), "weather_frames_during_travel": 0,
        "unique_year_crops": len(year_pixels), "full_decode": "passed", "black_intervals": 0,
        "cloud_coverage_peak": max(coverage), "cloud_coverage_end": coverage[-1], "center_coverage_peak": max(center_coverage),
        "daylight": preset.get("daylight"),
        "scope": "Original camera, route and flag animation preserved at original speed. Cached Cycles world plus new 3D foreground and optional screen-space light study. Full movie not replaced.",
        "frame_map": frames}
    args.output.with_suffix(".json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in receipt.items() if k != "frame_map"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
