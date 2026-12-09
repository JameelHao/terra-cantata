"""Render four isolated, softly lit Cycles cloud banks, one worker."""

import argparse, hashlib, json, sys, time
from pathlib import Path
import bpy
from mathutils import Vector

# Blender runs this script with its bundled Python, which cannot see the editable
# install, so the source tree is added to the import path explicitly.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.adapters.blender.cloud_passage import cloud_material, area_light


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 850
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.cycles.volume_bounces = 3
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "METAL"
    scene.cycles.device = "GPU"
    scene.cycles.denoising_use_gpu = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.25
    world = bpy.data.worlds.new("Cloud ambient")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.60, 0.67, 0.75, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.24
    scene.world = world
    camera = bpy.data.objects.new("Cloud bank camera", bpy.data.cameras.new("Cloud bank camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = (0, 0, 20)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 11.6
    area_light("Broad cool daylight", (-3, 6, 10), 2400, 7, (0.90, 0.95, 1), target=(0, 0, 0))
    area_light("Soft frontal fill", (4, 0, 12), 1250, 9, (0.95, 0.97, 1), target=(0, 0, 0))
    area_light("Silver upper edge", (-4, 4, -3), 1800, 6, (0.84, 0.9, 1), target=(0, 0, 0))
    manifest = {
        "engine": "CYCLES",
        "purpose": "2D cloud choreography assets; world clouds are separate native volumes",
        "sprites": [],
    }
    for i, seed in enumerate((31, 67, 103, 149)):
        bpy.ops.mesh.primitive_cube_add(size=1)
        obj = bpy.context.object
        obj.name = f"Isolated bank {i}"
        obj.scale = (9.8, 6.1, 3.4)
        material, strength, evolution = cloud_material(
            {"id": str(i), "seed": seed, "density": 2.15 + i * 0.17}
        )
        obj.data.materials.append(material)
        strength.default_value = 1
        evolution.default_value = seed * 0.17
        target = args.output / f"cloud-bank-{i}.png"
        scene.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        manifest["sprites"].append(
            {"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
        )
        bpy.data.objects.remove(obj, do_unlink=True)
        (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print("CLOUD_ASSET_READY", i, str(target), flush=True)


if __name__ == "__main__":
    main()
