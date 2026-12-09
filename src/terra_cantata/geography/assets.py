"""Verified, sequential source acquisition and optional local cache import."""

import hashlib
import shutil
from pathlib import Path
from urllib.request import Request, urlopen


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def contained(root, relative):
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Asset path escapes data root")
    return path


def acquire(
    manifest,
    root,
    repository,
    *,
    import_from=None,
    download=False,
    sources_only=False,
    library=None,
    bundled_root=None,
):
    """Never execute data or overwrite a changed file; publish only verified bytes.

    Sources are tried in order: bundled repository file, ``import_from`` cache,
    ``bundled_root`` (the repository's copy of public sources, laid out like the
    data root), content-addressed ``library`` (a
    terra_cantata.media.library.AssetLibrary), then download.
    """
    records = []
    for item in manifest["files"]:
        if sources_only and item["kind"] != "source":
            continue
        destination = contained(root, item["path"])
        if destination.exists():
            if digest(destination) != item["sha256"]:
                raise ValueError("Existing asset differs from pinned manifest: " + str(destination))
            records.append({"path": item["path"], "status": "reused"})
            continue
        source = (
            contained(repository, item["bundled"])
            if item.get("bundled")
            else (contained(import_from, item["path"]) if import_from else None)
        )
        if (source is None or not source.is_file()) and bundled_root is not None:
            candidate = contained(bundled_root, item["path"])
            # Without `git lfs pull` the checkout holds small pointer files instead.
            if candidate.is_file() and candidate.stat().st_size == item["bytes"]:
                source = candidate
        if (source is None or not source.is_file()) and library is not None:
            source = library.find(item["sha256"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".partial")
        try:
            if source is not None and source.is_file():
                shutil.copyfile(source, temporary)
            elif download and item.get("url"):
                request = Request(item["url"], headers={"User-Agent": "TerraCantata/0.1"})
                with urlopen(request, timeout=90) as response, temporary.open("wb") as stream:
                    shutil.copyfileobj(response, stream)
            else:
                raise FileNotFoundError(
                    "Missing asset: "
                    + item["path"]
                    + "; run `git lfs pull`, import a verified cache or download source inputs"
                    + " and prepare geography"
                )
            if temporary.stat().st_size != item["bytes"] or digest(temporary) != item["sha256"]:
                raise ValueError("Asset checksum mismatch: " + item["path"])
            temporary.replace(destination)
            records.append({"path": item["path"], "status": "imported" if source else "downloaded"})
        finally:
            temporary.unlink(missing_ok=True)
    return records
