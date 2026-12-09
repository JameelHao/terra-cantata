"""Blender entry point for the V12 quarter-wheel compatibility adapter.

The original world/overlay files are read-only inputs. All new scenes, frames
and manifests go into an isolated, content-keyed output directory.
"""

import argparse
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.adapters.blender.combination_wheel import CombinationWheelOverlay
from terra_cantata.adapters.blender.quarter_wheel import WheelOverlay
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel, plan_summary, seconds


def read(path):
    return json.loads(Path(path).read_text())


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def valid_png(path, width, height):
    if not path.is_file() or path.stat().st_size < 45:
        return False
    with path.open("rb") as file:
        header = file.read(24)
        if header[:8] != bytes((137, 80, 78, 71, 13, 10, 26, 10)):
            return False
        if struct.unpack(">II", header[16:24]) != (width, height):
            return False
        file.seek(-12, 2)
        return file.read()[4:8] == b"IEND"


def validate_baseline(plan, project, legacy, config_path, base_status):
    if base_status["status"] != "complete":
        raise ValueError("Legacy world render is incomplete")
    if (plan.width, plan.height) != tuple(legacy["resolution"]) or plan.fps != legacy["fps"]:
        raise ValueError("Cached world requires the original resolution and frame rate")
    if plan.duration != seconds(legacy["duration_seconds"]) or len(plan.stops) != len(
        legacy["stops"]
    ):
        raise ValueError("Cached world requires the original duration and stop count")
    assets = {asset["id"]: asset for asset in project["assets"]}
    for index, (stop, original) in enumerate(zip(plan.stops, legacy["stops"])):
        if (stop.name, stop.country, stop.period) != (
            original["name"],
            original["country"],
            original["quarter"],
        ):
            raise ValueError("Stop content differs from the cached world/photographs")
        for cue in ("travel_start", "arrival", "photo_start", "photo_end"):
            if getattr(stop, cue) != seconds(original[cue]):
                raise ValueError(f"V12 timing differs: {stop.clip_id}.{cue}")
        if stop.photo_exit != seconds(legacy["weather"][index]["weather_end"]):
            raise ValueError("Photo exit differs from the cached overlay")
        clip = project["sequence"]["clips"][index]
        ids = clip["photo_asset_ids"]
        source = Path(config_path).resolve().parent.parent / original["photo"]["file"]
        if len(ids) != 1 or assets[ids[0]]["sha256"] != digest(source):
            raise ValueError("The compatibility adapter cannot silently change a photograph")


def remove_legacy_graphics(scene):
    timeline = bpy.data.node_groups.get("Timeline")
    removed = []
    for obj in list(scene.objects):
        uses_timeline = (
            any(
                material
                and material.use_nodes
                and any(
                    node.type == "GROUP" and node.node_tree == timeline
                    for node in material.node_tree.nodes
                )
                for material in getattr(obj.data, "materials", ())
            )
            if timeline
            else False
        )
        old_caption = obj.name.startswith(
            (
                "V12 caption panel ",
                "V12 photo title ",
                "V12 photo period ",
                "V12 photo weather ",
            )
        )
        if uses_timeline or old_caption:
            removed.append(obj.name)
            bpy.data.objects.remove(obj, do_unlink=True)
    if not any(name == "Timeline panel" for name in removed):
        raise ValueError("Expected V12 timeline not found; refusing an unknown baseline")
    return removed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--theme", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--source-overlay", type=Path, required=True)
    parser.add_argument("--source-config", type=Path, required=True)
    parser.add_argument("--base-status", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--proof-frames", help="Comma-separated one-based Blender frame numbers")
    parser.add_argument("--start", default="0", help="Inclusive time in seconds")
    parser.add_argument("--end", help="Exclusive time in seconds")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    project, theme, fonts = read(args.project), read(args.theme), read(args.fonts)
    legacy, base_status = read(args.source_config), read(args.base_status)
    plan = compile_wheel(project, theme)
    validate_baseline(plan, project, legacy, args.source_config, base_status)
    provenance = {
        "source_overlay": str(args.source_overlay.resolve()),
        "source_overlay_sha256": digest(args.source_overlay),
        "project_sha256": digest(args.project),
        "theme_sha256": digest(args.theme),
        "source_config_sha256": digest(args.source_config),
        "base_manifest_sha256": digest(args.base_status),
        "base_blend_sha256": base_status["blend_sha256"],
        "fonts": {role: digest(Path(path).expanduser()) for role, path in fonts.items()},
        "code": {
            str(path.relative_to(ROOT)): digest(path)
            for path in sorted((ROOT / "src").rglob("*.py"))
        },
        "script_sha256": digest(Path(__file__)),
        "blender": bpy.app.version_string,
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    directory = args.out.resolve() / ("overlay-" + fingerprint[:12])
    directory.mkdir(parents=True, exist_ok=True)
    scene_path = directory / "quarter-wheel.blend"
    frames = directory / "frames"
    frames.mkdir(exist_ok=True)
    if args.proof_frames:
        requested = sorted(set(int(value) for value in args.proof_frames.split(",")))
    else:
        start = seconds(args.start)
        end = seconds(args.end) if args.end is not None else plan.duration
        if not 0 <= start < end <= plan.duration:
            raise ValueError("Render range outside the film")
        requested = list(range(math.ceil(start * plan.fps) + 1, math.ceil(end * plan.fps) + 1))
    if not requested or min(requested) < 1 or max(requested) > plan.frame_count:
        raise ValueError("Invalid frame selection")
    base_directory = Path(base_status["frames_directory"])
    for frame in requested:
        if not valid_png(base_directory / f"frame_{frame:04d}.png", plan.width, plan.height):
            raise ValueError(f"Missing or damaged cached world frame {frame}")

    manifest_path = directory / "manifest.json"
    prior = read(manifest_path) if manifest_path.exists() else {}
    if (
        scene_path.exists()
        and prior.get("fingerprint") == fingerprint
        and prior.get("scene_sha256") == digest(scene_path)
    ):
        bpy.ops.wm.open_mainfile(filepath=str(scene_path))
        removed = prior["removed_legacy_objects"]
    else:
        if Path(bpy.data.filepath).resolve() != args.source_overlay.resolve():
            bpy.ops.wm.open_mainfile(filepath=str(args.source_overlay.resolve()))
        scene = bpy.context.scene
        removed = remove_legacy_graphics(scene)
        adapter = (
            CombinationWheelOverlay if theme.get("layout") == "independent-drums" else WheelOverlay
        )
        overlay = adapter(scene, plan, theme, fonts).build().bake()
        scene.frame_set(1)
        scene.render.use_persistent_data = False
        scene.render.image_settings.color_mode = "RGBA"
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))
    scene = bpy.context.scene
    scene.render.use_persistent_data = False
    report = {
        **prior,
        "status": "rendering",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "scene": str(scene_path),
        "scene_sha256": digest(scene_path),
        "frames_directory": str(frames),
        "base_frames_directory": str(base_directory),
        "resolution": [plan.width, plan.height],
        "fps": str(plan.fps),
        "frame_count": plan.frame_count,
        "requested_frames": requested,
        "removed_legacy_objects": removed,
        "plan": plan_summary(plan),
        "frame_timings": prior.get("frame_timings", {}),
        "photo_policy": "Original V12 photo geometry and motion retained; old caption bars replaced by the new place caption.",
    }
    write(manifest_path, report)
    write(args.out / "latest.json", {"manifest": str(manifest_path), "fingerprint": fingerprint})
    begun = time.monotonic()
    try:
        for index, frame in enumerate(requested, 1):
            target = frames / f"frame_{frame:04d}.png"
            if not valid_png(target, plan.width, plan.height):
                temporary = frames / f"rendering_{frame:04d}.png"
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                scene.render.filepath = str(temporary)
                started = time.monotonic()
                result = bpy.ops.render.render(write_still=True)
                if "CANCELLED" in result or not valid_png(temporary, plan.width, plan.height):
                    raise RuntimeError(f"Invalid overlay render at frame {frame}")
                temporary.replace(target)
                report["frame_timings"][str(frame)] = round(time.monotonic() - started, 3)
            report["completed_requested"] = index
            report["last_frame"] = frame
            if index % 12 == 0 or index == len(requested):
                report["elapsed_seconds"] = round(time.monotonic() - begun, 2)
                write(manifest_path, report)
                print(
                    "QUARTER_WHEEL_PROGRESS",
                    json.dumps(
                        {
                            "completed": index,
                            "requested": len(requested),
                            "frame": frame,
                            "elapsed_seconds": report["elapsed_seconds"],
                        }
                    ),
                    flush=True,
                )
        report["status"] = "requested_frames_complete"
        report["available_frames"] = sum(
            valid_png(frames / f"frame_{frame:04d}.png", plan.width, plan.height)
            for frame in range(1, plan.frame_count + 1)
        )
        if report["available_frames"] == plan.frame_count:
            report["status"] = "all_frames_complete"
        write(manifest_path, report)
        print("QUARTER_WHEEL_READY", str(manifest_path), flush=True)
    except BaseException:
        report["status"] = "interrupted"
        write(manifest_path, report)
        raise


if __name__ == "__main__":
    main()
