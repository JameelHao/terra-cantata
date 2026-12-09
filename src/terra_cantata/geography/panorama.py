"""Prepare wider terrain, detailed lake meshes with island holes, and shore shelves.
Run with the temporary geospatial venv (numpy, Pillow, scipy, shapely).
"""

import json
import math
import re
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from scipy.ndimage import map_coordinates
from shapely.geometry import MultiLineString, Polygon, box, mapping, shape
from shapely.ops import polygonize, unary_union


def prepare(root):
    ROOT = Path(root).resolve()
    OUT = ROOT / "assets/panorama"
    m = json.loads((OUT / "dem/manifest.json").read_text())
    z = m["zoom"]
    n = 2**z
    west, south, east, north = m["bounds"]
    tx = lambda lon: (lon + 180) / 360 * n
    ty = lambda lat: (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    xs = [j["x"] for j in m["jobs"]]
    ys = [j["y"] for j in m["jobs"]]
    minx, miny = min(xs), min(ys)
    mosaic = np.empty(((max(ys) - miny + 1) * 256, (max(xs) - minx + 1) * 256), np.float32)
    for j in m["jobs"]:
        a = np.asarray(Image.open(OUT / "dem" / j["file"]).convert("RGB")).astype(np.float32)
        h = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
        x = (j["x"] - minx) * 256
        y = (j["y"] - miny) * 256
        mosaic[y : y + 256, x : x + 256] = h
    nx = 2048
    ratio = (ty(south) - ty(north)) / (tx(east) - tx(west))
    ny = round(nx * ratio)
    gx = np.linspace((tx(west) - minx) * 256, (tx(east) - minx) * 256, nx)
    gy = np.linspace((ty(north) - miny) * 256, (ty(south) - miny) * 256, ny)
    xx, yy = np.meshgrid(gx, gy)
    height = map_coordinates(mosaic, [yy, xx], order=1, mode="nearest").astype(np.float32)
    W = 24.0
    H = W * ratio
    ZM = W / ((east - west) * 111320 * math.cos(math.radians((north + south) / 2))) * 3.2
    merc = lambda a: math.asinh(math.tan(math.radians(a)))
    ms, mn = merc(south), merc(north)

    def xy(lon, lat):
        return [(lon - west) / (east - west) * W - W / 2, (merc(lat) - ms) / (mn - ms) * H - H / 2]

    def sample(lon, lat):
        return float(
            map_coordinates(
                mosaic,
                [[(ty(lat) - miny) * 256], [(tx(lon) - minx) * 256]],
                order=1,
                mode="nearest",
            )[0]
        )

    def parts(g):
        return list(g.geoms) if g.geom_type in ["MultiPolygon", "GeometryCollection"] else [g]

    features = []
    raw = json.loads((OUT / "osm-lakes-merged.json").read_text())
    for e in raw["elements"]:
        tags = e.get("tags", {})
        name = tags.get("name", "Lake")
        if e["type"] == "way":
            coords = [(p["lon"], p["lat"]) for p in e.get("geometry", [])]
            if len(coords) < 4:
                continue
            g = Polygon(coords)
        elif e["type"] == "relation":
            outer = []
            inner = []
            for member in e.get("members", []):
                pts = [(p["lon"], p["lat"]) for p in member.get("geometry", []) if "lon" in p]
                if len(pts) > 1:
                    (inner if member.get("role") == "inner" else outer).append(pts)
            if not outer:
                continue
            polygons = list(polygonize(MultiLineString(outer)))
            if not polygons:
                continue
            g = unary_union(polygons)
            if inner:
                g = g.difference(unary_union(list(polygonize(MultiLineString(inner)))))
        else:
            continue
        g = shapely.make_valid(g).intersection(box(west, south, east, north))
        if g.is_empty:
            continue
        ele = tags.get("ele", "")
        try:
            level = float(re.match(r"[-+]?\d+(?:\.\d+)?", ele).group())
        except Exception:
            p = g.representative_point()
            level = max(5, sample(p.x, p.y))
        features.append(
            {
                "name": name,
                "geometry": g,
                "level": level,
                "source": f"https://www.openstreetmap.org/{e['type']}/{e['id']}",
                "quality": "detailed OSM",
            }
        )

    # Smaller lakes at the user's stops, from public OSM search geometry.
    for path in sorted(OUT.glob("nominatim-*.json")):
        for item in json.loads(path.read_text()):
            g = shape(item["geojson"])
            if g.geom_type not in ["Polygon", "MultiPolygon"]:
                continue
            p = g.representative_point()
            level = max(5, sample(p.x, p.y))
            features.append(
                {
                    "name": item.get("name") or item["display_name"].split(",")[0],
                    "geometry": g,
                    "level": level,
                    "source": f"https://www.openstreetmap.org/{item['osm_type']}/{item['osm_id']}",
                    "quality": "detailed OSM",
                }
            )

    # Preserve context lakes elsewhere in the full Alps. OSM replaces overlapping NE shapes.
    osm_union = unary_union([f["geometry"] for f in features])
    for f in json.loads((ROOT / "assets/lakes.geojson").read_text())["features"]:
        g = shape(f["geometry"])
        if not g.intersects(box(west + 0.01, south + 0.01, east - 0.01, north - 0.01)):
            continue
        g = g.intersection(box(west + 0.01, south + 0.01, east - 0.01, north - 0.01))
        if g.is_empty or g.area < 0.00005:
            continue
        if g.intersection(osm_union).area > g.area * 0.1:
            continue
        p = g.representative_point()
        level = max(5, sample(p.x, p.y))
        features.append(
            {
                "name": f["properties"].get("name") or "Alpine lake",
                "geometry": g,
                "level": level,
                "source": "https://www.naturalearthdata.com/",
                "quality": "Natural Earth context",
            }
        )

    lon_grid = np.linspace(west, east, nx)
    lat_grid = np.degrees(np.arctan(np.sinh(np.linspace(mn, ms, ny))))
    out = []
    geo = []
    for f in features:
        g = f["geometry"].simplify(0.000045, preserve_topology=True)
        if g.is_empty:
            continue
        # Lower lake bed and adjacent half-cell strip so terrain triangles cannot cut the coast.
        b = g.buffer(0.0035)
        x0, y0, x1, y1 = b.bounds
        idsx = np.where((lon_grid >= x0) & (lon_grid <= x1))[0]
        idsy = np.where((lat_grid >= y0) & (lat_grid <= y1))[0]
        if len(idsx) and len(idsy):
            lx, ly = np.meshgrid(lon_grid[idsx], lat_grid[idsy])
            mask = shapely.contains_xy(b, lx, ly)
            patch = height[np.ix_(idsy, idsx)]
            patch[mask] = np.minimum(patch[mask], f["level"] - 12)
            height[np.ix_(idsy, idsx)] = patch
        vertices = []
        faces = []
        shore = []
        islands = []
        for poly in parts(g):
            if poly.geom_type != "Polygon":
                continue
            triangles = shapely.constrained_delaunay_triangles(poly)
            for tri in triangles.geoms:
                points = list(tri.exterior.coords)[:3]
                k = len(vertices)
                vertices.extend([xy(*p) for p in points])
                faces.append([k, k + 1, k + 2])
            shore.append([xy(*p) for p in poly.exterior.coords])
            for hole in poly.interiors:
                h = Polygon(hole)
                islands.append(
                    {
                        "ring": [xy(*p) for p in hole.coords],
                        "triangles": [
                            [xy(*p) for p in list(t.exterior.coords)[:3]]
                            for t in shapely.constrained_delaunay_triangles(h).geoms
                        ],
                    }
                )
        out.append(
            {
                "name": f["name"],
                "level_m": f["level"],
                "source": f["source"],
                "quality": f["quality"],
                "vertices": vertices,
                "faces": faces,
                "shore": shore,
                "islands": islands,
            }
        )
        geo.append(
            {
                "type": "Feature",
                "properties": {"name": f["name"], "source": f["source"], "level_m": f["level"]},
                "geometry": mapping(g),
            }
        )
    np.save(OUT / "elevation.npy", height)
    meta = {
        "bounds": m["bounds"],
        "width": nx,
        "height": ny,
        "world_width": W,
        "world_height": H,
        "z_per_meter": ZM,
        "vertical_exaggeration": 3.2,
        "zoom": z,
        "min_m": float(height.min()),
        "max_m": float(height.max()),
        "source": "https://registry.opendata.aws/terrain-tiles/",
        "lake_count": len(out),
        "detailed_osm_lakes": sum(f["quality"] == "detailed OSM" for f in out),
    }
    (OUT / "terrain-meta.json").write_text(json.dumps(meta, indent=2))
    (OUT / "lake-meshes.json").write_text(
        json.dumps(out, separators=(",", ":"), ensure_ascii=False)
    )
    (OUT / "lakes.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": geo}, ensure_ascii=False)
    )
    # Clip the sea to coast polygons. A full-map water plane would flood low inland plains.
    land = unary_union(
        [
            shape(f["geometry"])
            for f in json.loads((ROOT / "assets/countries.geojson").read_text())["features"]
            if shape(f["geometry"]).intersects(box(west, south, east, north))
        ]
    )
    ocean = box(west, south, east, north).difference(land)
    sea_vertices = []
    sea_faces = []
    for poly in parts(ocean):
        if poly.geom_type != "Polygon":
            continue
        for tri in shapely.constrained_delaunay_triangles(poly).geoms:
            k = len(sea_vertices)
            sea_vertices.extend([xy(*p) for p in list(tri.exterior.coords)[:3]])
            sea_faces.append([k, k + 1, k + 2])
    (OUT / "sea-mesh.json").write_text(
        json.dumps(
            {
                "vertices": sea_vertices,
                "faces": sea_faces,
                "source": "Natural Earth country coast polygons; ocean only",
            },
            separators=(",", ":"),
        )
    )
    (OUT / "sources.json").write_text(
        json.dumps(
            {
                "terrain": meta,
                "lake_attribution": "© OpenStreetMap contributors / ODbL; Natural Earth public domain context lakes",
                "osm_endpoint": "https://overpass.osm.ch/api/interpreter",
                "osm_source": "https://www.openstreetmap.org/copyright",
                "photo_sources": "../personal/winter-spring-sources.json",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("PREPARED", json.dumps(meta), flush=True)
    print(
        "LAKES",
        [
            (x["name"], x["quality"], len(x["vertices"]), len(x["islands"]), x["level_m"])
            for x in out
        ],
        flush=True,
    )
