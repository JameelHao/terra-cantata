"""Blender entry: build the complete world directly from verified geography."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.geography.assets import contained, digest


def geographic_image_digests():
    import bpy
    import numpy as np

    result = {}
    for name in ("Shared geographic fields", "LOD independent terrain normals"):
        image = bpy.data.images[name]
        assert image.packed_file and image.is_float, ("Unpacked geographic image", name)
        pixels = np.empty(len(image.pixels), dtype=np.float32)
        image.pixels.foreach_get(pixels)
        result[name] = hashlib.sha256(pixels.tobytes()).hexdigest()
    return result


def inspect_world(built, cfg):
    import bpy
    import numpy as np
    from bpy_extras.object_utils import world_to_camera_view

    scene = built["scene"]
    fps = cfg["fps"]
    frames = {1, cfg["frame_count"], round(22 * fps) + 1}
    for stop in cfg["stops"]:
        boundary = int(np.ceil(stop["arrival"] * fps - 1e-9)) + 1
        frames.update([max(1, boundary - 1), boundary, min(cfg["frame_count"], boundary + 12)])
    rows = []
    for frame in sorted(f for f in frames if f <= cfg["frame_count"]):
        scene.frame_set(frame)
        bpy.context.view_layer.update()
        t = (frame - 1) / fps
        levels = [o for o in built["terrain"]["levels"] if not o.hide_render]
        assert len(levels) == 1, ("LOD overlap/gap", frame, len(levels))
        actual = []
        for flag in built["flags"]:
            stop = cfg["stops"][flag["index"]]
            visible = all(not obj.hide_render for obj in flag["children"])
            assert visible == (t >= stop["arrival"]), (
                "Flag arrival/persistence",
                frame,
                stop["id"],
            )
            if visible:
                actual.append(stop["id"])
        for material in built["terrain"]["materials"]:
            value = (
                material.node_tree.nodes["Shared winter to spring progress"]
                .outputs[0]
                .default_value
            )
            expected = built["timeline"][frame - 1]["season_mix"]
            assert abs(value - expected) < 1e-5, ("Season mismatch", frame, material.name)
        assert all(np.isfinite(v) for row in scene.camera.matrix_world for v in row)
        rows.append({"frame": frame, "lod": levels[0]["tc.lod"], "visible_flags": actual})
    scene.frame_set(cfg["frame_count"])
    bpy.context.view_layer.update()
    endings = []
    for flag in built["flags"]:
        cloth = flag["cloth"]
        points = [
            world_to_camera_view(scene, scene.camera, cloth.matrix_world @ v.co)
            for v in cloth.data.shape_keys.key_blocks[0].data
        ]
        width = (max(p.x for p in points) - min(p.x for p in points)) * cfg["resolution"][0]
        assert abs(width - cfg["flag"]["overview_width_px"] * cfg["resolution"][0] / 2560) < 5, (
            "Ending flag size",
            width,
        )
        assert all(0 < p.x < 1 and 0 < p.y < 1 and p.z > 0 for p in points), (
            "Ending flag off-screen",
            cloth.name,
        )
        endings.append({"place_id": flag["root"]["tc.place_id"], "width_px": width})
    assert all(
        image.packed_file
        or image.source == "GENERATED"
        or Path(bpy.path.abspath(image.filepath)).is_file()
        for image in bpy.data.images
        if image.source == "FILE"
    )
    scene.frame_set(1)
    bpy.context.view_layer.update()
    return {
        "status": "passed",
        "checks": rows,
        "ending_flags": endings,
        "one_regional_surface": True,
        "shared_seasons": True,
    }


def main():
    import bpy

    from terra_cantata.adapters.blender.world import build_world

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--device",
        choices=("AUTO", "CPU", "METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"),
        default="AUTO",
    )
    p.add_argument(
        "--proof",
        action="store_true",
        help="Render four small verification stills; never a complete video",
    )
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    if bpy.data.filepath:
        raise ValueError("Build from --factory-startup, without a source .blend")
    inputs = json.loads(args.inputs.read_text())
    data_root = Path(inputs["data_root"])
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for name, expected in inputs["files"].items():
        if digest(contained(data_root, name)) != expected:
            raise ValueError("Geographic input changed: " + name)
    cfg = inputs["scene_plan"]
    begun = time.monotonic()
    built = build_world(
        cfg,
        data_root,
        device=args.device,
        prepared_geometry=inputs.get("prepared_geometry"),
        prepared_cache=inputs.get("prepared_cache", "assets/production-v11"),
    )
    audit = inspect_world(built, cfg)
    modules = [
        ROOT / "tools/build_world.py",
        ROOT / "src/terra_cantata/adapters/blender/cloud_geometry.py",
        *(ROOT / "src/terra_cantata/adapters/blender").glob("world*.py"),
        *(ROOT / "src/terra_cantata/geography").glob("*.py"),
        *(ROOT / "src/terra_cantata/atmosphere").glob("*.py"),
        # Only the scene plan shapes the world. The preview cut is editorial
        # timing; listing it would re-render the whole base for a preview fix.
        ROOT / "src/terra_cantata/scene/__init__.py",
        ROOT / "src/terra_cantata/scene/plan.py",
    ]
    provenance = {
        "inputs": digest(args.inputs),
        "blender": bpy.app.version_string,
        "code": {str(f.relative_to(ROOT)): digest(f) for f in modules},
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    scene = built["scene"]
    scene["tc.build_fingerprint"] = fingerprint
    scene_path = out / "world.blend"
    image_digests = geographic_image_digests()
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(scene_path), compress=True)
    # Proofs must exercise the saved scene used by the separate render worker.
    bpy.ops.wm.open_mainfile(filepath=str(scene_path))
    scene = bpy.context.scene
    assert geographic_image_digests() == image_digests, (
        "Geographic texture pixels changed after scene reload"
    )
    audit["saved_scene_image_roundtrip"] = {"status": "passed", "sha256": image_digests}
    report = {
        "version": 1,
        "status": "scene_ready",
        "source_blend": str(scene_path),
        "blend_sha256": digest(scene_path),
        "inputs": str(args.inputs.resolve()),
        "fingerprint": fingerprint,
        "provenance": provenance,
        "plan": cfg,
        "frame_count": cfg["frame_count"],
        "fps": cfg["fps"],
        "resolution": cfg["resolution"],
        "device": built["device"],
        "source_blend_files_loaded": 0,
        "requires_legacy_checkout": False,
        "checks": audit,
        "elapsed_seconds": time.monotonic() - begun,
    }
    (out / "scene-manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "world-timeline.json").write_text(json.dumps(built["timeline"], indent=2) + "\n")
    print("WORLD_SCENE_READY", str(out / "scene-manifest.json"), flush=True)
    if args.proof:
        scene.render.resolution_percentage = 25
        scene.cycles.samples = 8
        checks = []
        for seconds in (0.6, 7.7, 22, 43.5):
            frame = min(cfg["frame_count"], round(seconds * cfg["fps"]) + 1)
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            scene.render.filepath = str(out / f"proof-{frame:04d}.png")
            bpy.ops.render.render(write_still=True)
            checks.append({"frame": frame, "sha256": digest(scene.render.filepath)})
        (out / "proofs.json").write_text(
            json.dumps(
                {
                    "resolution": [round(v * 0.25) for v in cfg["resolution"]],
                    "samples": 8,
                    "frames": checks,
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
