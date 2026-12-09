"""Place synchronized weather studies side by side without changing either edit."""

import argparse
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from design_date_studies import ROOT, read, sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/fair-weather-v1")
    args = parser.parse_args()
    clips = [
        args.out / "sunny/alps-sunny-arrival-6s-1440p.mp4",
        args.out / "partly-cloudy/alps-partly-cloudy-arrival-6s-1440p.mp4",
    ]
    reports = [read(p.with_suffix(".json")) for p in clips]
    for path, report in zip(clips, reports):
        if sha256(path) != report["sha256"] or report["full_decode"] != "passed":
            raise ValueError("A weather source changed or failed validation")
    keys = ("source_frame", "source_sha256", "source_seconds", "photo_opacity")
    maps = [[tuple(f[k] for k in keys) for f in r["frame_map"]] for r in reports]
    if maps[0] != maps[1]:
        raise ValueError("Weather comparisons must use the same camera frames and photo cues")
    title = Image.new("RGB", (2560, 80), "#f6f2e9")
    draw = ImageDraw.Draw(title)
    font = ImageFont.truetype(str(ROOT / ".local/date-design/fonts/SpaceGrotesk.ttf"), 34)
    for x, text in ((32, "Sunny · Light builds"), (1312, "Partly cloudy · Moving shadows")):
        draw.text((x, 23), text, font=font, fill="#253531", anchor="lt")
    title_path = args.out / "comparison-heading.png"
    title.save(title_path)
    output = args.out / "alps-fair-weather-comparison-6s.mp4"
    temporary = output.with_name(output.stem + ".encoding.mp4")
    filters = "[1:v]scale=1280:720:flags=lanczos[a];[2:v]scale=1280:720:flags=lanczos[b];[a][b]hstack=inputs=2[pair];[0:v][pair]vstack=inputs=2,format=yuv420p[v]"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-loop",
            "1",
            "-framerate",
            "24",
            "-i",
            str(title_path),
            "-i",
            str(clips[0]),
            "-i",
            str(clips[1]),
            "-filter_complex",
            filters,
            "-map",
            "[v]",
            "-an",
            "-frames:v",
            "144",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-preset",
            "medium",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-movflags",
            "+faststart",
            str(temporary),
        ],
        check=True,
    )
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(temporary),
            "-vf",
            "blackdetect=d=0.04:pix_th=0.1:pic_th=0.98",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if "black_start:" in result.stderr:
        raise ValueError("Black interval in comparison")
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
        metadata["width"] != 2560
        or metadata["height"] != 800
        or int(metadata["nb_frames"]) != 144
        or metadata["avg_frame_rate"] != "24/1"
    ):
        raise ValueError("Unexpected comparison dimensions or duration")
    temporary.replace(output)
    receipt = {
        "video": str(output.resolve()),
        "sha256": sha256(output),
        "metadata": metadata,
        "synchronized_source_frames": len(maps[0]),
        "sources": [r["sha256"] for r in reports],
        "full_decode": "passed",
        "black_intervals": 0,
    }
    output.with_suffix(".json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
