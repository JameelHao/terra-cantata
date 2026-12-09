"""Committed public assets: geography sources, historical weather and cloud sprites.

PNG and JPG files are stored with Git LFS. A checkout without `git lfs pull`
holds small pointer files, so digest checks on them are skipped there.
"""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_weather_film import BUNDLED_SPRITES, cloud_assets_ready, install_bundled_sprites

from terra_cantata.geography.assets import acquire
from terra_cantata.media.library import AssetLibrary

WORLD = ROOT / "data/alps/world"
WEATHER = ROOT / "data/alps/weather"
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def is_pointer(path):
    with path.open("rb") as stream:
        return stream.read(len(LFS_POINTER)) == LFS_POINTER


class GeographySourceTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "presets/world/assets.v1.json").read_text())

    def test_every_public_source_is_committed_and_nothing_derived(self):
        sources = [f for f in self.manifest["files"] if f["kind"] == "source"]
        self.assertEqual(len(sources), 779)
        checked = 0
        for item in sources:
            path = ROOT / item["bundled"] if item.get("bundled") else WORLD / item["path"]
            self.assertTrue(path.is_file(), item["path"])
            if not is_pointer(path):
                self.assertEqual(sha(path.read_bytes()), item["sha256"], item["path"])
                checked += 1
        committed = {str(p.relative_to(WORLD)) for p in WORLD.rglob("*") if p.is_file()}
        prepared = {f["path"] for f in self.manifest["files"] if f["kind"] == "prepared"}
        self.assertFalse(committed & prepared, "Derived geography is rebuilt, never committed")
        self.assertEqual(committed, {f["path"] for f in sources if not f.get("bundled")})
        if checked < len(sources):
            print(
                f"\n  {len(sources) - checked} geography sources are LFS pointers; digests skipped"
            )


class AcquireBundledRootTests(unittest.TestCase):
    def manifest(self, data):
        return {
            "files": [
                {"path": "assets/t.png", "kind": "source", "sha256": sha(data), "bytes": len(data)}
            ]
        }

    def test_bundled_root_supplies_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / "bundle/assets").mkdir(parents=True)
            (temp / "bundle/assets/t.png").write_bytes(b"tile")
            records = acquire(
                self.manifest(b"tile"), temp / "root", temp, bundled_root=temp / "bundle"
            )
            self.assertEqual(records[0]["status"], "imported")
            self.assertEqual((temp / "root/assets/t.png").read_bytes(), b"tile")

    def test_lfs_pointer_is_skipped_for_the_next_source(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / "bundle/assets").mkdir(parents=True)
            (temp / "bundle/assets/t.png").write_bytes(LFS_POINTER + b"\noid sha256:abc\nsize 4\n")
            with self.assertRaisesRegex(FileNotFoundError, "git lfs pull"):
                acquire(self.manifest(b"tile"), temp / "a", temp, bundled_root=temp / "bundle")
            source = temp / "real.png"
            source.write_bytes(b"tile")
            library = AssetLibrary(temp / "library")
            library.add(source)
            acquire(
                self.manifest(b"tile"),
                temp / "b",
                temp,
                bundled_root=temp / "bundle",
                library=library,
            )
            self.assertEqual((temp / "b/assets/t.png").read_bytes(), b"tile")


class WeatherTests(unittest.TestCase):
    def test_cached_responses_are_public_relative_and_verified(self):
        manifest = json.loads((WEATHER / "requests.json").read_text())
        self.assertEqual(len(manifest["requests"]), 6)
        for request in manifest["requests"]:
            path = ROOT / request["output"]
            self.assertFalse(Path(request["output"]).is_absolute())
            self.assertEqual(path.parent, WEATHER)
            self.assertEqual(sha(path.read_bytes()), request["sha256"], request["id"])
            self.assertIn(request["provider"], ("open-meteo", "geosphere-austria"))
        text = "".join(p.read_text() for p in WEATHER.glob("*.json")).lower()
        for private in ("/users/", "exif", "photo_sha256", "camera_timezone"):
            self.assertNotIn(private, text)


class CloudSpriteTests(unittest.TestCase):
    def setUp(self):
        self.bundle = json.loads(BUNDLED_SPRITES.read_text())
        self.lfs = any(
            is_pointer(BUNDLED_SPRITES.parent / s["file"]) for s in self.bundle["sprites"]
        )

    def test_install_writes_the_renderer_manifest_format(self):
        if self.lfs:
            self.skipTest("Cloud sprites are LFS pointers; run git lfs pull")
        with tempfile.TemporaryDirectory() as temp:
            manifest = Path(temp) / "sprites/manifest.json"
            self.assertTrue(install_bundled_sprites(manifest))
            written = json.loads(manifest.read_text())
            self.assertEqual(list(written), ["engine", "purpose", "sprites"])
            self.assertEqual(
                [s["path"] for s in written["sprites"]],
                [str(manifest.resolve().parent / f"cloud-bank-{i}.png") for i in range(4)],
            )
            self.assertTrue(cloud_assets_ready(manifest))
            self.assertFalse(install_bundled_sprites(manifest), "never replaces existing files")

    def test_install_refuses_to_touch_existing_or_unverified_files(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            manifest = temp / "partial/manifest.json"
            manifest.parent.mkdir()
            (manifest.parent / "cloud-bank-2.png").write_bytes(b"half-rendered")
            self.assertFalse(install_bundled_sprites(manifest))
            self.assertEqual((manifest.parent / "cloud-bank-2.png").read_bytes(), b"half-rendered")
            self.assertFalse(manifest.exists())
            bundle = temp / "bundle/bundle.json"
            bundle.parent.mkdir()
            (bundle.parent / "cloud-bank-0.png").write_bytes(LFS_POINTER)
            bundle.write_text(
                json.dumps(
                    {
                        "engine": "CYCLES",
                        "purpose": "x",
                        "sprites": [{"file": "cloud-bank-0.png", "sha256": "0" * 64}],
                    }
                )
            )
            self.assertFalse(install_bundled_sprites(temp / "fresh/manifest.json", bundle))
            self.assertFalse((temp / "fresh").exists())


if __name__ == "__main__":
    unittest.main()
