"""Procedural tapered poles and stitched, animated triangular cloth."""

import math

import bpy

from .world_mesh import material, mesh


def build_flag(scene, place_id):
    root = bpy.data.objects.new("TC / flag / " + place_id, None)
    scene.collection.objects.link(root)
    root["tc.role"] = "flag"
    root["tc.place_id"] = place_id
    polemat = material("TC / graphite pole", (0.035, 0.055, 0.060), 0.34, 0.65)
    brass = material("TC / muted brass fittings", (0.30, 0.19, 0.07), 0.38, 0.65)
    clothmat = material("TC / ochre woven pennant", (0.72, 0.13, 0.025), 0.78)
    clothp = clothmat.node_tree.nodes["Principled BSDF"]
    clothp.inputs["Sheen Weight"].default_value = 0.22
    clothp.inputs["Sheen Roughness"].default_value = 0.65
    hemmat = material("TC / warm ivory stitched edge", (0.77, 0.73, 0.60), 0.82)
    H, W, FH = 0.070, 0.050, 0.024
    bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.00070, radius2=0.00043, depth=H)
    pole = bpy.context.object
    pole.name = "TC / tapered flag pole"
    pole.parent = root
    pole.location = (0, 0, H / 2)
    pole.data.materials.append(polemat)
    for p in pole.data.polygons:
        p.use_smooth = True
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.0009)
    cap = bpy.context.object
    cap.name = "TC / brass cap"
    cap.parent = root
    cap.location = (0, 0, H + 0.0002)
    cap.data.materials.append(brass)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.0017, depth=0.002)
    foot = bpy.context.object
    foot.name = "TC / small ground collar"
    foot.parent = root
    foot.location = (0, 0, 0.0004)
    foot.data.materials.append(polemat)
    nu, nv = 40, 14
    parameters = []
    cv = []
    for i in range(nu):
        u = i / nu
        for j in range(nv + 1):
            v = j / nv
            z = H - 0.002 - FH / 2 + (v - 0.5) * FH * (1 - u) - 0.0022 * u**1.4
            y = 0.0018 * math.sin(math.pi * u) * u
            cv.append((u * W, y, z))
            parameters.append((u, v))
    tip = len(cv)
    cv.append((W, 0, H - 0.002 - FH / 2 - 0.0022))
    parameters.append((1, 0.5))
    cf = []
    mi = []
    for i in range(nu - 1):
        for j in range(nv):
            a = i * (nv + 1) + j
            cf.append((a, a + nv + 1, a + nv + 2, a + 1))
            mi.append(1 if j in [0, nv - 1] or i == 0 else 0)
    for j in range(nv):
        a = (nu - 1) * (nv + 1) + j
        cf.append((a, tip, a + 1))
        mi.append(1 if j in [0, nv - 1] else 0)
    cloth = mesh("TC / animated triangular cloth", cv, cf, clothmat)
    cloth.parent = root
    cloth.data.materials.append(hemmat)
    for p, index in zip(cloth.data.polygons, mi):
        p.material_index = index
        p.use_smooth = True
    cloth.shape_key_add(name="Rest drape")
    wavekeys = []
    for mode in range(4):
        key = cloth.shape_key_add(name=f"Wind mode {mode + 1}")
        key.slider_min = -1
        key.slider_max = 1
        for vertex, base, (u, v) in zip(key.data, cv, parameters):
            phase = (7.5 if mode < 2 else 16) * u + (0 if mode < 2 else 1.8 * v)
            wave = math.sin(phase) if mode % 2 == 0 else math.cos(phase)
            strength = (0.0047 if mode < 2 else 0.0012) * u**1.45
            vertex.co = (base[0], base[1] + strength * wave, base[2] + 0.26 * strength * wave)
        wavekeys.append(key)
    solid = cloth.modifiers.new("Thin double sided fabric", "SOLIDIFY")
    solid.thickness = 0.00016
    return {"root": root, "children": list(root.children), "cloth": cloth, "waves": wavekeys}
