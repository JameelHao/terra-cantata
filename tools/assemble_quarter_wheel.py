"""Composite existing Cycles frames with the new Blender presentation layer."""

import argparse
import hashlib
import json
import math
import struct
import subprocess
from fractions import Fraction
from pathlib import Path


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start", default="0")
    parser.add_argument("--end")
    args = parser.parse_args()
    report = json.loads(args.manifest.read_text())
    fps = Fraction(report["fps"])
    start = Fraction(args.start)
    end = Fraction(args.end) if args.end is not None else Fraction(report["plan"]["duration"])
    if not 0 <= start < end <= Fraction(report["plan"]["duration"]):
        raise ValueError("Invalid assembly range")
    first, stop = math.ceil(start * fps) + 1, math.ceil(end * fps) + 1
    count = stop - first
    layers = [Path(report[key]) for key in ("base_frames_directory", "frames_directory")]
    for layer in layers:
        for frame in range(first, stop):
            path = layer / f"frame_{frame:04d}.png"
            with path.open("rb") as file:
                header = file.read(24)
                if header[:8] != bytes((137, 80, 78, 71, 13, 10, 26, 10)) or struct.unpack(
                    ">II", header[16:24]
                ) != tuple(report["resolution"]):
                    raise ValueError(f"Invalid input frame: {path}")
                file.seek(-12, 2)
                if file.read()[4:8] != b"IEND":
                    raise ValueError(f"Incomplete input frame: {path}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.stem + ".encoding.mp4")
    command = ["ffmpeg", "-v", "error", "-y"]
    for layer in layers:
        command += [
            "-framerate",
            str(fps),
            "-start_number",
            str(first),
            "-i",
            str(layer / "frame_%04d.png"),
        ]
    command += [
        "-filter_complex",
        "[0:v][1:v]overlay=shortest=1:format=auto:alpha=straight,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-frames:v",
        str(count),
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
        str(temporary),
    ]
    subprocess.run(command, check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(temporary), "-f", "null", "-"], check=True)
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
        (metadata["width"], metadata["height"]) != tuple(report["resolution"])
        or Fraction(metadata["avg_frame_rate"]) != fps
        or int(metadata["nb_frames"]) != count
    ):
        raise ValueError("Encoded video does not match requested frame count or resolution")
    temporary.replace(args.output)
    receipt = {
        "status": "complete",
        "video": str(args.output.resolve()),
        "sha256": digest(args.output),
        "source_manifest": str(args.manifest.resolve()),
        "source_fingerprint": report["fingerprint"],
        "source_seconds": [str(start), str(end)],
        "frames": count,
        "full_decode": "passed",
        "metadata": metadata,
    }
    args.output.with_suffix(".json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
