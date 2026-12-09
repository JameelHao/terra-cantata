"""Detailed vector lakes and islands on the same curved geographic surface."""

import json
import math

import numpy as np

from terra_cantata.geography.surface import Globe

from .world_mesh import material, mesh


def build_water(scene, data_root, geo, exaggeration):
    meta = json.loads((data_root / "assets/panorama/terrain-meta.json").read_text())
    west, south, east, north = meta["bounds"]
    width, height = meta["world_width"], meta["world_height"]
    south_m, north_m = [math.asinh(math.tan(math.radians(v))) for v in (south, north)]
    globe = Globe(geo)
    scale = geo["radius"] / geo["earth_radius_metres"] * exaggeration
    water = material("TC / lake water", (0.065, 0.25, 0.29), 0.32)
    shader = water.node_tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = 1.333
    shader.inputs["Specular IOR Level"].default_value = 0.35
    island_material = material("TC / lake islands", (0.12, 0.19, 0.075), 0.8)

    def bend(points, z):
        points = np.asarray(points)
        lon = west + (points[:, 0] / width + 0.5) * (east - west)
        lat = np.degrees(
            np.arctan(np.sinh(south_m + (points[:, 1] / height + 0.5) * (north_m - south_m)))
        )
        return globe.xyz(lon, lat, geo["radius"] + z)

    objects = []
    for lake in json.loads((data_root / "assets/panorama/lake-meshes.json").read_text()):
        original = np.asarray(lake["vertices"])
        out = []
        for face in lake["faces"]:
            stack = [original[face]]
            while stack:
                tri = stack.pop()
                lengths = [np.linalg.norm(tri[(i + 1) % 3] - tri[i]) for i in range(3)]
                i = int(np.argmax(lengths))
                if lengths[i] > 0.30:
                    a, b, c = tri[i], tri[(i + 1) % 3], tri[(i + 2) % 3]
                    mid = (a + b) * 0.5
                    stack.extend([np.array([a, mid, c]), np.array([mid, b, c])])
                else:
                    out.extend(tri)
        if out:
            obj = mesh(
                "TC / lake / " + lake["name"],
                bend(out, max(0, lake["level_m"]) * scale + 0.00065),
                np.arange(len(out)).reshape(-1, 3),
                water,
            )
            obj["tc.role"] = "water"
            objects.append(obj)
        for k, island in enumerate(lake["islands"]):
            points = np.asarray(island["triangles"]).reshape(-1, 2)
            if not len(points):
                continue
            obj = mesh(
                "TC / island / " + lake["name"] + str(k),
                bend(points, max(0, lake["level_m"]) * scale + 0.004),
                np.arange(len(points)).reshape(-1, 3),
                island_material,
            )
            obj["tc.role"] = "island"
            objects.append(obj)
    return objects
