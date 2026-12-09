"""CPU design preview over a verified V1 overlay cache, without starting Blender.

This cropped-cache composition is intentionally a preview, not a production
render. The old top-left HUD rectangle is cleared; all pixels outside it are
retained. The manifest records this limitation and the exact source cache.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.adapters.preview.combination_wheel import CombinationPreview
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel, plan_summary, seconds


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--theme", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--cached-overlay-manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", default="25")
    parser.add_argument("--end", default="35")
    parser.add_argument("--proof-frames", help="One-based Blender frame numbers")
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text())
    project, theme, fonts, source = map(
        read, (args.project, args.theme, args.fonts, args.cached_overlay_manifest)
    )
    plan = compile_wheel(project, theme)
    expected_cache = "719d5c78cc972dc5c6639936727aa92ce69b58a27ac69aad6b1f633d81090aa8"
    if source["fingerprint"] != expected_cache or source["provenance"]["project_sha256"] != digest(
        args.project
    ):
        raise ValueError("CPU preview requires the reviewed V1 six-stop overlay cache")
    start, end = seconds(args.start), seconds(args.end)
    if not 0 <= start < end <= plan.duration:
        raise ValueError("Invalid preview interval")
    requested = (
        sorted(set(map(int, args.proof_frames.split(","))))
        if args.proof_frames
        else list(range(math.ceil(start * plan.fps) + 1, math.ceil(end * plan.fps) + 1))
    )
    if not requested or min(requested) < 1 or max(requested) > plan.frame_count:
        raise ValueError("Invalid proof frames")
    source_frames = Path(source["frames_directory"])
    for frame in requested:
        if not (source_frames / f"frame_{frame:04d}.png").is_file():
            raise ValueError(f"Missing cached overlay frame: {frame}")
    provenance = {
        "renderer": "CPU design preview; not a Blender scene render",
        "project": digest(args.project),
        "theme": digest(args.theme),
        "source_overlay_manifest": digest(args.cached_overlay_manifest),
        "fonts": {role: digest(Path(path).expanduser()) for role, path in fonts.items()},
        "code": {
            str(path.relative_to(ROOT)): digest(path)
            for path in sorted((ROOT / "src").rglob("*.py"))
        },
        "script": digest(__file__),
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    directory = args.out / ("cpu-preview-" + fingerprint[:12])
    frames = directory / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    renderer = CombinationPreview(plan, theme, fonts)
    cleared = (24, 24, 868, 424)
    for index, frame in enumerate(requested, 1):
        with Image.open(source_frames / f"frame_{frame:04d}.png") as cached:
            overlay = cached.convert("RGBA")
        overlay.paste((0, 0, 0, 0), cleared)
        overlay.alpha_composite(renderer.render(frame - 1))
        path = frames / f"frame_{frame:04d}.png"
        temporary = path.with_suffix(".tmp.png")
        overlay.save(temporary, compress_level=2)
        temporary.replace(path)
        if index % 24 == 0 or index == len(requested):
            print(
                json.dumps({"completed": index, "requested": len(requested), "frame": frame}),
                flush=True,
            )
    report = {
        "status": "requested_preview_frames_complete",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "frames_directory": str(frames.resolve()),
        "base_frames_directory": source["base_frames_directory"],
        "resolution": [plan.width, plan.height],
        "fps": str(plan.fps),
        "frame_count": plan.frame_count,
        "requested_frames": requested,
        "plan": plan_summary(plan),
        "cleared_cache_rectangle": cleared,
        "limitations": "CPU presentation preview. Cached V1 HUD rectangle cleared; this is not validation of the new Blender adapter.",
    }
    manifest = directory / "manifest.json"
    manifest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    (args.out / "latest.json").write_text(
        json.dumps({"manifest": str(manifest.resolve()), "fingerprint": fingerprint}, indent=2)
        + "\n"
    )
    print(str(manifest.resolve()), flush=True)


if __name__ == "__main__":
    main()
