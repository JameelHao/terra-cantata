"""A content-addressed asset library that lives outside any checkout.

Every file is stored once under its SHA-256 digest and keeps its original file
name, so tools that read EXIF data or record file names behave exactly as they
do with the original file:

    <root>/objects/7e/7e2159…4b7d/como-winter.jpg
    <root>/catalog.json

The root defaults to ``~/.terra-cantata/library`` and can be moved with the
``TERRA_CANTATA_LIBRARY`` environment variable, for example to an external
drive or a synchronised folder. Objects are made read-only and are never
overwritten. Only the standard library is used, so Blender can import this.
"""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

ENVIRONMENT_VARIABLE = "TERRA_CANTATA_LIBRARY"
DEFAULT_ROOT = "~/.terra-cantata/library"
_SHA256 = re.compile(r"[0-9a-f]{64}")


def default_root():
    return Path(os.environ.get(ENVIRONMENT_VARIABLE) or DEFAULT_ROOT).expanduser()


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _checked(sha256):
    if not isinstance(sha256, str) or not _SHA256.fullmatch(sha256):
        raise ValueError(f"Not a lowercase SHA-256 digest: {sha256!r}")
    return sha256


def _safe_name(name):
    name = Path(name).name
    if name in ("", ".", "..") or name.startswith("."):
        raise ValueError(f"Unusable asset file name: {name!r}")
    return name


class AssetLibrary:
    def __init__(self, root=None):
        self.root = Path(root).expanduser() if root else default_root()
        self.objects = self.root / "objects"
        self.catalog_path = self.root / "catalog.json"

    # Lookup -----------------------------------------------------------------

    def _directory(self, sha256):
        sha256 = _checked(sha256)
        return self.objects / sha256[:2] / sha256

    def find(self, sha256):
        """Return the stored file for a digest, or None when it is absent."""
        directory = self._directory(sha256)
        if not directory.is_dir():
            return None
        # Hidden entries are interrupted copies (".name.partial") or Finder metadata.
        files = [e for e in directory.iterdir() if e.is_file() and not e.name.startswith(".")]
        if not files:
            return None
        if len(files) > 1:
            raise ValueError(f"Library object {sha256} must hold exactly one file")
        return files[0]

    def has(self, sha256):
        return self.find(sha256) is not None

    def path(self, sha256):
        found = self.find(sha256)
        if found is None:
            raise FileNotFoundError(f"Asset {sha256} is not in the library at {self.root}")
        return found

    # Catalog ----------------------------------------------------------------

    def catalog(self):
        if not self.catalog_path.is_file():
            return {"version": 1, "objects": {}}
        return json.loads(self.catalog_path.read_text())

    def _write_catalog(self, catalog):
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.catalog_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )
        temporary.replace(self.catalog_path)

    def _record(self, sha256, name, size, labels):
        catalog = self.catalog()
        entry = catalog["objects"].setdefault(sha256, {"bytes": size, "names": [], "labels": {}})
        if name not in entry["names"]:
            entry["names"].append(name)
        for key, value in labels.items():
            if value is not None:
                entry["labels"][key] = value
        self._write_catalog(catalog)

    # Changes ----------------------------------------------------------------

    def add(self, source, *, expected_sha256=None, name=None, **labels):
        """Store a verified copy of ``source`` and return its digest.

        Adding the same content again is a no-op apart from catalog labels.
        """
        source = Path(source)
        actual = digest(source)
        if expected_sha256 is not None and actual != _checked(expected_sha256):
            raise ValueError(f"{source} does not match its expected digest {expected_sha256}")
        name = _safe_name(name or source.name)
        if not self.has(actual):
            directory = self._directory(actual)
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / name
            temporary = directory / f".{name}.partial"
            try:
                shutil.copyfile(source, temporary)
                if digest(temporary) != actual:
                    raise ValueError(f"{source} changed while it was being copied")
                temporary.chmod(0o444)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        self._record(actual, name, source.stat().st_size, labels)
        return actual

    def materialize(self, sha256, destination):
        """Place an object at ``destination`` by hard link, or by copy across devices.

        An existing destination is accepted only if it already holds the same bytes.
        Returns "present", "linked" or "copied".
        """
        destination = Path(destination)
        if destination.exists():
            if digest(destination) != sha256:
                raise ValueError(f"Refusing to replace a different file: {destination}")
            return "present"
        source = self.path(sha256)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source, destination)
            return "linked"
        except OSError:
            temporary = destination.with_name(destination.name + ".partial")
            try:
                shutil.copyfile(source, temporary)
                if digest(temporary) != sha256:
                    raise ValueError(f"Copy of {sha256} is corrupt")
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
            return "copied"

    def verify(self):
        """Re-hash every object and return the digests whose bytes no longer match."""
        damaged = []
        if not self.objects.is_dir():
            return damaged
        for directory in sorted(self.objects.glob("*/*")):
            if not directory.is_dir() or not _SHA256.fullmatch(directory.name):
                continue
            found = self.find(directory.name)
            if found is None or digest(found) != directory.name:
                damaged.append(directory.name)
        return damaged
