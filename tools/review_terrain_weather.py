"""Verify restored Maggiore terrain clouds in the encoded layered preview.

This regression uses two small cloud regions outside the photo/typography.
It compares the actual MP4 pixels with both the weathered and cloudless Cycles
sources, under the same 2D lighting. Provenance alone cannot prove visibility.
"""

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from design_date_studies import ROOT, SIZE, read, sha256
from terra_cantata.adapters.preview.daylight import apply_daylight


REGIONS = {
    "terrain_cloud_left": (0.325, 0.22, 0.42, 0.35),
    "terrain_cloud_upper": (0.51, 0.085, 0.62, 0.205),
}


def lighting(image, clouds, preset, time):
    if time >= 0:
        image = apply_daylight(image, clouds, preset["daylight"], time)
    image.alpha_composite(Image.new("RGBA", SIZE, (246, 242, 233, 34)))
    return image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--review", type=Path, default=ROOT / "artifacts/terrain-weather-v2/review-spec.json"
    )
    parser.add_argument(
        "--video",
        type=Path,
        default=ROOT / "artifacts/terrain-weather-v2/alps-terrain-weather-v2-6s-1440p.mp4",
    )
    args = parser.parse_args()
    review, receipt = read(args.review), read(args.video.with_suffix(".json"))
    if (
        sha256(args.video) != receipt["sha256"]
        or sha256(args.review) != receipt["review_spec_sha256"]
    ):
        raise ValueError("Preview or its inputs changed")
    if review["destination_place_id"] != "lake-maggiore":
        raise ValueError("These visibility regions apply to the Maggiore regression only")
    out = args.video.parent
    world = read(review["base_manifest"])
    bindings = read(ROOT / ".local/asset-bindings.json")
    clear = read(Path(bindings["legacy_root"]) / "renders/production-v11-2/base-render-status.json")
    if world["blend_sha256"] == clear["blend_sha256"]:
        raise ValueError("The restored world is still the cloudless base")
    preset = read(review["cloud_preset"])
    rendered = {
        name: read(read(review["layers"][name]["latest"])["manifest"])
        for name in ("background", "foreground")
    }
    frames = [36, 66, 88, 96, 114, 126]
    visible_frames = {66, 114, 126}
    captions = [
        "01  Original geographic flight",
        "02  Arrived: clouds over the terrain",
        "03  Near clouds enter / photo behind",
        "04  Photo between cloud depths",
        "05  Passage clears: native clouds remain",
        "06  Terrain weather + photo + 2D light",
    ]
    sheet = Image.new("RGB", (1920, 792), "#172224")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=18)
    checks = []
    for position, frame in enumerate(frames):
        path = out / f"encoded_{frame:04d}.png"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(args.video),
                "-vf",
                f"select=eq(n\\,{frame})",
                "-frames:v",
                "1",
                "-update",
                "1",
                str(path),
            ],
            check=True,
        )
        with Image.open(path) as source:
            actual = source.convert("RGB")
        x, y = position % 3 * 640, position // 3 * 396
        draw.text((x + 12, y + 9), captions[position], font=font, fill="#eeeade")
        sheet.paste(actual.resize((640, 360), Image.Resampling.LANCZOS), (x, y + 36))
        if frame not in visible_frames:
            continue
        record = receipt["frame_map"][frame]
        source_frame = record["source_frame"]
        relative = record["source_seconds"] - review["cue"]["cloud_start"]
        cloud_layers = []
        if record["weather_frame"] is not None:
            for name in ("background", "foreground"):
                with Image.open(
                    Path(rendered[name]["frames_directory"])
                    / f"cloud_{record['weather_frame']:04d}.png"
                ) as source:
                    cloud_layers.append(
                        source.convert("RGBA").resize(SIZE, Image.Resampling.LANCZOS)
                    )
        else:
            cloud_layers = [Image.new("RGBA", SIZE), Image.new("RGBA", SIZE)]
        predictions = []
        for manifest in (world, clear):
            with Image.open(
                Path(manifest["frames_directory"]) / f"frame_{source_frame:04d}.png"
            ) as source:
                predictions.append(
                    lighting(source.convert("RGBA"), cloud_layers[0], preset, relative).convert(
                        "RGB"
                    )
                )
        for name, region in REGIONS.items():
            box = tuple(round(value * SIZE[i % 2]) for i, value in enumerate(region))
            expected, cloudless = [
                np.asarray(image.crop(box), dtype=np.float32) for image in predictions
            ]
            pixels = np.asarray(actual.crop(box), dtype=np.float32)
            mask = np.abs(expected - cloudless).mean(axis=2) > 14
            if mask.sum() < 500:
                raise ValueError(f"Too few cloud pixels in {name} at {frame}")
            alpha = Image.new("RGBA", SIZE)
            for layer in cloud_layers:
                alpha.alpha_composite(layer)
            overlay_alpha = float(np.asarray(alpha.getchannel("A").crop(box)).mean() / 255)
            native_error = float(np.abs(pixels - expected)[mask].mean())
            cloudless_error = float(np.abs(pixels - cloudless)[mask].mean())
            if overlay_alpha > 0.01 or native_error > 5 or cloudless_error <= native_error * 3 + 8:
                raise ValueError(
                    f"Native terrain cloud is absent or hidden: {name}, frame {frame}, "
                    f"native error={native_error:.3f}, cloudless error={cloudless_error:.3f}, alpha={overlay_alpha:.4f}"
                )
            checks.append(
                {
                    "output_frame": frame,
                    "source_frame": source_frame,
                    "source_seconds": record["source_seconds"],
                    "region": name,
                    "visible_cloud_pixels": int(mask.sum()),
                    "camera_cloud_alpha": round(overlay_alpha, 6),
                    "encoded_error_to_native_world": round(native_error, 3),
                    "encoded_error_to_cloudless_world": round(cloudless_error, 3),
                }
            )
    storyboard = out / "terrain-weather-v2-storyboard.jpg"
    sheet.save(storyboard, quality=93)
    report = {
        "status": "passed",
        "video_sha256": receipt["sha256"],
        "review_spec_sha256": sha256(args.review),
        "native_world_scene_sha256": world["blend_sha256"],
        "cloudless_scene_sha256": clear["blend_sha256"],
        "checks": checks,
        "sampled_frames": frames,
        "storyboard": str(storyboard),
        "scope": "Two native terrain clouds visible before the camera-space passage and after it clears, beside the photo; checked against actual encoded pixels",
    }
    (out / "terrain-weather-visibility.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
