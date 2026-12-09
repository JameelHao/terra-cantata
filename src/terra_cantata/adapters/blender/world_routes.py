"""Terrain-following road illustrations with finite geometry and fading tails."""

import bpy, math
import numpy as np
from mathutils import Vector
from .world_mesh import material, mesh


def build_routes(scene, cfg, geo, routes, focuses):
    C = Vector((0, 0, -geo["radius"]))
    stops = cfg["stops"]

    def tube(path, radii):
        tangent = np.gradient(path, axis=0)
        tangent /= np.maximum(1e-12, np.linalg.norm(tangent, axis=1, keepdims=True))
        radial = path - np.array(C)
        radial /= np.linalg.norm(radial, axis=1, keepdims=True)
        side = np.cross(tangent, radial)
        side /= np.maximum(1e-12, np.linalg.norm(side, axis=1, keepdims=True))
        up = np.cross(side, tangent)
        angles = np.arange(8) * 2 * np.pi / 8
        return (
            path[:, None, :]
            + radii[:, None, None]
            * (
                side[:, None, :] * np.cos(angles)[None, :, None]
                + up[:, None, :] * np.sin(angles)[None, :, None]
            )
        ).reshape(-1, 3)

    for i, route in enumerate(routes):
        start, arrival = stops[i + 1]["travel_start"], stops[i + 1]["arrival"]
        count = len(route["paths"]["base"])
        inverse = np.linspace(0, 1, 10001)
        progress = inverse**3 * (inverse * (inverse * 6 - 15) + 10)
        stamps = start + (arrival - start) * np.interp(np.linspace(0, 1, count), progress, inverse)
        radii = cfg["trail"]["width_world"] * (1 + 2.5 * np.sin(np.pi * np.linspace(0, 1, count)))
        mat = material("V11 amber trail " + str(i), (0.85, 0.12, 0.015), 0.6, 0.6)
        mn, ml = mat.node_tree.nodes, mat.node_tree.links
        clock = mn.new("ShaderNodeValue")
        clock.name = "Trail clock"
        stamp = mn.new("ShaderNodeAttribute")
        stamp.attribute_name = "pass_time"
        age = mn.new("ShaderNodeMath")
        age.operation = "SUBTRACT"
        ml.new(clock.outputs[0], age.inputs[0])
        ml.new(stamp.outputs["Fac"], age.inputs[1])
        fade = mn.new("ShaderNodeMapRange")
        fade.interpolation_type = "SMOOTHERSTEP"
        fade.clamp = True
        for key, val in [
            ("From Min", cfg["trail"]["solid_head_age"]),
            ("From Max", cfg["trail"]["lifetime_seconds"]),
            ("To Min", 1),
            ("To Max", 0),
        ]:
            fade.inputs[key].default_value = val
        ml.new(age.outputs[0], fade.inputs["Value"])
        transparent = mn.new("ShaderNodeBsdfTransparent")
        mix = mn.new("ShaderNodeMixShader")
        ml.new(fade.outputs[0], mix.inputs[0])
        ml.new(transparent.outputs[0], mix.inputs[1])
        ml.new(mn["Principled BSDF"].outputs[0], mix.inputs[2])
        ml.new(mix.outputs[0], mn["Material Output"].inputs[0])
        j, k = np.meshgrid(np.arange(count - 1), np.arange(8), indexing="ij")
        a = (j * 8 + k).ravel()
        faces = np.column_stack(
            [
                a,
                (j * 8 + (k + 1) % 8).ravel(),
                ((j + 1) * 8 + (k + 1) % 8).ravel(),
                ((j + 1) * 8 + k).ravel(),
            ]
        )
        obj = mesh(
            "V11 road trail / " + stops[i]["name"] + " to " + stops[i + 1]["name"],
            tube(route["paths"]["base"], radii),
            faces,
            mat,
        )
        obj.shape_key_add(name="Regional surface")
        keys = {}
        for region in focuses:
            key = obj.shape_key_add(name="Focus " + str(region["id"]))
            key.data.foreach_set("co", tube(route["paths"][f"focus_{region['id']}"], radii).ravel())
            keys[region["id"]] = key
        attr = obj.data.attributes.new("pass_time", "FLOAT", "POINT")
        attr.data.foreach_set("value", np.repeat(stamps, 8))
        group = bpy.data.node_groups.new("V11 / live trail " + str(i), "GeometryNodeTree")
        group.interface.new_socket(
            name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"
        )
        group.interface.new_socket(
            name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry"
        )
        gn, gl = group.nodes, group.links
        gin = gn.new("NodeGroupInput")
        gout = gn.new("NodeGroupOutput")
        when = gn.new("ShaderNodeValue")
        when.name = "Trail geometry clock"
        stamp = gn.new("GeometryNodeInputNamedAttribute")
        stamp.data_type = "FLOAT"
        stamp.inputs["Name"].default_value = "pass_time"
        age = gn.new("ShaderNodeMath")
        age.operation = "SUBTRACT"
        gl.new(when.outputs[0], age.inputs[0])
        gl.new(stamp.outputs["Attribute"], age.inputs[1])
        future = gn.new("ShaderNodeMath")
        future.operation = "LESS_THAN"
        future.inputs[1].default_value = 0
        gl.new(age.outputs[0], future.inputs[0])
        expired = gn.new("ShaderNodeMath")
        expired.operation = "GREATER_THAN"
        expired.inputs[1].default_value = cfg["trail"]["lifetime_seconds"]
        gl.new(age.outputs[0], expired.inputs[0])
        either = gn.new("ShaderNodeMath")
        either.operation = "MAXIMUM"
        gl.new(future.outputs[0], either.inputs[0])
        gl.new(expired.outputs[0], either.inputs[1])
        remove = gn.new("GeometryNodeDeleteGeometry")
        remove.domain = "FACE"
        gl.new(either.outputs[0], remove.inputs["Selection"])
        gl.new(gin.outputs["Geometry"], remove.inputs["Geometry"])
        gl.new(remove.outputs["Geometry"], gout.inputs["Geometry"])
        obj.modifiers.new("Only the recent short trajectory exists", "NODES").node_group = group
        obj.visible_shadow = False
        obj.visible_diffuse = False
        obj.visible_glossy = False
        obj["tc.role"] = "route"
        route.update(
            object=obj,
            keys=keys,
            clock=clock.outputs[0],
            geometry_clock=when.outputs[0],
            start=start,
            arrival=arrival,
        )

    for route in routes:
        obj = route["object"]
        limit = cfg["trail"]["max_length_world"]
        p = np.empty(len(obj.data.vertices) * 3, np.float32)
        obj.data.shape_keys.key_blocks[0].data.foreach_get("co", p)
        centres = p.reshape(-1, 8, 3).mean(axis=1)
        arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centres, axis=0), axis=1))]
        attribute = obj.data.attributes.new("path_distance_world", "FLOAT", "POINT")
        attribute.data.foreach_set("value", np.repeat(arc, 8))
        route_material = obj.data.materials[0]
        n, l = route_material.node_tree.nodes, route_material.node_tree.links
        head = n.new("ShaderNodeValue")
        head.name = "Head distance along route"
        stamp = n.new("ShaderNodeAttribute")
        stamp.attribute_name = "path_distance_world"
        age = n.new("ShaderNodeMath")
        age.operation = "SUBTRACT"
        l.new(head.outputs[0], age.inputs[0])
        l.new(stamp.outputs["Fac"], age.inputs[1])
        fade = n.new("ShaderNodeMapRange")
        fade.interpolation_type = "SMOOTHERSTEP"
        fade.clamp = True
        for key, val in [("From Min", 0.03), ("From Max", limit), ("To Min", 1), ("To Max", 0)]:
            fade.inputs[key].default_value = val
        l.new(age.outputs[0], fade.inputs["Value"])
        mix = next(node for node in n if node.type == "MIX_SHADER")
        existing = mix.inputs[0].links[0].from_socket
        alpha = n.new("ShaderNodeMath")
        alpha.operation = "MULTIPLY"
        l.new(existing, alpha.inputs[0])
        l.new(fade.outputs[0], alpha.inputs[1])
        l.new(alpha.outputs[0], mix.inputs[0])
        group = obj.modifiers[0].node_group
        gn, gl = group.nodes, group.links
        geometry_head = gn.new("ShaderNodeValue")
        geometry_head.name = "Head distance along route"
        stamp = gn.new("GeometryNodeInputNamedAttribute")
        stamp.data_type = "FLOAT"
        stamp.inputs["Name"].default_value = "path_distance_world"
        age = gn.new("ShaderNodeMath")
        age.operation = "SUBTRACT"
        gl.new(geometry_head.outputs[0], age.inputs[0])
        gl.new(stamp.outputs["Attribute"], age.inputs[1])
        old = gn.new("ShaderNodeMath")
        old.operation = "GREATER_THAN"
        old.inputs[1].default_value = limit
        gl.new(age.outputs[0], old.inputs[0])
        delete = next(node for node in gn if node.type == "DELETE_GEOMETRY")
        existing = delete.inputs["Selection"].links[0].from_socket
        either = gn.new("ShaderNodeMath")
        either.operation = "MAXIMUM"
        gl.new(existing, either.inputs[0])
        gl.new(old.outputs[0], either.inputs[1])
        gl.new(either.outputs[0], delete.inputs["Selection"])
        route.update(
            arc=arc,
            distance_clock=head.outputs[0],
            distance_geometry_clock=geometry_head.outputs[0],
        )

    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=0.0035)
    head = bpy.context.object
    head.name = "TC / route lead"
    head["tc.role"] = "route_head"
    head.data.materials.append(material("TC / route lead light", (1, 0.43, 0.08), 0.4, 1))
    return head
