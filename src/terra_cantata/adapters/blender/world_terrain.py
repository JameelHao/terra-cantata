"""One globe surface, nested relief, stitched local detail and lake geometry."""

import bpy
import numpy as np
from .world_mesh import mesh_grid, mesh_indexed, mesh, material
from .world_materials import build_palette, build_focus_material, rescale_normals
from terra_cantata.geography.surface import Globe


def build_terrain(scene, data_root, geo, prepared, cfg):
    globe_map = Globe(geo)
    R = geo["radius"]
    EXAG = cfg["vertical_exaggeration"]
    landmat = build_palette(data_root, geo)
    rescale_normals(landmat, EXAG)
    lo, la = np.meshgrid(
        np.linspace(-180, 180, geo["globe_segments"] + 1),
        np.linspace(90, -90, geo["globe_rings"] + 1),
    )
    uv = np.stack([(lo + 180) / 360, (la + 90) / 180], axis=-1)
    pw, ps, pe, pn = geo["patch_bounds"]
    mx = (lo[:-1, :-1] + lo[1:, 1:]) / 2
    my = (la[:-1, :-1] + la[1:, 1:]) / 2
    keep = ~((mx > pw) & (mx < pe) & (my > ps) & (my < pn))
    globe = mesh_grid(scene, "TC / Earth", globe_map.xyz(lo, la), uv, landmat, keep)
    globe["tc.role"] = "globe"
    levels = []
    for info in geo["levels"][:6]:
        with np.load(data_root / "assets/cinematic" / info["file"]) as data:
            basis = globe_map.rescale(data["basis"], geo["vertical_exaggeration"], EXAG)
            obj = mesh_grid(scene, f"TC / terrain LOD {info['level']}", basis, data["uv"], landmat)
            obj["tc.role"] = "terrain"
            obj["tc.lod"] = info["level"]
            if info["level"]:
                obj.shape_key_add(name="Previous level surface")
                detail = obj.shape_key_add(name="Added terrain detail")
                detail.data.foreach_set(
                    "co",
                    globe_map.rescale(data["target"], geo["vertical_exaggeration"], EXAG).ravel(),
                )
            levels.append(obj)
            if info["level"] == 5:
                rows, cols = basis.shape[:2]
    focuses = []
    all_materials = [landmat]
    for region in prepared["regions"]:
        mat, blend = build_focus_material(landmat, region, geo, EXAG)
        with np.load(data_root / "assets/production-v11" / region["file"]) as data:
            obj = mesh_indexed(
                scene,
                "TC / focus / " + region["name"],
                data["basis"],
                data["uv"],
                data["faces"],
                mat,
            )
            obj.shape_key_add(name="Exact parent triangles")
            key = obj.shape_key_add(name="Native terrain detail")
            key.data.foreach_set("co", data["target"].ravel())
        obj["tc.role"] = "terrain_focus"
        obj["tc.region_id"] = region["id"]
        focuses.append({"object": obj, "key": key, "material": mat, "blend": blend, **region})
        all_materials.append(mat)
        print("FOCUS_READY", region["name"], len(obj.data.polygons), flush=True)
    parent = levels[5]
    group = bpy.data.node_groups.new("V11 / one active focus opening", "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gn, gl = group.nodes, group.links
    gin = gn.new("NodeGroupInput")
    gout = gn.new("NodeGroupOutput")
    active = gn.new("ShaderNodeValue")
    active.name = "Active focus region"
    combined = None
    for region in focuses:
        x0, y0, x1, y1 = region["parent_hole_cells"]
        mask = np.zeros((rows - 1, cols - 1), bool)
        mask[y0:y1, x0:x1] = True
        attr = parent.data.attributes.new("focus_" + str(region["id"]), "BOOLEAN", "FACE")
        attr.data.foreach_set("value", np.repeat(mask.ravel(), 2))
        attribute = gn.new("GeometryNodeInputNamedAttribute")
        attribute.data_type = "BOOLEAN"
        attribute.inputs["Name"].default_value = attr.name
        equal = gn.new("ShaderNodeMath")
        equal.operation = "COMPARE"
        equal.inputs[1].default_value = region["id"]
        equal.inputs[2].default_value = 0.1
        gl.new(active.outputs[0], equal.inputs[0])
        use = gn.new("ShaderNodeMath")
        use.operation = "MULTIPLY"
        gl.new(attribute.outputs["Attribute"], use.inputs[0])
        gl.new(equal.outputs[0], use.inputs[1])
        if combined is None:
            combined = use.outputs[0]
        else:
            union = gn.new("ShaderNodeMath")
            union.operation = "MAXIMUM"
            gl.new(combined, union.inputs[0])
            gl.new(use.outputs[0], union.inputs[1])
            combined = union.outputs[0]
    delete = gn.new("GeometryNodeDeleteGeometry")
    delete.domain = "FACE"
    gl.new(gin.outputs["Geometry"], delete.inputs["Geometry"])
    gl.new(combined, delete.inputs["Selection"])
    gl.new(delete.outputs["Geometry"], gout.inputs["Geometry"])
    parent.modifiers.new("Replace parent with selected fine relief", "NODES").node_group = group
    return {
        "globe": globe,
        "levels": levels,
        "focuses": focuses,
        "materials": all_materials,
        "active_region": active.outputs[0],
    }
