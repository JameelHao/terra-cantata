"""Acquire public inputs, then build geography without a historical checkout."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.geography.assets import acquire, digest
from terra_cantata.geography.cache import (
    geometry_input,
    validate_prepared_geometry,
    validate_route_sources,
)
from terra_cantata.media.library import AssetLibrary
from terra_cantata.scene.plan import compile_scene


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
    p.add_argument("--download", action="store_true")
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
    plan = compile_scene(read(args.project), read(args.preset))
    validate_route_sources(plan, read(root / "assets/production-v11/route-sources.json")["sources"])
    if args.rebuild:
        from terra_cantata.geography import focus, globe, panorama, relief

        for stage in (panorama, globe, relief):
            print("PREPARING", stage.__name__, flush=True)
            stage.prepare(root)
        (root / "assets/production-v11").mkdir(parents=True, exist_ok=True)
        focus.prepare(root, plan)
    prepared = read(root / "assets/production-v11/preparation.json")
    validate_prepared_geometry(plan, prepared, manifest.get("prepared_geometry"))
    output = root / "world-inputs.json"
    result = {
        "version": 1,
        "data_root": str(root),
        "project_sha256": digest(args.project),
        "preset_sha256": digest(args.preset),
        "manifest_sha256": digest(ROOT / "presets/world/assets.v1.json"),
        "acquired": len(records),
        "rebuilt": args.rebuild,
        "scene_plan": plan,
        "prepared_geometry": geometry_input(plan),
        "files": {
            str(f.relative_to(root)): digest(f) for f in (root / "assets").rglob("*") if f.is_file()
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
