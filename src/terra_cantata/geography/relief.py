"""Build nested, non-overlapping globe patches and geographic season fields.

Run with the geospatial Python environment. No network access is needed here.
Each level starts exactly on the previous level's triangles, then geomorphs.
"""

import json
import math
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from shapely.geometry import box, shape
from shapely.ops import unary_union


def prepare(root):
    ROOT = Path(root).resolve()
    SRC = ROOT / "assets/globe"
    DATA = ROOT / "assets/panorama"
    OUT = ROOT / "assets/cinematic"
    OUT.mkdir(exist_ok=True)
    config = json.loads((SRC / "globe-config.json").read_text())
    # Recover the original zoom-9 elevation samples instead of resampling V4's
    # already reduced DEM. The raw cache contains roughly 200 m ground samples.
    config["vertical_exaggeration"] = 1.9
    manifest = json.loads((DATA / "dem/manifest.json").read_text())
    tiles = manifest["jobs"]
    minx = min(j["x"] for j in tiles)
    maxx = max(j["x"] for j in tiles)
    miny = min(j["y"] for j in tiles)
    maxy = max(j["y"] for j in tiles)
    mosaic = np.empty(((maxy - miny + 1) * 256, (maxx - minx + 1) * 256), np.float32)
    for job in tiles:
        rgb = np.asarray(Image.open(DATA / "dem" / job["file"]).convert("RGB")).astype(np.float32)
        tile = rgb[:, :, 0] * 256 + rgb[:, :, 1] + rgb[:, :, 2] / 256 - 32768
        x = (job["x"] - minx) * 256
        y = (job["y"] - miny) * 256
        mosaic[y : y + 256, x : x + 256] = tile
    west, south, east, north = config["bounds"]
    count = 2 ** manifest["zoom"]
    nx = 4096
    ny = 2766
    mapx = lambda lon: (lon + 180) / 360 * count * 256 - minx * 256
    mapy = (
        lambda lat: (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) * 0.5 * count * 256
        - miny * 256
    )
    xx, yy = np.meshgrid(
        np.linspace(mapx(west), mapx(east), nx), np.linspace(mapy(north), mapy(south), ny)
    )
    source = map_coordinates(mosaic, [yy, xx], order=1, mode="nearest").astype(np.float32)
    lon_grid = np.linspace(west, east, nx)
    lat_grid = np.degrees(
        np.arctan(
            np.sinh(
                np.linspace(
                    np.arcsinh(np.tan(np.radians(north))), np.arcsinh(np.tan(np.radians(south))), ny
                )
            )
        )
    )
    for feature in json.loads((DATA / "lakes.geojson").read_text())["features"]:
        coast = shape(feature["geometry"]).buffer(0.004)
        x0, y0, x1, y1 = coast.bounds
        ix = np.where((lon_grid >= x0) & (lon_grid <= x1))[0]
        iy = np.where((lat_grid >= y0) & (lat_grid <= y1))[0]
        if not len(ix) or not len(iy):
            continue
        lx, ly = np.meshgrid(lon_grid[ix], lat_grid[iy])
        inside = shapely.contains_xy(coast, lx, ly)
        patch = source[np.ix_(iy, ix)]
        patch[inside] = np.minimum(patch[inside], feature["properties"]["level_m"] - 12)
        source[np.ix_(iy, ix)] = patch
    np.save(OUT / "elevation.npy", source)
    meta = json.loads((DATA / "terrain-meta.json").read_text())
    meta.update({"width": nx, "height": ny, "vertical_exaggeration": 1.9})
    (OUT / "terrain-meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    del mosaic, xx, yy
    w, s, e, n = config["bounds"]
    R = config["radius"]
    ZM = R / config["earth_radius_metres"] * config["vertical_exaggeration"]
    merc = lambda a: np.arcsinh(np.tan(np.radians(a)))
    lon0 = math.radians(config["anchor_lon"])
    lat0 = math.radians(config["anchor_lat"])
    B = np.array(
        [
            [-math.sin(lon0), math.cos(lon0), 0],
            [-math.sin(lat0) * math.cos(lon0), -math.sin(lat0) * math.sin(lon0), math.cos(lat0)],
            [math.cos(lat0) * math.cos(lon0), math.cos(lat0) * math.sin(lon0), math.sin(lat0)],
        ]
    )

    def xyz(lon, lat, radius):
        lo = np.radians(lon)
        la = np.radians(lat)
        p = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1) @ B.T
        p *= np.asarray(radius)[..., None]
        p[..., 2] -= R
        return p.astype(np.float32)

    def ease(t):
        t = np.clip(t, 0, 1)
        return t * t * t * (t * (t * 6 - 15) + 10)

    def blend_at(lon, lat):
        return ease(
            np.minimum.reduce(
                [(lon - w) / 0.9, (e - lon) / 0.9, (lat - s) / 0.65, (n - lat) / 0.65]
            )
        )

    def sample(a, lon, lat):
        x = (lon - w) / (e - w) * (a.shape[1] - 1)
        y = (merc(n) - merc(lat)) / (merc(n) - merc(s)) * (a.shape[0] - 1)
        return map_coordinates(a, [y, x], order=1, mode="nearest")

    def subdivide_triangles(old, rows, cols):
        """Barycentric upsampling on a fixed top-left/bottom-right diagonal."""
        xx, yy = np.meshgrid(
            np.linspace(0, old.shape[1] - 1, cols), np.linspace(0, old.shape[0] - 1, rows)
        )
        ix = np.minimum(xx.astype(int), old.shape[1] - 2)
        iy = np.minimum(yy.astype(int), old.shape[0] - 2)
        u = (xx - ix)[..., None]
        v = (yy - iy)[..., None]
        a = old[iy, ix]
        b = old[iy + 1, ix]
        c = old[iy + 1, ix + 1]
        d = old[iy, ix + 1]
        return np.where(
            v >= u, a * (1 - v) + b * (v - u) + c * u, a * (1 - u) + c * v + d * (u - v)
        ).astype(np.float32)

    # The patch boundary lies exactly on the global sphere's grid. The global mesh
    # omits these cells, so no complete globe remains underneath the Alps.
    step = 360 / config["globe_segments"]
    pw = math.floor(w / step) * step
    pe = math.ceil(e / step) * step
    ps = math.floor(s / step) * step
    pn = math.ceil(n / step) * step
    base_x = round((pe - pw) / step)
    base_y = round((pn - ps) / step)
    scales = [(1, 1), (4, 8), (8, 16), (16, 32), (32, 64), (64, 128)]
    thresholds = [None, [250, 150], [120, 75], [65, 40], [35, 18], [16, 10.5]]
    previous = None
    base = None
    levels = []
    for index, (sx, sy) in enumerate(scales):
        cols = base_x * sx + 1
        rows = base_y * sy + 1
        lo, la = np.meshgrid(np.linspace(pw, pe, cols), np.linspace(pn, ps, rows))
        if index == 0:
            target = xyz(lo, la, R)
            basis = target.copy()
            base = target.copy()
        else:
            # Prefilter heights, not just vertices, to remove subpixel ridges.
            sigma = max(0.25, 0.55 * source.shape[1] / cols)
            ph = np.maximum(sample(gaussian_filter(source, sigma), lo, la), 0)
            target = xyz(lo, la, R + ph * ZM * blend_at(lo, la))
            coarse_sphere = subdivide_triangles(base, rows, cols)
            pin = ease(
                np.minimum.reduce(
                    [(lo - pw) / 0.45, (pe - lo) / 0.45, (la - ps) / 0.45, (pn - la) / 0.45]
                )
            )
            target = coarse_sphere * (1 - pin[..., None]) + target * pin[..., None]
            basis = subdivide_triangles(previous, rows, cols)
        uv = np.stack([(lo + 180) / 360, (la + 90) / 180], axis=-1).astype(np.float32)
        filename = f"level-{index}.npz"
        np.savez_compressed(OUT / filename, basis=basis, target=target, uv=uv)
        levels.append(
            {
                "level": index,
                "file": filename,
                "rows": rows,
                "cols": cols,
                "triangles": 2 * (rows - 1) * (cols - 1),
                "altitude_transition": thresholds[index],
                "relief": index > 0,
                "boundary_error": float(np.max(np.abs(target[0] - basis[0]))) if index else 0,
            }
        )
        previous = target
        print("PREPARED_LOD", index, cols, rows, levels[-1]["triangles"], flush=True)

    # Independent geographic fields give every LOD exactly the same seasonal
    # colors; snow no longer depends on the mesh's changing vertex normals.
    nx, ny = 3072, 2304
    lo, la = np.meshgrid(np.linspace(w, e, nx), np.linspace(n, s, ny))
    h = sample(source, lo, la)
    dy = (n - s) * 111320 / (ny - 1)
    dx = (e - w) * 111320 * np.cos(np.radians(la)) / (nx - 1)
    gy, gx = np.gradient(h)
    slope_up = 1 / np.sqrt(1 + (gx / dx) ** 2 + (gy / dy) ** 2)
    water = np.zeros_like(h, dtype=np.float32)
    for f in json.loads((DATA / "lakes.geojson").read_text())["features"]:
        g = shape(f["geometry"])
        x0, y0, x1, y1 = g.bounds
        ix = np.where((lo[0] >= x0) & (lo[0] <= x1))[0]
        iy = np.where((la[:, 0] >= y0) & (la[:, 0] <= y1))[0]
        if len(ix) and len(iy):
            water[np.ix_(iy, ix)] = np.maximum(
                water[np.ix_(iy, ix)],
                shapely.contains_xy(g, lo[np.ix_(iy, ix)], la[np.ix_(iy, ix)]),
            )
    land = unary_union(
        [
            shape(f["geometry"])
            for f in json.loads((ROOT / "assets/countries.geojson").read_text())["features"]
            if shape(f["geometry"]).intersects(box(w, s, e, n))
        ]
    )
    shapely.prepare(land)
    landmask = shapely.contains_xy(land, lo, la)
    fields = np.stack(
        [np.maximum(h, 0) / 6000, slope_up, water, blend_at(lo, la) * landmask], axis=-1
    ).astype(np.float32)
    # A mipmapped world-space normal texture remains identical at topology swaps.
    # Smooth vertex normals alone would change when a parent face is subdivided.
    lor = np.radians(lo)
    lar = np.radians(la)
    east = np.stack([-np.sin(lor), np.cos(lor), np.zeros_like(lor)], axis=-1) @ B.T
    north = (
        np.stack([-np.sin(lar) * np.cos(lor), -np.sin(lar) * np.sin(lor), np.cos(lar)], axis=-1)
        @ B.T
    )
    up = (
        np.stack([np.cos(lar) * np.cos(lor), np.cos(lar) * np.sin(lor), np.sin(lar)], axis=-1) @ B.T
    )
    normal = up - east * (gx / dx * 1.9)[..., None] + north * (gy / dy * 1.9)[..., None]
    normal = normal / np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = normal * (1 - water[..., None]) + up * water[..., None]
    normal_rgba = np.concatenate([(normal + 1) * 0.5, np.ones((*h.shape, 1))], axis=-1).astype(
        np.float32
    )
    np.savez_compressed(OUT / "season-fields.npz", fields=fields, normals=normal_rgba)
    lod_config = {
        **config,
        "width": 4096,
        "height": 2766,
        "terrain_triangles": levels[-1]["triangles"],
        "edge_join": "Single regional surface with shared coarse spherical boundary; no overlapping globe surface.",
        "patch_bounds": [pw, ps, pe, pn],
        "patch_base_cells": [base_x, base_y],
        "levels": levels,
        "global_triangles_without_patch": config["globe_segments"] * config["globe_rings"] * 2
        - levels[0]["triangles"],
        "season_fields_bounds": [w, s, e, n],
        "season_fields_size": [nx, ny],
        "method": "One active regional surface, barycentric geomorph and a stitched high-resolution focal corridor. No overlapping terrain.",
        "season_method": "Shared geographic material: NASA January to May plus identical Alps altitude snow on every LOD.",
    }
    (OUT / "lod-config.json").write_text(json.dumps(lod_config, indent=2) + "\n")
    print("LOD_DATA_READY", flush=True)
