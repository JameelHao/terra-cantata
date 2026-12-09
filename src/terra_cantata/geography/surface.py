"""Coordinates and sampling of the exact displayed triangles, without Blender."""

import numpy as np


def smooth(value):
    u = np.clip(value, 0, 1)
    return u * u * u * (u * (u * 6 - 15) + 10)


class Globe:
    def __init__(self, config):
        self.radius = float(config["radius"])
        self.center = np.array([0.0, 0.0, -self.radius])
        lon, lat = np.radians([config["anchor_lon"], config["anchor_lat"]])
        self.basis = np.array(
            [
                [-np.sin(lon), np.cos(lon), 0],
                [-np.sin(lat) * np.cos(lon), -np.sin(lat) * np.sin(lon), np.cos(lat)],
                [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)],
            ]
        )

    def xyz(self, lon, lat, radius=None):
        lon, lat = np.radians(lon), np.radians(lat)
        unit = np.stack(
            [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], axis=-1
        )
        return (
            (unit @ self.basis.T) * np.asarray(self.radius if radius is None else radius)[..., None]
            + self.center
        ).astype(np.float32)

    def rescale(self, positions, source_exaggeration, target_exaggeration, offset=0):
        radial = np.asarray(positions, dtype=np.float64) - self.center
        radius = np.linalg.norm(radial, axis=-1)
        height = radius - self.radius - offset
        target = (
            self.radius
            + np.maximum(height, 0) * target_exaggeration / source_exaggeration
            + np.minimum(height, 0)
        )
        return (self.center + radial * (target / radius)[..., None]).astype(np.float32)


def triangles_sample(grid, x, y):
    """Barycentric sampling, including the physical face normal at the point."""
    x = np.clip(np.asarray(x), 0, grid.shape[1] - 1.00001)
    y = np.clip(np.asarray(y), 0, grid.shape[0] - 1.00001)
    i, j = x.astype(int), y.astype(int)
    u, v = (x - i)[..., None], (y - j)[..., None]
    a, b, c, d = grid[j, i], grid[j + 1, i], grid[j + 1, i + 1], grid[j, i + 1]
    position = np.where(
        v >= u, a * (1 - v) + b * (v - u) + c * u, a * (1 - u) + c * v + d * (u - v)
    )
    normal = np.where(v >= u, np.cross(b - a, c - a), np.cross(c - a, d - a))
    normal /= np.maximum(1e-12, np.linalg.norm(normal, axis=-1, keepdims=True))
    return position, normal


def lod_state(levels, altitude):
    """Exactly one regional surface, with a continuous geometric handoff."""
    active, morph = 0, 0.0
    for item in levels[1:]:
        start, end = item["altitude_transition"]
        if not start > end > 0:
            raise ValueError("LOD transitions must descend through positive altitudes")
        if altitude <= start:
            active = item["level"]
            morph = float(smooth(np.log(start / max(altitude, 0.001)) / np.log(start / end)))
    return active, morph
