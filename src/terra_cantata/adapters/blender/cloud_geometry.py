"""Native Blender cloud materials and deterministic weather envelopes."""

import math

import bpy
from mathutils import Matrix, Vector


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)


def envelope(t, w):
    return smooth((t - w["weather_start"]) / (w["weather_full"] - w["weather_start"])) * (
        1 - smooth((t - w["photo_end"]) / (w["weather_end"] - w["photo_end"]))
    )


def curves(owner):
    action = owner.animation_data.action if owner.animation_data else None
    if not action:
        return []
    return [
        fc
        for layer in action.layers
        for strip in layer.strips
        for bag in strip.channelbags
        for fc in bag.fcurves
    ]


def linear(owner):
    for fc in curves(owner):
        for p in fc.keyframe_points:
            p.interpolation = (
                "CONSTANT" if fc.data_path in ("hide_render", "hide_viewport") else "LINEAR"
            )


def visibility_window(obj, start, end, last_frame):
    for frame, hidden in (
        (1, True),
        (start - 1, True),
        (start, False),
        (end, False),
        (end + 1, True),
        (last_frame, True),
    ):
        obj.hide_render = hidden
        obj.keyframe_insert("hide_render", frame=frame)


def mathnode(nodes, links, op, a, b=None):
    n = nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (float, int)):
            n.inputs[i].default_value = v
        else:
            links.new(v, n.inputs[i])
    return n.outputs[0]


def cloud_material(name, density, phase=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    l = m.node_tree.links
    n.clear()
    tc = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = 9
    noise.inputs["Detail"].default_value = 3
    noise.inputs["Roughness"].default_value = 0.7
    noise.inputs["W"].default_value = phase
    l.new(tc.outputs["Generated"], noise.inputs["Vector"])
    detail = mathnode(n, l, "MULTIPLY", mathnode(n, l, "SUBTRACT", noise.outputs["Fac"], 0.5), 0.8)
    lobes = [
        ((0.21, 0.50, 0.34), (0.19, 0.31, 0.23)),
        ((0.39, 0.46, 0.34), (0.22, 0.34, 0.22)),
        ((0.57, 0.53, 0.34), (0.23, 0.33, 0.23)),
        ((0.76, 0.49, 0.33), (0.20, 0.28, 0.21)),
        ((0.37, 0.48, 0.58), (0.17, 0.26, 0.26)),
        ((0.56, 0.48, 0.66), (0.18, 0.26, 0.30)),
        ((0.71, 0.49, 0.51), (0.16, 0.23, 0.22)),
    ]
    total = 0
    for center, radius in lobes:
        sub = n.new("ShaderNodeVectorMath")
        sub.operation = "SUBTRACT"
        sub.inputs[1].default_value = center
        l.new(tc.outputs["Generated"], sub.inputs[0])
        div = n.new("ShaderNodeVectorMath")
        div.operation = "DIVIDE"
        div.inputs[1].default_value = radius
        l.new(sub.outputs[0], div.inputs[0])
        length = n.new("ShaderNodeVectorMath")
        length.operation = "LENGTH"
        l.new(div.outputs[0], length.inputs[0])
        falloff = mathnode(
            n,
            l,
            "MAXIMUM",
            mathnode(
                n, l, "SUBTRACT", 1, mathnode(n, l, "SUBTRACT", length.outputs["Value"], detail)
            ),
            0,
        )
        total = mathnode(n, l, "ADD", total, mathnode(n, l, "POWER", falloff, 1.3))
    edge = n.new("ShaderNodeMapRange")
    edge.clamp = True
    edge.interpolation_type = "SMOOTHSTEP"
    edge.inputs["From Min"].default_value = 0.035
    edge.inputs["From Max"].default_value = 0.24
    l.new(total, edge.inputs["Value"])
    strength = n.new("ShaderNodeValue")
    strength.name = "Weather envelope"
    strength.outputs[0].default_value = 0
    den = mathnode(
        n, l, "MULTIPLY", mathnode(n, l, "MULTIPLY", edge.outputs[0], density), strength.outputs[0]
    )
    vol = n.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.99, 0.995, 1, 1)
    vol.inputs["Anisotropy"].default_value = 0.05
    l.new(den, vol.inputs["Density"])
    out = n.new("ShaderNodeOutputMaterial")
    l.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m, strength.outputs[0], noise.inputs["W"]


def point_at_screen(scene, x, y, altitude, *, camera_matrix=None, view_frame=None):
    cam = scene.camera
    corners = view_frame if view_frame is not None else cam.data.view_frame(scene=scene)
    matrix = camera_matrix if camera_matrix is not None else cam.matrix_world
    a = min(p.x for p in corners)
    b = max(p.x for p in corners)
    c = min(p.y for p in corners)
    d = max(p.y for p in corners)
    direction = (
        matrix.to_quaternion() @ Vector((a + (b - a) * x, d + (c - d) * y, corners[0].z))
    ).normalized()
    radius = float(scene.get("tc.earth_radius", 160))
    C = Vector(scene.get("tc.earth_center", (0, 0, -radius)))
    origin = matrix.translation - C
    q = origin.dot(direction)
    disc = q * q - (origin.length_squared - (radius + altitude) ** 2)
    assert disc > 0
    return matrix.translation + direction * (-q - math.sqrt(disc))


def tangent_basis(scene, p, wind=None):
    radius = float(scene.get("tc.earth_radius", 160))
    up = (p - Vector(scene.get("tc.earth_center", (0, 0, -radius)))).normalized()
    right = (
        wind.copy()
        if wind is not None
        else scene.camera.matrix_world.to_quaternion() @ Vector((1, 0, 0))
    )
    right -= up * right.dot(up)
    right.normalize()
    forward = up.cross(right)
    return right, forward, up, Matrix((right, forward, up)).transposed()
