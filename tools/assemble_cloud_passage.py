"""Composite the weather pass over the accepted almanac motion study."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--background", type=Path, default=ROOT / "artifacts/almanac-motion-v1/alps-almanac-date-roll-8s-1440p.mp4")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/cloud-passage-v1/alps-cloud-passage-6s.mp4")
    args = parser.parse_args()
    report = json.loads(args.manifest.read_text()); spec = report["spec"]
    if report["status"] != "complete":
        raise ValueError("Weather frames are incomplete")
    if spec["duration"] != 6 or spec["fps"] != 24 or spec["date_transition"] != [2.2, 3.0]:
        raise ValueError("This assembly is the six-second Hallstatt/Germany design study")
    background_receipt = json.loads(args.background.with_suffix(".json").read_text())
    if digest(args.background) != background_receipt["sha256"]:
        raise ValueError("Accepted almanac source has changed")
    directory = Path(report["frames_directory"])
    coverage = []
    for frame in range(report["frame_count"]):
        path = directory / f"cloud_{frame:04d}.png"
        if digest(path) != report["rendered"][str(frame)]["sha256"]:
            raise ValueError(f"Weather frame changed: {frame}")
        with Image.open(path) as source:
            if source.size != tuple(spec["preview_resolution"]):
                raise ValueError("Wrong weather frame dimensions")
            alpha = source.convert("RGBA").getchannel("A")
            histogram = alpha.histogram(); pixels = source.width * source.height
            coverage.append({"frame": frame, "mean_alpha": round(ImageStat.Stat(alpha).mean[0] / 255, 6),
                             "opaque_fraction": round(sum(histogram[250:]) / pixels, 6)})
    if coverage[0]["mean_alpha"] != 0 or max(c["mean_alpha"] for c in coverage) < .96:
        raise ValueError("Clouds must enter from outside and fill the screen at the transition")
    if coverage[-1]["mean_alpha"] > .025:
        raise ValueError("Cloud passage has not cleared the final photograph")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.stem + ".encoding.mp4")
    width, height = spec["output_resolution"]
    # Accepted source seconds 3–8 contain Hallstatt → Germany. Hold its final
    # frame for one more second so the new snowfall has time to become readable.
    filters = (f"[0:v]setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=1[base];"
               f"[1:v]scale={width}:{height}:flags=lanczos,format=rgba[weather];"
               "[base][weather]overlay=shortest=1:format=auto:alpha=straight,"
               "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[video]")
    command = ["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", str(args.background),
               "-framerate", str(spec["fps"]), "-start_number", "0", "-i", str(directory / "cloud_%04d.png"),
               "-filter_complex", filters, "-map", "[video]", "-an", "-frames:v", str(report["frame_count"]),
               "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(temporary)]
    subprocess.run(command, check=True)
    decode = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(temporary), "-vf",
        "blackdetect=d=0.04:pix_th=0.10:pic_th=0.98", "-an", "-f", "null", "-"], check=True, capture_output=True, text=True)
    if "black_start:" in decode.stderr:
        raise ValueError("Unexpected black interval in the cloud study")
    metadata = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,avg_frame_rate,nb_frames,duration", "-of", "json", str(temporary)], text=True))["streams"][0]
    if (metadata["width"], metadata["height"]) != (width, height) or metadata["avg_frame_rate"] != "24/1" or int(metadata["nb_frames"]) != report["frame_count"]:
        raise ValueError("Wrong output dimensions, frame rate, or frame count")
    temporary.replace(args.output)
    receipt = {"status": "complete", "video": str(args.output.resolve()), "sha256": digest(args.output),
        "kind": "3D volumetric cloud passage design study over accepted almanac footage", "metadata": metadata,
        "cloud_native_resolution": spec["preview_resolution"], "source_fingerprint": report["fingerprint"],
        "source_manifest": str(args.manifest.resolve()), "background_sha256": background_receipt["sha256"],
        "background_source_seconds": [3, 8], "background_end_hold_seconds": 1,
        "full_decode": "passed", "black_intervals": 0,
        "coverage_start": coverage[0], "coverage_peak": max(coverage, key=lambda c:c["mean_alpha"]),
        "coverage_end": coverage[-1], "coverage_per_frame": coverage,
        "weather_basis": spec["snow"]["basis"],
        "scope": "New foreground volume and snowfall pass; no full-route rerender or new terrain cloud-shadow pass."}
    args.output.with_suffix(".json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k:v for k,v in receipt.items() if k != "coverage_per_frame"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
