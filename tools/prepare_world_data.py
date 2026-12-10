"""Acquire public inputs, then build geography without a historical checkout."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.geography.assets import acquire, digest
from terra_cantata.geography.cache import geometry_input, validate_prepared_geometry
from terra_cantata.geography.routes import resolve_routes
from terra_cantata.geography.tiles import (
    STORE,
    download_tiles,
    missing_tiles,
    parent_grid,
    tile_path,
    tiles_for_regions,
)
from terra_cantata.media.library import AssetLibrary
from terra_cantata.scene.plan import compile_scene, prepared_cache


def world_inputs_path(root, project):
    return Path(root) / "inputs" / f"{project['id']}.json"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-root", type=Path, default=ROOT / ".local/world")
    p.add_argument("--import-from", type=Path)
    p.add_argument(
        "--library",
        nargs="?",
        const="",
        type=str,
        help="Also take verified files from the asset library (optionally give its root)",
    )
    p.add_argument(
        "--download",
        action="store_true",
        help="Fetch missing public inputs, including DEM tiles for new focus regions",
    )
    p.add_argument(
        "--fetch-roads",
        action="store_true",
        help="Ask the public OSRM server for road routes between new stops (sends their "
        "coordinates); otherwise new legs are drawn as direct great-circle lines",
    )
    p.add_argument("--rebuild", action="store_true")
    p.add_argument("--project", type=Path, default=ROOT / "examples/alps-six-stops/project.json")
    p.add_argument("--preset", type=Path, default=ROOT / "presets/world/alps-world.v1.json")
    args = p.parse_args()
    root = args.data_root.resolve()
    read = lambda path: json.loads(path.read_text())
    manifest = read(ROOT / "presets/world/assets.v1.json")
    records = acquire(
        manifest,
        root,
        ROOT,
        import_from=args.import_from,
        download=args.download,
        sources_only=args.rebuild,
        library=None if args.library is None else AssetLibrary(args.library or None),
        bundled_root=ROOT / "data/alps/world",
    )
    project = read(args.project)
    plan = compile_scene(project, read(args.preset))
    cache = prepared_cache(project)
    preparation = root / cache / "preparation.json"
    stale = True
    if preparation.is_file():
        try:
            validate_prepared_geometry(plan, read(preparation))
            stale = False
        except ValueError:
            pass
    if args.rebuild:
        from terra_cantata.geography import globe, panorama, relief

        for stage in (panorama, globe, relief):
            print("PREPARING", stage.__name__, flush=True)
            stage.prepare(root)
    if args.rebuild or stale:
        from terra_cantata.geography import focus

        absent = missing_tiles(root, plan["focus_regions"])
        if absent and not args.download:
            p.error(f"{len(absent)} DEM tiles are missing for this itinerary; add --download")
        download_tiles(root, absent, log=lambda m: print(m, flush=True))
        legs = resolve_routes(root, plan["stops"], root / cache, fetch_roads=args.fetch_roads)
        print("ROUTES", json.dumps([leg["source"] for leg in legs]), flush=True)
        focus.prepare(root, plan, cache)
    prepared = read(preparation)
    validate_prepared_geometry(plan, prepared, manifest.get("prepared_geometry"))
    own_tiles = {
        tile_path(root, *t).relative_to(root).as_posix()
        for t in tiles_for_regions(plan["focus_regions"], parent_grid(root))
    }

    def belongs(relative):
        if relative.startswith("assets/itineraries/"):
            return relative.startswith(cache + "/")
        if relative.startswith(STORE + "/") and relative.endswith(".png"):
            return relative in own_tiles
        return True

    output = world_inputs_path(root, project)
    output.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "version": 1,
        "data_root": str(root),
        "project_sha256": digest(args.project),
        "preset_sha256": digest(args.preset),
        "manifest_sha256": digest(ROOT / "presets/world/assets.v1.json"),
        "acquired": len(records),
        "rebuilt": args.rebuild,
        "prepared_cache": cache,
        "scene_plan": plan,
        "prepared_geometry": geometry_input(plan),
        # Shared geography plus this itinerary's own cache and DEM tiles, never
        # another itinerary's, so preparing one trip never invalidates another.
        "files": {
            str(f.relative_to(root)): digest(f)
            for f in (root / "assets").rglob("*")
            if f.is_file() and belongs(f.relative_to(root).as_posix())
        },
    }
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                "inputs": str(output),
                "assets": len(result["files"]),
                "requires_legacy_checkout": False,
            }
        )
    )


if __name__ == "__main__":
    main()
