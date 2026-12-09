"""Render a neutral-colour photo card with real perspective in Blender."""

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[1]
# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.presentation.photos.card_motion import card_pose
from terra_cantata.adapters.blender.cloud_passage import set_linear


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def build(spec):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = True
    width, height = spec["resolution"]
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.fps = spec["fps"]
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.dither_intensity = 0
    scene.render.use_persistent_data = False
    scene.eevee.taa_render_samples = 64
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    camera = bpy.data.objects.new(
        "Layered photo camera", bpy.data.cameras.new("Layered photo camera")
    )
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = (0, 0, spec["camera_z"])
    camera.data.lens = spec["lens_mm"]
    camera.data.sensor_width = spec["sensor_width_mm"]
    camera.data.sensor_fit = "HORIZONTAL"
    x0, y0, x1, y1 = spec["crop"]
    view_width = (
        (spec["camera_z"] - spec["motion"]["settled_z"]) * spec["sensor_width_mm"] / spec["lens_mm"]
    )
    w, h = (x1 - x0) / width * view_width / 2, (y1 - y0) / width * view_width / 2
    mesh = bpy.data.meshes.new("Almanac print")
    mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    mesh.uv_layers.new()
    for item, uv in zip(mesh.uv_layers.active.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        item.uv = uv
    obj = bpy.data.objects.new("Photo between cloud layers", mesh)
    scene.collection.objects.link(obj)
    mat = bpy.data.materials.new("Original print colours")
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    mat.use_transparency_overlap = False
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(spec["texture"])
    tex.image.alpha_mode = "STRAIGHT"
    tex.interpolation = "Linear"
    opacity = nodes.new("ShaderNodeValue")
    alpha = nodes.new("ShaderNodeMath")
    alpha.operation = "MULTIPLY"
    links.new(tex.outputs["Alpha"], alpha.inputs[0])
    links.new(opacity.outputs[0], alpha.inputs[1])
    emission = nodes.new("ShaderNodeEmission")
    links.new(tex.outputs["Color"], emission.inputs["Color"])
    transparent = nodes.new("ShaderNodeBsdfTransparent")
    mix = nodes.new("ShaderNodeMixShader")
    links.new(alpha.outputs[0], mix.inputs[0])
    links.new(transparent.outputs[0], mix.inputs[1])
    links.new(emission.outputs[0], mix.inputs[2])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(mix.outputs[0], output.inputs[0])
    mesh.materials.append(mat)
    scene.frame_start = 1
    scene.frame_end = round(spec["duration"] * spec["fps"])
    cx, cy = (x0 + x1) / (2 * width), (y0 + y1) / (2 * height)
    for f in range(scene.frame_end):
        pose = card_pose(spec, f / spec["fps"])
        vw = (spec["camera_z"] - pose.z) * spec["sensor_width_mm"] / spec["lens_mm"]
        obj.location = ((cx - 0.5) * vw, (0.5 - cy - pose.drop) * vw * height / width, pose.z)
        obj.rotation_euler = (0, math.radians(pose.yaw), 0)
        obj.scale = (pose.scale,) * 3
        obj.hide_render = pose.opacity <= 0
        for key in ("location", "rotation_euler", "scale", "hide_render"):
            obj.keyframe_insert(key, frame=f + 1)
        opacity.outputs[0].default_value = pose.opacity
        opacity.outputs[0].keyframe_insert("default_value", frame=f + 1)
    set_linear(obj)
    set_linear(mat.node_tree)
    bpy.ops.file.pack_all()
    scene.frame_set(1)
    return scene


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    spec = json.loads(args.spec.read_text())
    if digest(spec["texture"]) != spec["texture_sha256"]:
        raise ValueError("Photo-card artwork changed")
    provenance = {
        "spec": digest(args.spec),
        "renderer": digest(__file__),
        "blender": bpy.app.version_string,
        "motion": digest(ROOT / "src/terra_cantata/presentation/photos/card_motion.py"),
    }
    fingerprint = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    directory = args.spec.resolve().parent / "card" / ("render-" + fingerprint[:12])
    directory.mkdir(parents=True, exist_ok=True)
    scene = build(spec)
    scene_path = directory / "photo-card.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(scene_path))
    count = round(spec["duration"] * spec["fps"])
    unique, mapping = {}, []
    for f in range(count):
        key = json.dumps(asdict(card_pose(spec, f / spec["fps"])), sort_keys=True)
        unique.setdefault(key, f)
        mapping.append(f"card_{unique[key]:04d}.png")
    rendered = {}
    for f in unique.values():
        scene.frame_set(f + 1)
        bpy.context.view_layer.update()
        path = directory / f"card_{f:04d}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        rendered[str(f)] = {"sha256": digest(path)}
        print("CARD_PROGRESS", len(rendered), len(unique), flush=True)
    report = {
        "status": "complete",
        "fingerprint": fingerprint,
        "provenance": provenance,
        "spec": str(args.spec.resolve()),
        "scene": str(scene_path),
        "scene_sha256": digest(scene_path),
        "frames_directory": str(directory),
        "frame_count": count,
        "frame_map": mapping,
        "rendered": rendered,
    }
    manifest = directory / "manifest.json"
    write(manifest, report)
    write(directory.parent / "latest.json", {"manifest": str(manifest)})
    print("CARD_READY", str(manifest), flush=True)


if __name__ == "__main__":
    main()
