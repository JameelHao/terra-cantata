"""Native mesh creation shared by globe, regional relief and water."""

import bpy
import numpy as np


def mesh_indexed(scene, name, positions, uv, faces, material):
    p = np.asarray(positions, dtype=np.float32).reshape(-1, 3)
    faces = np.asarray(faces, dtype=np.int32)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(p))
    mesh.vertices.foreach_set("co", p.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(len(faces), dtype=np.int32) * 3)
    mesh.polygons.foreach_set("loop_total", np.full(len(faces), 3, dtype=np.int32))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    mesh.update()
    mesh.uv_layers.new(name="Geographic UV")
    mesh.uv_layers.active.data.foreach_set(
        "uv", np.asarray(uv, dtype=np.float32).reshape(-1, 2)[faces.ravel()].ravel()
    )
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    mesh.materials.append(material)
    return obj


def mesh_grid(scene, name, positions, uv, material, keep=None):
    rows, cols = positions.shape[:2]
    a = np.arange(rows * cols, dtype=np.int32).reshape(rows, cols)[:-1, :-1].ravel()
    if keep is not None:
        a = a[np.asarray(keep).ravel()]
    faces = np.stack(
        [np.stack([a, a + cols, a + cols + 1], axis=1), np.stack([a, a + cols + 1, a + 1], axis=1)],
        axis=1,
    ).reshape(-1, 3)
    return mesh_indexed(scene, name, positions, uv, faces, material)


def material(name, rgb, rough=0.7, emission=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Emission Color"].default_value = (*rgb, 1)
    shader.inputs["Emission Strength"].default_value = emission
    return mat


def mesh(name, vertices, faces, mat):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        data.materials.append(mat)
    for polygon in data.polygons:
        polygon.use_smooth = True
    return obj
