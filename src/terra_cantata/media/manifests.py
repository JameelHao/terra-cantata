"""Read the repository's existing digest manifests as one kind of entry.

Three formats already pin assets by SHA-256:

* world geography (``presets/world/assets.v1.json``): ``files[].path``
* font sources (``design/*/font-sources.json``): ``files[].file_name``
* projects (``examples/*/project.json``): ``assets[].id`` and ``logical_name``

Each entry's ``path`` is relative to the directory the files belong in.
"""

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Entry:
    path: str
    sha256: str
    bytes: int | None = None
    id: str | None = None


def _relative(value):
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError(f"Manifest path must stay inside its directory: {value!r}")
    return str(path)


def entries(manifest):
    """Return the pinned entries of a parsed manifest, whichever format it uses."""
    if "assets" in manifest and "sequence" in manifest:
        return [
            Entry(_relative(a["logical_name"]), a["sha256"], None, a["id"])
            for a in manifest["assets"]
        ]
    files = manifest.get("files")
    if isinstance(files, list) and files and "path" in files[0]:
        return [Entry(_relative(f["path"]), f["sha256"], f.get("bytes")) for f in files]
    if isinstance(files, list) and files and "file_name" in files[0]:
        return [Entry(_relative(f["file_name"]), f["sha256"], None, f.get("role")) for f in files]
    raise ValueError("Unrecognised manifest: expected world files, font sources or a project")


def load(path):
    return entries(json.loads(Path(path).read_text()))
