"""Find a project's registered asset on this machine.

Local bindings (``.local/asset-bindings.json``) are consulted first, so an
existing setup behaves exactly as before. When an asset has no binding, or its
bound file is missing, the content-addressed library supplies it by digest.
Callers still verify the digest of whatever path is returned.
"""

import json
from pathlib import Path

from .library import AssetLibrary


def load_bindings(path):
    """Read local bindings, or an empty set when the file does not exist."""
    path = Path(path)
    if not path.is_file():
        return {"assets": {}}
    return json.loads(path.read_text())


def registered_sha256(project, asset_id):
    for asset in project["assets"]:
        if asset["id"] == asset_id:
            return asset["sha256"]
    raise KeyError(f"Asset is not registered in the project: {asset_id}")


def asset_path(asset_id, project, bindings, library=None):
    bound = bindings.get("assets", {}).get(asset_id)
    if bound and Path(bound).is_file():
        return Path(bound)
    library = library or AssetLibrary()
    found = library.find(registered_sha256(project, asset_id))
    if found is not None:
        return found
    raise FileNotFoundError(
        f"No local file for asset {asset_id!r}: bind it in .local/asset-bindings.json "
        f"or add it to the library at {library.root} "
        "(python tools/asset_library.py add-project --help)"
    )
