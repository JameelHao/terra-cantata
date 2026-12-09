"""Blender-rendered glyphs rotating on independent, invisible date drums.

Render only unique date states in a tight transparent crop. The scene includes
all baked frames, so it can also be opened and scrubbed independently.
"""

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.presentation.timeline.date_wheel import plan_from_spec


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def linear(rgb):
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb) + (1,)


def srgb(value):
    return tuple(int(value.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4))


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def material(name, sprite, center_y, height, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    mat.use_transparency_overlap = False
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(sprite, check_existing=True)
    texture.image.alpha_mode = "STRAIGHT"
    texture.interpolation = "Linear"
    geometry = nodes.new("ShaderNodeNewGeometry")
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geometry.outputs["Position"], split.inputs[0])
    delta = nodes.new("ShaderNodeMath")
    delta.operation = "SUBTRACT"
    links.new(split.outputs["Y"], delta.inputs[0])
    delta.inputs[1].default_value = center_y
    absolute = nodes.new("ShaderNodeMath")
    absolute.operation = "ABSOLUTE"
    links.new(delta.outputs[0], absolute.inputs[0])
    window = nodes.new("ShaderNodeMapRange")
    window.clamp = True
    window.interpolation_type = "SMOOTHERSTEP"
    window.inputs["From Min"].default_value = height * 0.51
    window.inputs["From Max"].default_value = height * 0.60
    window.inputs["To Min"].default_value = 1
    window.inputs["To Max"].default_value = 0
    links.new(absolute.outputs[0], window.inputs["Value"])
    alpha = nodes.new("ShaderNodeMath")
    alpha.operation = "MULTIPLY"
    links.new(texture.outputs["Alpha"], alpha.inputs[0])
    links.new(window.outputs[0], alpha.inputs[1])
    emission = nodes.new("ShaderNodeEmission")
    emission.name = "Ink"
    emission.inputs["Color"].default_value = color
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(alpha.outputs[0], mix.inputs[0])
    links.new(transparent.outputs[0], mix.inputs[1])
    links.new(emission.outputs[0], mix.inputs[2])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(mix.outputs[0], output.inputs[0])
    return mat, emission.inputs["Color"]


def make_glyph(slot, symbol, spec, width, height):
    name = f"Date / {slot['slot']} / {symbol}"
    cx = slot["center"][0] - spec["crop"][0] - width / 2
    cy = height / 2 - (slot["center"][1] - spec["crop"][1])
    radius = slot["ink_height"] * spec["radius_factor"]
    root = bpy.data.objects.new(name + " rotor", None)
    bpy.context.scene.collection.objects.link(root)
    root.location = (cx, cy, -radius)
    w, h = slot["width"] / 2, slot["height"] / 2
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    mesh.uv_layers.new()
    for item, uv in zip(mesh.uv_layers.active.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        item.uv = uv
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = root
    obj.location.z = radius
    sprite = spec["sprites"][slot["glyph_set"]][symbol]
    if digest(sprite["path"]) != sprite["sha256"]:
        raise ValueError(f"Glyph input changed: {name}")
    mat, color = material(name, sprite["path"], cy, slot["ink_height"], linear(srgb(spec["ink"])))
    mesh.materials.append(mat)
    return root, obj, color


def build(spec, plan):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = True
    scene.render.resolution_x = width = spec["crop"][2] - spec["crop"][0]
    scene.render.resolution_y = height = spec["crop"][3] - spec["crop"][1]
    scene.render.resolution_percentage = 100
    scene.render.fps = plan.fps.numerator
    scene.render.fps_base = plan.fps.denominator
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 30
    scene.render.dither_intensity = 0
    scene.render.use_file_extension = True
    scene.render.use_persistent_data = False
    scene.eevee.taa_render_samples = 64
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    camera = bpy.data.objects.new("Calendar camera", bpy.data.cameras.new("Calendar camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = width
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.clip_end = 5000
    camera.location = (0, 0, 1000)
    scene.frame_start = 1
    scene.frame_end = plan.frame_count
    glyphs = {}
    for slot in spec["slots"]:
        chars = sorted({cue.digits[slot["slot"]] for cue in plan.cues})
        for char in chars:
            glyphs[(slot["slot"], char)] = make_glyph(slot, char, spec, width, height)
    ink, receding = srgb(spec["ink"]), srgb(spec["receding_ink"])
    step = math.radians(spec["step_degrees"])
    for frame in range(1, plan.frame_count + 1):
        state = plan.evaluate_frame(frame - 1)
        for (slot_index, char), (root, obj, color) in glyphs.items():
            turn = state[slot_index]
            visible = char in (turn.old, turn.new)
            angle = 0
            if visible and turn.moving:
                angle = (
                    (turn.progress if char == turn.old else turn.progress - 1)
                    * step
                    * turn.direction
                )
            root.rotation_euler[0] = -angle
            root.keyframe_insert("rotation_euler", frame=frame)
            obj.hide_render = not visible
            obj.keyframe_insert("hide_render", frame=frame)
            amount = min(1, abs(angle) / step) ** 1.5 * 0.65
            color.default_value = linear(tuple(a + (b - a) * amount for a, b in zip(ink, receding)))
            color.keyframe_insert("default_value", frame=frame)
    for block in [*bpy.data.objects, *(mat.node_tree for mat in bpy.data.materials)]:
        if not block.animation_data or not block.animation_data.action:
            continue
        action = block.animation_data.action
        for layer in action.layers:
            for strip in layer.strips:
                for slot in action.slots:
                    bag = strip.channelbag(slot)
                    if bag:
                        for curve in bag.fcurves:
                            for point in curve.keyframe_points:
                                point.interpolation = (
                                    "CONSTANT" if curve.data_path == "hide_render" else "LINEAR"
                                )
    scene.frame_set(1)
    bpy.ops.file.pack_all()
    return scene


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument(
        "--proof-frames", help="Zero-based sample frames; omit to render every distinct state"
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    spec = json.loads(args.spec.read_text())
    plan = plan_from_spec(spec)
    provenance = {
        "spec": digest(args.spec),
        "renderer": digest(__file__),
        "plan": digest(ROOT / "src/terra_cantata/presentation/timeline/date_wheel.py"),
        "blender": bpy.app.version_string,
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    directory = args.spec.parent / ("blender-" + fingerprint[:12])
    directory.mkdir(exist_ok=True)
    scene_path = directory / "almanac-date.blend"
    report_path = directory / "manifest.json"
    previous = json.loads(report_path.read_text()) if report_path.exists() else {}
    if scene_path.exists() and previous.get("scene_sha256") == digest(scene_path):
        bpy.ops.wm.open_mainfile(filepath=str(scene_path))
        scene = bpy.context.scene
    else:
        scene = build(spec, plan)
        bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))
    unique, mapping = {}, []
    for frame in range(plan.frame_count):
        key = json.dumps([asdict(g) for g in plan.evaluate_frame(frame)], sort_keys=True)
        if key not in unique:
            unique[key] = frame
        mapping.append(unique[key])
    selected = (
        sorted(set(mapping))
        if not args.proof_frames
        else sorted(set(int(f) for f in args.proof_frames.split(",")))
    )
    if any(f < 0 or f >= plan.frame_count for f in selected):
        raise ValueError("Proof frame outside preview")
    report = {
        "status": "rendering",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "scene": str(scene_path),
        "scene_sha256": digest(scene_path),
        "spec": str(args.spec.resolve()),
        "crop": spec["crop"],
        "frame_count": plan.frame_count,
        "unique_frames": len(unique),
        "frame_map": [f"date_{f:04d}.png" for f in mapping],
        "rendered": previous.get("rendered", {}),
    }
    write(report_path, report)
    write(args.spec.parent / "latest.json", {"manifest": str(report_path)})
    for index, frame in enumerate(selected):
        path = directory / f"date_{frame:04d}.png"
        if not path.exists() or report["rendered"].get(str(frame), {}).get("sha256") != digest(
            path
        ):
            scene.frame_set(frame + 1)
            bpy.context.view_layer.update()
            temporary = directory / f"rendering_{frame:04d}.png"
            scene.render.filepath = str(temporary)
            started = time.monotonic()
            bpy.ops.render.render(write_still=True)
            temporary.replace(path)
            report["rendered"][str(frame)] = {
                "seconds": round(time.monotonic() - started, 3),
                "sha256": digest(path),
            }
            write(report_path, report)
        print("ALMANAC_PROGRESS", index + 1, len(selected), "sample", frame, flush=True)
    report["status"] = (
        "complete"
        if all((directory / file).exists() for file in report["frame_map"])
        else "proofs_complete"
    )
    write(report_path, report)
    print("ALMANAC_READY", str(report_path), flush=True)


if __name__ == "__main__":
    main()
