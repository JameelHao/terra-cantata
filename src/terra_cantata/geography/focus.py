"""Native DEM focus meshes stitched into the existing globe LOD5 surface."""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter1d, map_coordinates

from terra_cantata.geography.tiles import parent_grid, tile_path, tiles_for_regions


def prepare(root, cfg, prepared="assets/production-v11"):
    ROOT = Path(root).resolve()
    OUT = ROOT / prepared
    OUT.mkdir(parents=True, exist_ok=True)
    CFG = cfg
    GEO = json.loads((ROOT / "assets/cinematic/lod-config.json").read_text())
    EXAG = cfg["vertical_exaggeration"]
    R = GEO["radius"]
    C = np.array([0, 0, -R])
    ZM = R / GEO["earth_radius_metres"] * EXAG
    lo0, la0 = np.radians([GEO["anchor_lon"], GEO["anchor_lat"]])
    B = np.array(
        [
            [-np.sin(lo0), np.cos(lo0), 0],
            [-np.sin(la0) * np.cos(lo0), -np.sin(la0) * np.sin(lo0), np.cos(la0)],
            [np.cos(la0) * np.cos(lo0), np.cos(la0) * np.sin(lo0), np.sin(la0)],
        ]
    )
    merc = lambda a: np.arcsinh(np.tan(np.radians(a)))
    lakes = json.loads((ROOT / "assets/panorama/lakes.geojson").read_text())["features"]

    def xyz(lon, lat, radius):
        lo, la = np.radians(lon), np.radians(lat)
        p = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1) @ B.T
        return (p * np.asarray(radius)[..., None] + C).astype(np.float32)

    def ease(v):
        v = np.clip(v, 0, 1)
        return v * v * v * (v * (v * 6 - 15) + 10)

    def rescale(points):
        radial = np.asarray(points, np.float64) - C
        radius = np.linalg.norm(radial, axis=-1)
        new_radius = (
            R
            + np.maximum(radius - R, 0) * (EXAG / GEO["vertical_exaggeration"])
            + np.minimum(radius - R, 0)
        )
        return (C + radial * (new_radius / radius)[..., None]).astype(np.float32)

    def triangles_sample(grid, x, y):
        """Evaluate the actual NW-SE mesh triangles, rather than a bilinear surface."""
        x = np.clip(x, 0, grid.shape[1] - 1.00001)
        y = np.clip(y, 0, grid.shape[0] - 1.00001)
        i, j = x.astype(int), y.astype(int)
        u = (x - i)[..., None]
        v = (y - j)[..., None]
        a, b, c, d = grid[j, i], grid[j + 1, i], grid[j + 1, i + 1], grid[j, i + 1]
        position = np.where(
            v >= u, a * (1 - v) + b * (v - u) + c * u, a * (1 - u) + c * v + d * (u - v)
        )
        normal = np.where(v >= u, np.cross(b - a, c - a), np.cross(c - a, d - a))
        normal /= np.maximum(1e-12, np.linalg.norm(normal, axis=-1, keepdims=True))
        return position, normal

    def grid_sample(grid, bounds, lon, lat):
        w, s, e, n = bounds
        return triangles_sample(
            grid,
            (np.asarray(lon) - w) / (e - w) * (grid.shape[1] - 1),
            (n - np.asarray(lat)) / (n - s) * (grid.shape[0] - 1),
        )

    def uv_from_lonlat(lon, lat):
        return np.stack([(lon + 180) / 360, (lat + 90) / 180], axis=-1).astype(np.float32)

    needed = tiles_for_regions(CFG["focus_regions"], parent_grid(ROOT))
    absent = [t for t in needed if not tile_path(ROOT, *t).is_file()]
    if absent:
        raise FileNotFoundError(
            f"{len(absent)} DEM tiles are missing; run prepare_world_data.py --download"
        )
    tiles = {}
    for x, y in needed:
        with Image.open(tile_path(ROOT, x, y)) as im:
            assert im.size == (256, 256)
            rgb = np.asarray(im.convert("RGB")).astype(np.float32)
        tiles[(x, y)] = rgb[:, :, 0] * 256 + rgb[:, :, 1] + rgb[:, :, 2] / 256 - 32768
    print("V11_DEM_VERIFIED", len(tiles), flush=True)

    parent = rescale(np.load(ROOT / "assets/cinematic/level-5.npz")["target"])
    rows, cols = parent.shape[:2]
    pw, ps, pe, pn = GEO["patch_bounds"]
    xline = np.linspace(pw, pe, cols)
    yline = np.linspace(pn, ps, rows)
    regions = []
    regional_grids = {}
    factor = 8
    for region in CFG["focus_regions"]:
        w, s, e, n = region["bounds"]
        i0, i1 = np.searchsorted(xline, [w, e])
        j0, j1 = np.searchsorted(-yline, [-n, -s])
        local_w, local_e = xline[i0], xline[i1]
        local_n, local_s = yline[j0], yline[j1]
        tx0 = int((local_w + 180) / 360 * 2048) - 1
        tx1 = int((local_e + 180) / 360 * 2048) + 1
        ty0 = int((1 - merc(local_n) / np.pi) * 1024) - 1
        ty1 = int((1 - merc(local_s) / np.pi) * 1024) + 1
        mosaic = np.block([[tiles[x, y] for x in range(tx0, tx1 + 1)] for y in range(ty0, ty1 + 1)])
        # Lower lake interiors only. Preserve the real land outside each shoreline.
        for feature in lakes:
            geom = feature["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            coords = np.asarray([p for poly in polys for ring in poly for p in ring])
            if (
                coords[:, 0].max() < local_w
                or coords[:, 0].min() > local_e
                or coords[:, 1].max() < local_s
                or coords[:, 1].min() > local_n
            ):
                continue
            mask = Image.new("L", (mosaic.shape[1], mosaic.shape[0]), 0)
            draw = ImageDraw.Draw(mask)
            for poly in polys:
                for k, ring in enumerate(poly):
                    draw.polygon(
                        [
                            (
                                (p[0] + 180) / 360 * 2048 * 256 - tx0 * 256 - 0.5,
                                (1 - merc(p[1]) / np.pi) * 1024 * 256 - ty0 * 256 - 0.5,
                            )
                            for p in ring
                        ],
                        fill=1 if k == 0 else 0,
                    )
            wet = np.asarray(mask).astype(bool)
            mosaic[wet] = np.minimum(mosaic[wet], feature["properties"]["level_m"] - 6)
        fx, fy = (i1 - i0) * factor + 1, (j1 - j0) * factor + 1
        lo, la = np.meshgrid(np.linspace(local_w, local_e, fx), np.linspace(local_n, local_s, fy))
        dem = map_coordinates(
            mosaic,
            [
                (1 - merc(la) / np.pi) * 1024 * 256 - ty0 * 256 - 0.5,
                (lo + 180) / 360 * 2048 * 256 - tx0 * 256 - 0.5,
            ],
            order=1,
            mode="nearest",
        )
        true = xyz(lo, la, R + np.maximum(dem, 0) * ZM)
        xx, yy = np.meshgrid(np.linspace(0, i1 - i0, fx), np.linspace(0, j1 - j0, fy))
        basis_grid, _ = triangles_sample(parent[j0 : j1 + 1, i0 : i1 + 1], xx, yy)
        ii, jj = np.meshgrid(np.arange(fx), np.arange(fy))
        fade = ease(np.minimum.reduce([ii / 16, (fx - 1 - ii) / 16, jj / 16, (fy - 1 - jj) / 16]))
        target_grid = basis_grid * (1 - fade[..., None]) + true * fade[..., None]
        # An outer ring of unrefined parent cells closes the patch with no overlap.
        coarse = parent[j0 - 1 : j1 + 2, i0 - 1 : i1 + 2].copy()
        cr, cc = coarse.shape[:2]
        coarse_ids = np.arange(cr * cc, dtype=np.int32).reshape(cr, cc)
        ids = np.empty((fy, fx), np.int32)
        ids[::factor, ::factor] = coarse_ids[1:-1, 1:-1]
        added = (ii % factor != 0) | (jj % factor != 0)
        ids[added] = np.arange(cr * cc, cr * cc + added.sum(), dtype=np.int32)
        basis = np.concatenate([coarse.reshape(-1, 3), basis_grid[added]])
        target = np.concatenate([coarse.reshape(-1, 3), target_grid[added]])
        target[ids[::factor, ::factor].ravel()] = target_grid[::factor, ::factor].reshape(-1, 3)
        plo, pla = np.meshgrid(xline[i0 - 1 : i1 + 2], yline[j0 - 1 : j1 + 2])
        uv = np.concatenate(
            [uv_from_lonlat(plo, pla).reshape(-1, 2), uv_from_lonlat(lo, la)[added]]
        )
        a, b, c, d = (
            ids[:-1, :-1].ravel(),
            ids[1:, :-1].ravel(),
            ids[1:, 1:].ravel(),
            ids[:-1, 1:].ravel(),
        )
        faces = [np.column_stack([a, b, c]), np.column_stack([a, c, d])]
        stitch = []

        def fan(polygon):
            stitch.extend(  # noqa: B023 - fan is called within the same iteration
                (polygon[0], polygon[k], polygon[k + 1]) for k in range(1, len(polygon) - 1)
            )

        for i in range(i1 - i0):
            edge = ids[0, i * factor : (i + 1) * factor + 1].tolist()
            fan([int(coarse_ids[0, i + 1]), *edge, int(coarse_ids[0, i + 2])])
            edge = ids[-1, i * factor : (i + 1) * factor + 1].tolist()
            fan([int(coarse_ids[-1, i + 1]), int(coarse_ids[-1, i + 2]), *edge[::-1]])
        for j in range(j1 - j0):
            edge = ids[j * factor : (j + 1) * factor + 1, 0].tolist()
            fan([int(coarse_ids[j + 1, 0]), int(coarse_ids[j + 2, 0]), *edge[::-1]])
            edge = ids[j * factor : (j + 1) * factor + 1, -1].tolist()
            fan([int(coarse_ids[j + 1, -1]), *edge, int(coarse_ids[j + 2, -1])])
        for j, i in [(0, 0), (0, cc - 2), (cr - 2, 0), (cr - 2, cc - 2)]:
            a, b, c, d = (
                coarse_ids[j, i],
                coarse_ids[j + 1, i],
                coarse_ids[j + 1, i + 1],
                coarse_ids[j, i + 1],
            )
            stitch.extend([(a, b, c), (a, c, d)])
        faces = np.concatenate([*faces, np.asarray(stitch, np.int32)])
        filename = f"focus-{region['id']}.npz"
        np.savez_compressed(
            OUT / filename,
            basis=basis.astype(np.float32),
            target=target.astype(np.float32),
            uv=uv,
            faces=faces,
        )
        regional_grids[region["id"]] = (target_grid, [local_w, local_s, local_e, local_n])
        record = {
            **region,
            "file": filename,
            "refined_bounds": [local_w, local_s, local_e, local_n],
            "parent_hole_cells": [int(i0 - 1), int(j0 - 1), int(i1 + 1), int(j1 + 1)],
            "vertices": len(basis),
            "triangles": len(faces),
            "factor": factor,
            "spacing_metres": [
                (local_e - local_w) * 111320 * math.cos(math.radians((s + n) / 2)) / (fx - 1),
                (local_n - local_s) * 111320 / (fy - 1),
            ],
        }
        regions.append(record)
        print("V11_FOCUS_READY", region["name"], len(faces), flush=True)

    def surface_samples(lon, lat):
        p, normal = grid_sample(parent, [pw, ps, pe, pn], lon, lat)
        targets = {}
        for ident, (grid, bounds) in regional_grids.items():
            w, s, e, n = bounds
            inside = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
            pp, nn = p.copy(), normal.copy()
            if inside.any():
                pp[inside], nn[inside] = grid_sample(grid, bounds, lon[inside], lat[inside])
            targets[ident] = (pp, nn)
        return p, normal, targets

    stop_positions = []
    for i, stop in enumerate(CFG["stops"]):
        lon = np.array([stop["lon"]])
        lat = np.array([stop["lat"]])
        p, n, targets = surface_samples(lon, lat)
        ident = next(r["id"] for r in regions if i in r["stops"])
        fine, normal = targets[ident]
        stop_positions.append(
            {
                "name": stop["name"],
                "region": ident,
                "base": p[0].tolist(),
                "fine": fine[0].tolist(),
                "normal": normal[0].tolist(),
            }
        )

    routes = []
    listing = OUT / "routes.json"
    sources = (
        [leg["source"] for leg in json.loads(listing.read_text())["legs"]]
        if listing.is_file()
        else ["osrm_bundled"] * (len(CFG["stops"]) - 1)
    )
    for i, (a, b) in enumerate(zip(CFG["stops"][:-1], CFG["stops"][1:])):
        data = json.loads((OUT / f"road-{i}.json").read_text())
        assert data["code"] == "Ok"
        coords = np.asarray(data["routes"][0]["geometry"]["coordinates"])
        coords = np.vstack([[a["lon"], a["lat"]], coords, [b["lon"], b["lat"]]])
        delta = np.diff(coords, axis=0) * [
            111320 * math.cos(math.radians(coords[:, 1].mean())),
            111320,
        ]
        arc = np.r_[0, np.cumsum(np.linalg.norm(delta, axis=1))]
        count = max(1400, min(14000, int(arc[-1] / 55)))
        positions = np.linspace(0, arc[-1], count)
        ll = np.column_stack([np.interp(positions, arc, coords[:, d]) for d in range(2)])
        # Retain road bends; a tiny filter removes digitisation chatter only.
        ll = gaussian_filter1d(ll, 0.65, axis=0, mode="nearest")
        ll[0] = [a["lon"], a["lat"]]
        ll[-1] = [b["lon"], b["lat"]]
        p, n, targets = surface_samples(ll[:, 0], ll[:, 1])
        up = p - C
        up /= np.linalg.norm(up, axis=1, keepdims=True)
        baseline = p + n * 0.0024 + up * 0.0009
        archive = {"lonlat": ll.astype(np.float32), "base": baseline.astype(np.float32)}
        for ident, (pp, nn) in targets.items():
            archive[f"focus_{ident}"] = (pp + nn * 0.0024 + up * 0.0009).astype(np.float32)
        file = f"route-{i}.npz"
        np.savez_compressed(OUT / file, **archive)
        routes.append(
            {
                "file": file,
                "points": count,
                "distance_metres": data["routes"][0]["distance"],
                "from": a["name"],
                "to": b["name"],
            }
        )
        print("V11_ROUTE_READY", a["name"], b["name"], count, flush=True)

    report = {
        "scene_geometry_input": {
            k: CFG[k] for k in ("stops", "focus_regions", "vertical_exaggeration")
        },
        "vertical_exaggeration": EXAG,
        "native_dem_zoom": 11,
        "regions": regions,
        "stops": stop_positions,
        "routes": routes,
        "globe_join": "Original single-surface globe boundary retained. Focus geometry replaces parent faces and begins on their exact triangles.",
        "route_sources": sources,
        "route_note": "OSRM/OpenStreetMap road-network illustrations or direct great-circle lines (see route_sources), reprojected onto displayed terrain. Not recorded travel GPS.",
    }
    (OUT / "preparation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("V11_DATA_READY", flush=True)
