"""Lit, bounded 3D cloud volumes and sparse foreground snowfall."""

import math
import random

import bpy
from mathutils import Vector

from terra_cantata.weather.cloud_passage import bank_pose, screen_point, snow_strength


def math_node(nodes, links, operation, a, b=None):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    for index, value in enumerate((a, b)):
        if value is None:
            continue
        if isinstance(value, (float, int)):
            node.inputs[index].default_value = value
        else:
            links.new(value, node.inputs[index])
    return node.outputs[0]


def cloud_material(bank):
    mat = bpy.data.materials.new("Cloud volume / " + bank["id"])
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    coordinate = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = 8.5
    noise.inputs["Detail"].default_value = 4
    noise.inputs["Roughness"].default_value = 0.72
    links.new(coordinate.outputs["Generated"], noise.inputs["Vector"])
    micro = nodes.new("ShaderNodeTexNoise")
    micro.inputs["Scale"].default_value = 22
    micro.inputs["Detail"].default_value = 2.5
    links.new(coordinate.outputs["Generated"], micro.inputs["Vector"])
    rough = math_node(
        nodes,
        links,
        "ADD",
        math_node(
            nodes,
            links,
            "MULTIPLY",
            math_node(nodes, links, "SUBTRACT", noise.outputs["Fac"], 0.5),
            0.72,
        ),
        math_node(
            nodes,
            links,
            "MULTIPLY",
            math_node(nodes, links, "SUBTRACT", micro.outputs["Fac"], 0.5),
            0.18,
        ),
    )
    randomizer = random.Random(bank["seed"])
    lobes = (
        (0.20, 0.38),
        (0.40, 0.36),
        (0.59, 0.38),
        (0.79, 0.36),
        (0.35, 0.62),
        (0.55, 0.70),
        (0.72, 0.57),
    )
    density = 0
    for x, y in lobes:
        center = (
            x + randomizer.uniform(-0.04, 0.04),
            y + randomizer.uniform(-0.04, 0.04),
            randomizer.uniform(0.40, 0.60),
        )
        radius = (
            randomizer.uniform(0.16, 0.23),
            randomizer.uniform(0.23, 0.30),
            randomizer.uniform(0.28, 0.40),
        )
        sub = nodes.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        links.new(coordinate.outputs["Generated"], sub.inputs[0])
        sub.inputs[1].default_value = center
        divide = nodes.new("ShaderNodeVectorMath")
        divide.operation = "DIVIDE"
        links.new(sub.outputs[0], divide.inputs[0])
        divide.inputs[1].default_value = radius
        length = nodes.new("ShaderNodeVectorMath")
        length.operation = "LENGTH"
        links.new(divide.outputs[0], length.inputs[0])
        falloff = math_node(
            nodes,
            links,
            "MAXIMUM",
            math_node(
                nodes,
                links,
                "SUBTRACT",
                1,
                math_node(nodes, links, "SUBTRACT", length.outputs["Value"], rough),
            ),
            0,
        )
        density = math_node(
            nodes, links, "ADD", density, math_node(nodes, links, "POWER", falloff, 1.4)
        )
    edge = nodes.new("ShaderNodeMapRange")
    edge.clamp = True
    edge.interpolation_type = "SMOOTHERSTEP"
    edge.inputs["From Min"].default_value = 0.025
    edge.inputs["From Max"].default_value = 0.12
    links.new(density, edge.inputs["Value"])
    # Vanish inside the bounding box to avoid a visible rectangular volume edge.
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coordinate.outputs["Generated"], split.inputs[0])
    boundary = 1
    for axis in ("X", "Y", "Z"):
        nearest = math_node(
            nodes,
            links,
            "MINIMUM",
            split.outputs[axis],
            math_node(nodes, links, "SUBTRACT", 1, split.outputs[axis]),
        )
        ramp = nodes.new("ShaderNodeMapRange")
        ramp.clamp = True
        ramp.interpolation_type = "SMOOTHERSTEP"
        ramp.inputs["From Min"].default_value = 0.015
        ramp.inputs["From Max"].default_value = 0.10
        links.new(nearest, ramp.inputs["Value"])
        boundary = math_node(nodes, links, "MULTIPLY", boundary, ramp.outputs[0])
    strength = nodes.new("ShaderNodeValue")
    strength.name = "Bank visibility"
    body = math_node(nodes, links, "MULTIPLY", edge.outputs[0], boundary)
    body = math_node(
        nodes, links, "MULTIPLY", body, math_node(nodes, links, "ADD", 0.5, noise.outputs["Fac"])
    )
    body = math_node(nodes, links, "MULTIPLY", body, bank["density"])
    body = math_node(nodes, links, "MULTIPLY", body, strength.outputs[0])
    volume = nodes.new("ShaderNodeVolumePrincipled")
    volume.inputs["Color"].default_value = (0.91, 0.955, 1, 1)
    volume.inputs["Anisotropy"].default_value = 0.28
    links.new(body, volume.inputs["Density"])
    volume.inputs["Emission Color"].default_value = (0.65, 0.73, 0.83, 1)
    links.new(math_node(nodes, links, "MULTIPLY", body, 0.035), volume.inputs["Emission Strength"])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(volume.outputs["Volume"], output.inputs["Volume"])
    return mat, strength.outputs[0], noise.inputs["W"]


def area_light(name, location, energy, size, color, target=(0, 0, 5)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def set_linear(block):
    if not block.animation_data or not block.animation_data.action:
        return
    for layer in block.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    for point in curve.keyframe_points:
                        point.interpolation = (
                            "CONSTANT" if curve.data_path == "hide_render" else "LINEAR"
                        )


def build_cloud_scene(spec):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = spec["preview_resolution"]
    scene.render.resolution_percentage = 100
    scene.render.fps = spec["fps"]
    scene.render.film_transparent = True
    scene.render.use_persistent_data = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"
    scene.render.image_settings.compression = 30
    scene.render.dither_intensity = 0
    scene.eevee.taa_render_samples = 64
    scene.eevee.volumetric_tile_size = "4"
    scene.eevee.volumetric_samples = 128
    scene.eevee.use_volume_custom_range = True
    scene.eevee.volumetric_start = 3
    scene.eevee.volumetric_end = 26
    scene.eevee.use_volumetric_shadows = True
    scene.eevee.volumetric_shadow_samples = 32
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 1.0
    camera = bpy.data.objects.new(
        "Cloud passage camera", bpy.data.cameras.new("Cloud passage camera")
    )
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = (0, 0, spec["camera_z"])
    camera.data.lens = spec["lens_mm"]
    camera.data.sensor_width = spec["sensor_width_mm"]
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.clip_start = 0.1
    camera.data.clip_end = 100
    area_light("Warm upper rim", (-6, 7, 13), 5000, 6, (1, 0.96, 0.89))
    area_light("Cool frontal fill", (5, 1, 16), 4000, 8, (0.83, 0.91, 1))
    area_light("Soft rear light", (0, 5, -1), 3500, 7, (0.9, 0.95, 1))
    banks = []
    for config in spec["banks"]:
        bpy.ops.mesh.primitive_cube_add(size=1)
        obj = bpy.context.object
        obj.name = "Cloud passage / " + config["id"]
        obj.scale = config["size"]
        material, strength, evolution = cloud_material(config)
        obj.data.materials.append(material)
        banks.append((config, obj, strength, evolution))
    randomizer = random.Random(spec["snow"]["seed"])
    snowmat = bpy.data.materials.new("Snow / white")
    snowmat.use_nodes = True
    principled = snowmat.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = (0.89, 0.95, 1, 1)
    principled.inputs["Roughness"].default_value = 0.85
    principled.inputs["Emission Color"].default_value = (0.75, 0.85, 1, 1)
    principled.inputs["Emission Strength"].default_value = 0.35
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1)
    mesh = bpy.context.object.data
    bpy.data.objects.remove(bpy.context.object, do_unlink=True)
    mesh.materials.append(snowmat)
    snow = []
    for index in range(spec["snow"]["count"]):
        obj = bpy.data.objects.new(f"Snow / {index:03d}", mesh)
        scene.collection.objects.link(obj)
        z = randomizer.uniform(0, 14)
        radius = randomizer.uniform(0.007, 0.019)
        seed = (
            randomizer.random(),
            randomizer.random(),
            randomizer.uniform(0.09, 0.20),
            randomizer.uniform(0.012, 0.028),
            z,
            radius,
        )
        obj.rotation_euler = tuple(randomizer.uniform(0, math.tau) for _ in range(3))
        snow.append((obj, seed))
    scene.frame_start = 1
    scene.frame_end = round(spec["duration"] * spec["fps"])
    for frame in range(1, scene.frame_end + 1):
        time = (frame - 1) / spec["fps"]
        for config, obj, strength, evolution in banks:
            pose = bank_pose(config, time)
            obj.location = screen_point(spec, pose.screen_x, pose.screen_y, pose.z)
            obj.hide_render = pose.strength <= 0
            obj.keyframe_insert("location", frame=frame)
            obj.keyframe_insert("hide_render", frame=frame)
            strength.default_value = pose.strength
            strength.keyframe_insert("default_value", frame=frame)
            evolution.default_value = pose.evolution
            evolution.keyframe_insert("default_value", frame=frame)
        snow_alpha = snow_strength(spec["snow"], time)
        for obj, (x, y, fall, drift, z, radius) in snow:
            xx = (x + drift * time + 0.008 * math.sin(time * 2 + y * 10)) % 1.2 - 0.1
            yy = (y + fall * time) % 1.3 - 0.15
            obj.location = screen_point(spec, xx, yy, z)
            obj.scale = (
                radius * snow_alpha,
                radius * 0.75 * snow_alpha,
                radius * 0.65 * snow_alpha,
            )
            obj.hide_render = snow_alpha <= 0
            for key in ("location", "scale", "hide_render"):
                obj.keyframe_insert(key, frame=frame)
    for obj in scene.objects:
        set_linear(obj)
    for mat in bpy.data.materials:
        if mat.use_nodes:
            set_linear(mat.node_tree)
    scene.frame_set(1)
    return scene
