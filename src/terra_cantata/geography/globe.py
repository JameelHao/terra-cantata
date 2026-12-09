"""Resample the cached Alps DEM for a sphere-conforming regional mesh."""

import json
import math
from pathlib import Path

import numpy as np
import shapely
from scipy.ndimage import map_coordinates
from shapely.geometry import box, shape
from shapely.ops import unary_union


def prepare(root):
    ROOT = Path(root).resolve()
    DATA = ROOT / "assets/panorama"
    OUT = ROOT / "assets/globe"
    OUT.mkdir(exist_ok=True)
    meta = json.loads((DATA / "terrain-meta.json").read_text())
    source = np.load(DATA / "elevation.npy")
    w, s, e, n = meta["bounds"]
    nx = 1536
    ny = round(nx * source.shape[0] / source.shape[1])
    merc = lambda a: math.asinh(math.tan(math.radians(a)))
    lons = np.linspace(w, e, nx)
    lats = np.degrees(np.arctan(np.sinh(np.linspace(merc(n), merc(s), ny))))
    xx, yy = np.meshgrid(
        np.linspace(0, source.shape[1] - 1, nx), np.linspace(0, source.shape[0] - 1, ny)
    )
    height = map_coordinates(source, [yy, xx], order=1, mode="nearest").astype(np.float32)
    lon, lat = np.meshgrid(lons, lats)
    # Re-carve at the delivery mesh resolution. Downsampling the old lake beds can
    # interpolate a steep bank across a narrow lake; a one-cell margin prevents it.
    for feature in json.loads((DATA / "lakes.geojson").read_text())["features"]:
        coast = shape(feature["geometry"]).buffer(0.010)
        x0, y0, x1, y1 = coast.bounds
        ix = np.where((lons >= x0) & (lons <= x1))[0]
        iy = np.where((lats >= y0) & (lats <= y1))[0]
        if not len(ix) or not len(iy):
            continue
        xx, yy = np.meshgrid(lons[ix], lats[iy])
        inside = shapely.contains_xy(coast, xx, yy)
        patch = height[np.ix_(iy, ix)]
        patch[inside] = np.minimum(patch[inside], feature["properties"]["level_m"] - 12)
        height[np.ix_(iy, ix)] = patch
    edge = np.minimum.reduce(
        [(lon - w) / 0.9, (e - lon) / 0.9, (lat - s) / 0.65, (n - lat) / 0.65]
    ).clip(0, 1)
    blend = (edge * edge * (3 - 2 * edge)).astype(np.float32)
    land = unary_union(
        [
            shape(f["geometry"])
            for f in json.loads((ROOT / "assets/countries.geojson").read_text())["features"]
            if shape(f["geometry"]).intersects(box(w, s, e, n))
        ]
    )
    shapely.prepare(land)
    landmask = shapely.contains_xy(land, lon, lat).astype(np.float32)
    np.savez_compressed(
        OUT / "alps-sphere-data.npz",
        height=height,
        blend=blend,
        land=landmask,
        lons=lons,
        lats=lats,
    )
    config = {
        "radius": 160.0,
        "earth_radius_metres": 6371000.0,
        "vertical_exaggeration": 3.2,
        "anchor_lon": (w + e) / 2,
        "anchor_lat": (s + n) / 2,
        "width": nx,
        "height": ny,
        "bounds": meta["bounds"],
        "globe_segments": 512,
        "globe_rings": 256,
        "terrain_triangles": 2 * (nx - 1) * (ny - 1),
        "previous_v2_terrain_triangles": 2 * (meta["width"] - 1) * (meta["height"] - 1),
        "edge_join": "Height and material feather into the globe; outer edge tucks under the sphere. No raised rim or rectangular plinth.",
    }
    (OUT / "globe-config.json").write_text(json.dumps(config, indent=2))
    print("GLOBE_DATA", json.dumps(config), flush=True)
