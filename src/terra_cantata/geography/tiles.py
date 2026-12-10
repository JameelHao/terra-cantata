"""Native DEM tiles (Terrarium encoding, zoom 11) for any set of focus regions."""

import math
from pathlib import Path
from urllib.request import Request, urlopen

ZOOM = 11
SOURCE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
STORE = "assets/production-v11/dem-z11"  # shared tile store, whatever the itinerary


def _merc(lat):
    return math.asinh(math.tan(math.radians(lat)))


def tile_x(lon):
    return int((lon + 180) / 360 * 2**ZOOM)


def tile_y(lat):
    return int((1 - _merc(lat) / math.pi) * 2 ** (ZOOM - 1))


def parent_grid(root):
    """Longitude and latitude lines of the coarse regional surface that focus meshes replace."""
    import json

    import numpy as np

    root = Path(root)
    geo = json.loads((root / "assets/cinematic/lod-config.json").read_text())
    with np.load(root / "assets/cinematic/level-5.npz") as data:
        rows, cols = data["target"].shape[:2]
    w, s, e, n = geo["patch_bounds"]
    return np.linspace(w, e, cols), np.linspace(n, s, rows)


def refined_bounds(bounds, grid):
    """Focus bounds snapped outward to the parent grid, with their grid indexes."""
    import numpy as np

    xline, yline = grid
    w, s, e, n = bounds
    i0, i1 = np.searchsorted(xline, [w, e])
    j0, j1 = np.searchsorted(-yline, [-n, -s])
    return (xline[i0], yline[j1], xline[i1], yline[j0]), (i0, i1, j0, j1)


def tiles_for_bounds(bounds, grid):
    (w, s, e, n), _ = refined_bounds(bounds, grid)
    xs = range(tile_x(w) - 1, tile_x(e) + 2)
    ys = range(tile_y(n) - 1, tile_y(s) + 2)
    return [(x, y) for y in ys for x in xs]


def tiles_for_regions(regions, grid):
    return sorted({t for r in regions for t in tiles_for_bounds(r["bounds"], grid)})


def tile_path(root, x, y):
    return Path(root) / STORE / f"{ZOOM}-{x}-{y}.png"


def missing_tiles(root, regions, grid=None):
    grid = parent_grid(root) if grid is None else grid
    return [t for t in tiles_for_regions(regions, grid) if not tile_path(root, *t).is_file()]


def download_tiles(root, tiles, log=print):
    """Fetch public tiles anonymously. Only tile indexes are sent, never places."""
    for count, (x, y) in enumerate(tiles, start=1):
        target = tile_path(root, x, y)
        target.parent.mkdir(parents=True, exist_ok=True)
        request = Request(
            SOURCE.format(z=ZOOM, x=x, y=y), headers={"User-Agent": "TerraCantata/0.1"}
        )
        temporary = target.with_name(target.name + ".partial")
        with urlopen(request, timeout=90) as response:
            temporary.write_bytes(response.read())
        temporary.replace(target)
        if count % 25 == 0 or count == len(tiles):
            log(f"DEM_TILES {count}/{len(tiles)}")
