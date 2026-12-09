"""Render a resumable weather design pass, without changing the original film."""

import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.adapters.blender.cloud_passage import build_cloud_scene


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def valid_png(path, size):
    if not path.is_file() or path.stat().st_size < 45:
        return False
    with path.open("rb") as file:
        header = file.read(24)
        if header[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", header[16:24]) != tuple(size):
            return False
        file.seek(-12, 2)
        return file.read()[4:8] == b"IEND"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preset", type=Path, default=ROOT / "presets/cloud-passage.v1.json")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/cloud-passage-v1")
    parser.add_argument("--proof-frames", help="Zero-based comma-separated proof frames")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    spec = json.loads(args.preset.read_text())
    provenance = {
        "preset": digest(args.preset),
        "renderer": digest(__file__),
        "blender": bpy.app.version_string,
        "adapter": digest(ROOT / "src/terra_cantata/adapters/blender/cloud_passage.py"),
        "motion": digest(ROOT / "src/terra_cantata/weather/cloud_passage.py"),
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    directory = args.out.resolve() / ("weather-" + fingerprint[:12])
    directory.mkdir(parents=True, exist_ok=True)
    scene_path = directory / "cloud-passage.blend"
    manifest = directory / "manifest.json"
    previous = json.loads(manifest.read_text()) if manifest.exists() else {}
    if scene_path.exists() and previous.get("scene_sha256") == digest(scene_path):
        bpy.ops.wm.open_mainfile(filepath=str(scene_path))
        scene = bpy.context.scene
    else:
        scene = build_cloud_scene(spec)
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))
    count = round(spec["duration"] * spec["fps"])
    selected = (
        list(range(count))
        if not args.proof_frames
        else sorted({int(f) for f in args.proof_frames.split(",")})
    )
    if any(f < 0 or f >= count for f in selected):
        raise ValueError("Requested frame outside study")
    report = {
        "status": "rendering",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "spec": spec,
        "scene": str(scene_path),
        "scene_sha256": digest(scene_path),
        "frames_directory": str(directory),
        "frame_count": count,
        "rendered": previous.get("rendered", {}),
    }
    write(manifest, report)
    write(args.out / "latest.json", {"manifest": str(manifest)})
    for index, frame in enumerate(selected, 1):
        path = directory / f"cloud_{frame:04d}.png"
        if not valid_png(path, spec["preview_resolution"]) or report["rendered"].get(
            str(frame), {}
        ).get("sha256") != digest(path):
            scene.frame_set(frame + 1)
            bpy.context.view_layer.update()
            temporary = directory / f"rendering_{frame:04d}.png"
            scene.render.filepath = str(temporary)
            started = time.monotonic()
            bpy.ops.render.render(write_still=True)
            if not valid_png(temporary, spec["preview_resolution"]):
                raise RuntimeError("Invalid Blender weather render")
            temporary.replace(path)
            report["rendered"][str(frame)] = {
                "seconds": round(time.monotonic() - started, 3),
                "sha256": digest(path),
            }
            write(manifest, report)
        print("CLOUD_PASSAGE_PROGRESS", index, len(selected), "sample", frame, flush=True)
    report["status"] = (
        "complete"
        if all(
            valid_png(directory / f"cloud_{f:04d}.png", spec["preview_resolution"])
            for f in range(count)
        )
        else "proofs_complete"
    )
    write(manifest, report)
    print("CLOUD_PASSAGE_READY", str(manifest), flush=True)


if __name__ == "__main__":
    main()
