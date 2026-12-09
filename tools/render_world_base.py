"""Render a repository-built world with verified per-frame resume and no scene patches."""

import argparse
import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.geography.assets import digest


def main():
    import bpy

    from terra_cantata.adapters.blender.world_lighting import configure_cycles

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, default=ROOT / "artifacts/world-v1/scene-manifest.json")
    p.add_argument("--frames", help="Optional comma-separated native frames for partial review")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    source = json.loads(args.manifest.read_text())
    scene = bpy.context.scene
    out = args.manifest.parent
    if (
        Path(bpy.data.filepath).resolve() != Path(source["source_blend"]).resolve()
        or digest(bpy.data.filepath) != source["blend_sha256"]
    ):
        raise ValueError("Load the exact built world declared by the scene manifest")
    device = configure_cycles(scene, source["plan"]["render"])
    frames = out / ("base-" + source["blend_sha256"][:10])
    frames.mkdir(exist_ok=True)
    target = out / "base-render-status.json"
    status = json.loads(target.read_text()) if target.exists() else {}
    if status.get("blend_sha256") != source["blend_sha256"]:
        status = {}
    count = source["frame_count"]
    status.update(
        status="partial",
        source_blend=source["source_blend"],
        blend_sha256=source["blend_sha256"],
        scene_manifest=str(args.manifest.resolve()),
        frames_directory=str(frames.resolve()),
        frame_count=count,
        fps=source["fps"],
        resolution=source["resolution"],
        device=device,
        rendered=status.get("rendered", {}),
    )

    def valid_png(path):
        if not path.is_file():
            return False
        with path.open("rb") as stream:
            head = stream.read(24)
        return (
            len(head) == 24
            and head[:8] == b"\x89PNG\r\n\x1a\n"
            and struct.unpack(">II", head[16:24]) == tuple(source["resolution"])
        )

    def save():
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(status, indent=2) + "\n")
        temp.replace(target)

    selected = sorted(set(map(int, args.frames.split(",")))) if args.frames else range(1, count + 1)
    if any(not 1 <= f <= count for f in selected):
        raise ValueError("Frame outside source scene")
    scene.render.use_persistent_data = False
    for frame in selected:
        path = frames / f"frame_{frame:04d}.png"
        cached = status["rendered"].get(str(frame))
        if cached and valid_png(path) and digest(path) == cached["sha256"]:
            continue
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        temporary = frames / f"frame_{frame:04d}.partial.png"
        scene.render.filepath = str(temporary)
        start = time.monotonic()
        bpy.ops.render.render(write_still=True)
        if not valid_png(temporary):
            raise ValueError("Rendered frame has incorrect format or dimensions: " + str(temporary))
        temporary.replace(path)
        status["rendered"][str(frame)] = {
            "sha256": digest(path),
            "seconds": time.monotonic() - start,
        }
        save()
        print("WORLD_FRAME_READY", frame, count, flush=True)
    status["status"] = (
        "complete"
        if all(
            str(f) in status["rendered"]
            and valid_png(frames / f"frame_{f:04d}.png")
            and digest(frames / f"frame_{f:04d}.png") == status["rendered"][str(f)]["sha256"]
            for f in range(1, count + 1)
        )
        else "partial"
    )
    save()
    print("WORLD_BASE_READY", status["status"], str(target), flush=True)


if __name__ == "__main__":
    main()
