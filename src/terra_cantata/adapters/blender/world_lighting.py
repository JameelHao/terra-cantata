"""Whole-globe Cycles lighting and explicit device selection."""

import math

import bpy
from mathutils import Vector


def build_lights(scene):
    # Use distant lights across the whole Earth, so the patch never acquires a
    # local spotlight hotspot or an unmatched shadow direction at its boundary.
    for obj in list(scene.objects):
        if obj.type == "LIGHT":
            bpy.data.objects.remove(obj, do_unlink=True)
    sun_direction = Vector((-0.72, -0.48, 0.52)).normalized()
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.name = "V9 / broad seasonal key sun"
    sun.rotation_euler = (-sun_direction).to_track_quat("-Z", "Y").to_euler()
    sun.data.angle = math.radians(3.5)
    bpy.ops.object.light_add(type="SUN")
    fill = bpy.context.object
    fill.name = "V9 / weak soft sky fill"
    fill.rotation_euler = (-Vector((0.25, 0.45, 0.86))).to_track_quat("-Z", "Y").to_euler()
    fill.data.energy = 0.18
    fill.data.color = (0.78, 0.87, 1)
    fill.data.angle = math.radians(45)

    world = bpy.data.worlds.new("V9 / continuous studio illumination")
    world.use_nodes = True
    wn, wl = world.node_tree.nodes, world.node_tree.links
    wn.clear()
    ambient = wn.new("ShaderNodeBackground")
    ambient.inputs["Color"].default_value = (0.29, 0.34, 0.40, 1)
    ambient.inputs["Strength"].default_value = 0.45
    background = wn.new("ShaderNodeBackground")
    background.inputs["Color"].default_value = (0.008, 0.018, 0.026, 1)
    background.inputs["Strength"].default_value = 0.7
    rays = wn.new("ShaderNodeLightPath")
    blend = wn.new("ShaderNodeMixShader")
    wl.new(rays.outputs["Is Camera Ray"], blend.inputs[0])
    wl.new(ambient.outputs[0], blend.inputs[1])
    wl.new(background.outputs[0], blend.inputs[2])
    worldout = wn.new("ShaderNodeOutputWorld")
    wl.new(blend.outputs[0], worldout.inputs[0])
    scene.world = world
    return sun


def configure_cycles(scene, settings, device=None):
    scene.render.engine = "CYCLES"
    requested = device or settings.get("device", "AUTO")
    preferences = bpy.context.preferences.addons["cycles"].preferences
    chosen = "CPU"
    for kind in (
        ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI") if requested == "AUTO" else (requested,)
    ):
        if kind == "CPU":
            break
        try:
            preferences.compute_device_type = kind
            preferences.get_devices()
        except (TypeError, RuntimeError):
            continue
        if any(d.type == kind for d in preferences.devices):
            for d in preferences.devices:
                d.use = d.type == kind
            chosen = kind
            break
    if requested not in ("AUTO", "CPU") and chosen == "CPU":
        raise RuntimeError("Requested Cycles device unavailable: " + requested)
    scene.cycles.device = "CPU" if chosen == "CPU" else "GPU"
    scene.cycles.samples = settings.get("samples", 32)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    scene.cycles.use_denoising = True
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 8
    scene.render.use_persistent_data = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = settings.get("exposure", 0.25)
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    return chosen


def apply_weather_light(scene, values, *, seasonal_energy=None):
    """Apply identical world lighting to terrain and its transparent weather pass."""
    sun = next((o for o in scene.objects if o.get("tc.role") == "key_light"), None)
    if sun is None:
        sun = bpy.data.objects["V9 / broad seasonal key sun"]
    values = dict(values)
    if seasonal_energy is not None:
        values["key_energy"] = seasonal_energy * values["energy_factor"]
    if "key_energy" not in values:
        raise ValueError("Weather shading needs the matching terrain light state")
    sun.data.energy = values["key_energy"]
    sun.data.color = values["sun_color"]
    sun.data.angle = math.radians(values["sun_angle_degrees"])
    ambient = scene.world.node_tree.nodes.get("Background")
    if ambient is None:
        raise ValueError("The shared world ambient light is missing")
    ambient.inputs["Color"].default_value = values["sky_color"]
    ambient.inputs["Strength"].default_value = values["sky_strength"]
    return values
