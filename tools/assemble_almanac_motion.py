"""Composite the Blender date pass with A's three photo/layout study plates."""

import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.presentation.timeline.date_wheel import plan_from_spec
from terra_cantata.presentation.timeline.quarter_wheel import smooth


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.manifest.read_text())
    spec = json.loads(Path(report["spec"]).read_text())
    if report["status"] != "complete" or digest(report["spec"]) != report["provenance"]["spec"]:
        raise ValueError("Date render is incomplete or uses an outdated spec")
    plan = plan_from_spec(spec)
    directory = args.manifest.parent
    date_frames = {}
    for name in set(report["frame_map"]):
        path = directory / name
        frame = str(int(path.stem.split("_")[-1]))
        if report["rendered"][frame]["sha256"] != digest(path):
            raise ValueError(f"Rendered date frame changed: {path}")
        image = Image.open(path).convert("RGBA")
        if image.size != (spec["crop"][2] - spec["crop"][0], spec["crop"][3] - spec["crop"][1]):
            raise ValueError("Invalid rendered crop size")
        date_frames[name] = image

    def crop_hash(image, box):
        return hashlib.sha256(image.crop(box).tobytes()).hexdigest()

    years = {crop_hash(im, (0, 80, 170, 150)) for im in date_frames.values()}
    months_during_day = {
        crop_hash(date_frames[report["frame_map"][f]], (230, 80, 320, 150)) for f in range(73)
    }
    tens_during_day = {
        crop_hash(date_frames[report["frame_map"][f]], (400, 0, 520, 178)) for f in range(73)
    }
    day_turns = {
        crop_hash(date_frames[report["frame_map"][f]], (520, 0, 656, 178)) for f in range(53, 72)
    }
    if len(years) != 1 or len(months_during_day) != 1 or len(tens_during_day) != 1:
        raise ValueError("An unchanged date glyph moves or flickers in the Blender pass")
    if len(day_turns) < 12:
        raise ValueError("Day transition did not produce enough distinct rendered poses")
    plates = []
    for cue in spec["cues"]:
        if digest(cue["plate"]) != cue["plate_sha256"]:
            raise ValueError("Photo/layout plate changed")
        plates.append(Image.open(cue["plate"]).convert("RGBA"))
        if plates[-1].size != tuple(spec["resolution"]):
            raise ValueError("Invalid plate size")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.stem + ".encoding.mp4")
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        f"{spec['resolution'][0]}x{spec['resolution'][1]}",
        "-framerate",
        str(plan.fps),
        "-i",
        "-",
        "-an",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "15",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_range",
        "tv",
        "-movflags",
        "+faststart",
        "-frames:v",
        str(plan.frame_count),
        str(temporary),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        for frame in range(plan.frame_count):
            time = Fraction(frame, 1) / plan.fps
            index = 0
            for next_index, cue in enumerate(plan.cues[1:], 1):
                if time >= cue.settled_at:
                    index = next_index
            image = plates[index].copy()
            if index + 1 < len(plan.cues):
                upcoming = plan.cues[index + 1]
                amount = smooth(
                    (time - upcoming.settled_at + plan.turn_seconds) / plan.turn_seconds
                )
                if amount:
                    image = Image.blend(image, plates[index + 1], amount)
            image.alpha_composite(date_frames[report["frame_map"][frame]], tuple(spec["crop"][:2]))
            process.stdin.write(image.convert("RGB").tobytes())
            if frame in (0, 62, 72, 134, 144):
                image.convert("RGB").save(
                    args.output.parent / f"motion-proof-{frame:03d}.jpg", quality=95
                )
            if (frame + 1) % 48 == 0:
                print("ASSEMBLY_PROGRESS", frame + 1, plan.frame_count, flush=True)
    except BaseException:
        process.kill()
        process.wait()
        raise
    finally:
        process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError("FFmpeg failed to encode the animation")
    decode = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(temporary),
            "-vf",
            "blackdetect=d=0.04:pix_th=0.10:pic_th=0.98",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if "black_start:" in decode.stderr:
        raise ValueError("Unexpected black interval in preview")
    metadata = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,avg_frame_rate,nb_frames,duration",
                "-of",
                "json",
                str(temporary),
            ],
            text=True,
        )
    )["streams"][0]
    if (
        (metadata["width"], metadata["height"]) != tuple(spec["resolution"])
        or Fraction(metadata["avg_frame_rate"]) != plan.fps
        or int(metadata["nb_frames"]) != plan.frame_count
    ):
        raise ValueError("Encoded movie dimensions, rate or frame count are incorrect")
    temporary.replace(args.output)
    receipt = {
        "status": "complete",
        "kind": spec["kind"],
        "renderer": "Blender EEVEE independent glyph rotors",
        "video": str(args.output.resolve()),
        "sha256": digest(args.output),
        "metadata": metadata,
        "source_manifest": str(args.manifest.resolve()),
        "source_fingerprint": report["fingerprint"],
        "full_decode": "passed",
        "black_intervals": 0,
        "pixel_checks": {
            "unique_year_crops": len(years),
            "unique_month_crops_during_day_turn": len(months_during_day),
            "unique_day_tens_crops_during_day_turn": len(tens_during_day),
            "distinct_day_turn_poses": len(day_turns),
        },
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
