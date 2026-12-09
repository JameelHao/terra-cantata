"""Content-addressed asset library, manifest reading and asset resolution."""

import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import asset_library

from terra_cantata.geography.assets import acquire
from terra_cantata.media import manifests
from terra_cantata.media.library import AssetLibrary
from terra_cantata.media.resolve import asset_path, load_bindings


def sha(data):
    return hashlib.sha256(data).hexdigest()


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.library = AssetLibrary(self.dir / "library")
        self.photo = self.dir / "como-winter.jpg"
        self.photo.write_bytes(b"photo bytes")

    def tearDown(self):
        self.temp.cleanup()

    def test_add_keeps_name_is_read_only_and_idempotent(self):
        digest = self.library.add(self.photo, kind="image")
        stored = self.library.path(digest)
        self.assertEqual(digest, sha(b"photo bytes"))
        self.assertEqual(stored.name, "como-winter.jpg")
        self.assertEqual(stored.read_bytes(), b"photo bytes")
        self.assertFalse(os.access(stored, os.W_OK))
        self.assertEqual(self.library.add(self.photo), digest)
        entry = self.library.catalog()["objects"][digest]
        self.assertEqual(entry["names"], ["como-winter.jpg"])
        self.assertEqual(entry["labels"], {"kind": "image"})

    def test_wrong_expected_digest_stores_nothing(self):
        with self.assertRaises(ValueError):
            self.library.add(self.photo, expected_sha256="0" * 64)
        self.assertFalse(self.library.has(sha(b"photo bytes")))

    def test_interrupted_copy_and_finder_metadata_are_not_objects(self):
        digest = sha(b"photo bytes")
        directory = self.library.objects / digest[:2] / digest
        directory.mkdir(parents=True)
        (directory / ".como-winter.jpg.partial").write_bytes(b"photo")
        (directory / ".DS_Store").write_bytes(b"x")
        (self.library.objects / ".DS_Store").write_bytes(b"x")
        self.assertIsNone(self.library.find(digest))
        self.assertEqual(self.library.add(self.photo), digest)
        self.assertEqual(self.library.path(digest).read_bytes(), b"photo bytes")
        self.assertEqual(self.library.verify(), [])

    def test_rejects_malformed_digests(self):
        for bad in ("abc", "../" + "0" * 61, "A" * 64):
            with self.assertRaises(ValueError):
                self.library.find(bad)

    def test_materialize_links_accepts_same_bytes_refuses_different(self):
        digest = self.library.add(self.photo)
        target = self.dir / "out" / "nested" / "photo.jpg"
        self.assertIn(self.library.materialize(digest, target), ("linked", "copied"))
        self.assertEqual(target.read_bytes(), b"photo bytes")
        self.assertEqual(self.library.materialize(digest, target), "present")
        other = self.dir / "other.jpg"
        other.write_bytes(b"different")
        with self.assertRaises(ValueError):
            self.library.materialize(digest, other)
        self.assertEqual(other.read_bytes(), b"different")

    def test_verify_reports_damaged_objects(self):
        digest = self.library.add(self.photo)
        stored = self.library.path(digest)
        stored.chmod(0o644)
        stored.write_bytes(b"tampered")
        self.assertEqual(self.library.verify(), [digest])

    def test_root_follows_environment(self):
        previous = os.environ.get("TERRA_CANTATA_LIBRARY")
        os.environ["TERRA_CANTATA_LIBRARY"] = str(self.dir / "elsewhere")
        try:
            self.assertEqual(AssetLibrary().root, self.dir / "elsewhere")
        finally:
            if previous is None:
                del os.environ["TERRA_CANTATA_LIBRARY"]
            else:
                os.environ["TERRA_CANTATA_LIBRARY"] = previous


class ManifestTests(unittest.TestCase):
    def test_reads_the_three_repository_formats(self):
        world = manifests.load(ROOT / "presets/world/assets.v1.json")
        fonts = manifests.load(ROOT / "design/date-design-v3/font-sources.json")
        project = manifests.load(ROOT / "examples/alps-six-stops/project.json")
        self.assertEqual(len(world), 807)
        self.assertTrue(all(e.bytes for e in world))
        self.assertTrue(fonts and all(e.path.endswith((".ttf", ".txt", ".otf")) for e in fonts))
        self.assertEqual([e.id for e in project][0], "photo-como")
        self.assertEqual(len(project), 6)

    def test_rejects_paths_outside_the_directory(self):
        for bad in ("../x", "/etc/passwd", "a/../../x"):
            with self.assertRaises(ValueError):
                manifests.entries({"files": [{"path": bad, "sha256": "0" * 64}]})

    def test_rejects_unknown_formats(self):
        with self.assertRaises(ValueError):
            manifests.entries({"something": []})


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.library = AssetLibrary(self.dir / "library")
        self.bound = self.dir / "bound.jpg"
        self.bound.write_bytes(b"bound")
        self.project = {"assets": [{"id": "photo-a", "sha256": sha(b"bound")}]}

    def tearDown(self):
        self.temp.cleanup()

    def test_binding_wins_so_existing_setups_are_unchanged(self):
        self.library.add(self.bound)
        bindings = {"assets": {"photo-a": str(self.bound)}}
        self.assertEqual(asset_path("photo-a", self.project, bindings, self.library), self.bound)

    def test_library_supplies_unbound_or_missing_files(self):
        stored = self.library.path(self.library.add(self.bound))
        for bindings in ({"assets": {}}, {"assets": {"photo-a": str(self.dir / "gone.jpg")}}):
            self.assertEqual(asset_path("photo-a", self.project, bindings, self.library), stored)

    def test_missing_everywhere_explains_what_to_do(self):
        with self.assertRaisesRegex(FileNotFoundError, "asset_library.py"):
            asset_path("photo-a", self.project, {"assets": {}}, self.library)
        with self.assertRaises(KeyError):
            asset_path("photo-unknown", self.project, {"assets": {}}, self.library)

    def test_missing_bindings_file_is_empty(self):
        self.assertEqual(load_bindings(self.dir / "absent.json"), {"assets": {}})


class AcquireFromLibraryTests(unittest.TestCase):
    def test_library_is_used_only_when_given(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            source = temp / "tile.png"
            source.write_bytes(b"tile")
            library = AssetLibrary(temp / "library")
            library.add(source)
            manifest = {
                "files": [
                    {
                        "path": "assets/tile.png",
                        "kind": "source",
                        "sha256": sha(b"tile"),
                        "bytes": 4,
                    }
                ]
            }
            with self.assertRaises(FileNotFoundError):
                acquire(manifest, temp / "without", temp)
            records = acquire(manifest, temp / "with", temp, library=library)
            self.assertEqual(records, [{"path": "assets/tile.png", "status": "imported"}])
            self.assertEqual((temp / "with/assets/tile.png").read_bytes(), b"tile")


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *argv):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = asset_library.main(list(argv))
        return code, json.loads(output.getvalue())

    def test_add_materialize_status_and_verify_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / "src/sub").mkdir(parents=True)
            (temp / "src/sub/a.bin").write_bytes(b"a")
            manifest = temp / "manifest.json"
            manifest.write_text(
                json.dumps({"files": [{"path": "sub/a.bin", "sha256": sha(b"a"), "bytes": 1}]})
            )
            library = str(temp / "library")
            code, result = self.run_cli(
                "--library",
                library,
                "add-manifest",
                "--manifest",
                str(manifest),
                "--from",
                str(temp / "src"),
            )
            self.assertEqual((code, result["added"]), (0, 1))
            code, result = self.run_cli(
                "--library",
                library,
                "materialize",
                "--manifest",
                str(manifest),
                "--to",
                str(temp / "out"),
            )
            self.assertEqual(code, 0)
            self.assertEqual((temp / "out/sub/a.bin").read_bytes(), b"a")
            code, result = self.run_cli("--library", library, "status", "--manifest", str(manifest))
            self.assertEqual(result[str(manifest)]["present"], 1)
            self.assertEqual(self.run_cli("--library", library, "verify")[0], 0)

    def test_add_manifest_reports_missing_files_with_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            manifest = temp / "manifest.json"
            manifest.write_text(json.dumps({"files": [{"path": "a.bin", "sha256": sha(b"a")}]}))
            code, result = self.run_cli(
                "--library",
                str(temp / "library"),
                "add-manifest",
                "--manifest",
                str(manifest),
                "--from",
                str(temp),
            )
            self.assertEqual((code, result["missing_count"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
