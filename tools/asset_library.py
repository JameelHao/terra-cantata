"""Manage the content-addressed asset library shared by checkouts and projects.

  python tools/asset_library.py status --project examples/alps-six-stops/project.json
  python tools/asset_library.py add-project --project … --bindings .local/asset-bindings.json
  python tools/asset_library.py add-manifest --manifest presets/world/assets.v1.json --from .local/world
  python tools/asset_library.py materialize --manifest design/date-design-v3/font-sources.json \
      --to .local/date-design/fonts
  python tools/asset_library.py verify

The library root is ~/.terra-cantata/library unless --library or
TERRA_CANTATA_LIBRARY says otherwise.
"""

import argparse
import json
import sys
from pathlib import Path

from terra_cantata.media import manifests
from terra_cantata.media.library import AssetLibrary
from terra_cantata.media.resolve import load_bindings

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text())


def report(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def status(library, args):
    result = {"library": str(library.root), "objects": len(library.catalog()["objects"])}
    targets = [("project", p) for p in args.project] + [("manifest", m) for m in args.manifest]
    for kind, path in targets:
        listed = manifests.load(path)
        missing = [e.id or e.path for e in listed if not library.has(e.sha256)]
        result[str(path)] = {
            "kind": kind,
            "entries": len(listed),
            "present": len(listed) - len(missing),
            "missing": missing[:20] + (["…"] if len(missing) > 20 else []),
        }
    report(result)
    return 0


def add_project(library, args):
    project = read(args.project)
    bindings = load_bindings(args.bindings)["assets"]
    added, missing = [], []
    for asset in project["assets"]:
        source = bindings.get(asset["id"])
        if not source or not Path(source).is_file():
            if not library.has(asset["sha256"]):
                missing.append(asset["id"])
            continue
        library.add(
            source,
            expected_sha256=asset["sha256"],
            kind=asset.get("kind"),
            asset_id=asset["id"],
            rights=args.rights,
        )
        added.append(asset["id"])
    report({"library": str(library.root), "added_or_present": added, "missing": missing})
    return 1 if missing else 0


def add_manifest(library, args):
    added = present = 0
    missing = []
    for entry in manifests.load(args.manifest):
        if library.has(entry.sha256):
            present += 1
            continue
        source = Path(args.source) / entry.path
        if not source.is_file():
            missing.append(entry.path)
            continue
        library.add(
            source,
            expected_sha256=entry.sha256,
            manifest=Path(args.manifest).name,
            rights=args.rights,
        )
        added += 1
    report(
        {
            "library": str(library.root),
            "added": added,
            "already_present": present,
            "missing": missing[:20] + (["…"] if len(missing) > 20 else []),
            "missing_count": len(missing),
        }
    )
    return 1 if missing else 0


def materialize(library, args):
    counts = {"linked": 0, "copied": 0, "present": 0}
    destination = Path(args.to)
    for entry in manifests.load(args.manifest):
        counts[library.materialize(entry.sha256, destination / entry.path)] += 1
    report({"library": str(library.root), "destination": str(destination.resolve()), **counts})
    return 0


def verify(library, args):
    damaged = library.verify()
    report({"library": str(library.root), "damaged": damaged})
    return 1 if damaged else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", type=Path, help="Library root (default: see module docs)")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("status", help="Show which pinned assets the library holds")
    p.add_argument("--project", type=Path, action="append", default=[])
    p.add_argument("--manifest", type=Path, action="append", default=[])
    p.set_defaults(run=status)

    p = commands.add_parser("add-project", help="Add a project's bound assets, verified by digest")
    p.add_argument("--project", type=Path, default=ROOT / "examples/alps-six-stops/project.json")
    p.add_argument("--bindings", type=Path, default=ROOT / ".local/asset-bindings.json")
    p.add_argument("--rights", default="private", help="Label recorded in the catalog")
    p.set_defaults(run=add_project)

    p = commands.add_parser("add-manifest", help="Add every file of a digest manifest")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--from", dest="source", type=Path, required=True)
    p.add_argument("--rights", help="Label recorded in the catalog, e.g. public or OFL-1.1")
    p.set_defaults(run=add_manifest)

    p = commands.add_parser("materialize", help="Recreate a manifest's directory from the library")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--to", type=Path, required=True)
    p.set_defaults(run=materialize)

    p = commands.add_parser("verify", help="Re-hash every object in the library")
    p.set_defaults(run=verify)

    args = parser.parse_args(argv)
    return args.run(AssetLibrary(args.library), args)


if __name__ == "__main__":
    sys.exit(main())
