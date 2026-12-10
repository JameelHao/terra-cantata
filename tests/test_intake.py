import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from terra_cantata.intake import recognition
from terra_cantata.intake.direct import make_project, profile_for, season_of
from terra_cantata.intake.gazetteer import load
from terra_cantata.intake.photos import read_photo, sha256
from terra_cantata.intake.report import build
from terra_cantata.scene.plan import compile_scene
from terra_cantata.standards import check_intake, validate_shape

PRESET = json.loads((ROOT / "presets/world/alps-world.v1.json").read_text())


def dms(value):
    value = abs(value)
    d = int(value)
    m = int((value - d) * 60)
    s = round(((value - d) * 60 - m) * 60, 2)
    return (d, m, s)


def photo(path, when, offset="+01:00", gps=None, size=(2400, 1600), colour=(90, 120, 160)):
    image = Image.new("RGB", size, colour)
    exif = Image.Exif()
    exif[271], exif[272] = "TestCam", "T1"
    detail = exif.get_ifd(0x8769)
    detail[36867] = when
    if offset:
        detail[36881] = offset
    if gps:
        lon, lat = gps
        g = exif.get_ifd(0x8825)
        g.update({1: "N", 2: dms(lat), 3: "E", 4: dms(lon)})
    image.save(path, "JPEG", exif=exif)
    return path


OPTIONS = {"recognizer": "agent", "recognizer_consent": True}


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.base = Path(self.folder.name)
        self.photos = self.base / "photos"
        self.photos.mkdir()
        self.workspace = self.base / "workspace"

    def tearDown(self):
        self.folder.cleanup()

    def files(self):
        return sorted(self.photos.iterdir())

    def answer(self, answers, model="test-agent"):
        path = recognition.paths(self.workspace)["answers"]
        path.write_text(
            json.dumps(
                {"model": model, "prompt_version": recognition.PROMPT_VERSION, "answers": answers}
            )
        )

    def test_exif_facts_are_read(self):
        path = photo(self.photos / "a.jpg", "2026:01:24 12:30:00", gps=(13.0473, 47.7981))
        facts = read_photo(path)
        self.assertEqual(facts["id"], "photo-" + sha256(path)[:12])
        self.assertEqual(facts["orientation"], "landscape")
        self.assertAlmostEqual(facts["gps"]["latitude"], 47.7981, places=3)
        self.assertEqual(facts["exif_time"]["offset_time_original"], "+01:00")

    def test_agent_recognition_requires_consent(self):
        photo(self.photos / "a.jpg", "2026:01:24 12:30:00")
        with self.assertRaisesRegex(ValueError, "consent"):
            build(self.files(), self.workspace, {"recognizer": "agent"})

    def test_gps_places_then_sky_from_the_agent_then_a_buildable_project(self):
        photo(self.photos / "salzburg-1.jpg", "2026:01:24 12:30:00", gps=(13.0473, 47.7981))
        photo(self.photos / "salzburg-2.jpg", "2026:01:24 13:10:00", gps=(13.0442, 47.7995))
        photo(
            self.photos / "hallstatt.jpg",
            "2026:01:25 11:00:00",
            gps=(13.6493, 47.5622),
            colour=(30, 60, 90),
        )
        report, requests, skipped, paths = build(self.files(), self.workspace, OPTIONS)
        self.assertEqual(skipped, [])
        self.assertEqual([p["id"] for p in report["places"]], ["hallstatt", "salzburg"])
        self.assertEqual(
            [s["place_basis"] for s in report["segments"]], ["gps_cluster", "gps_cluster"]
        )
        # Places are known from GPS; the agent is asked only for each visit's sky.
        self.assertEqual(len(requests), 2)
        self.assertTrue(all(r["tasks"] == ["sky"] for r in requests))
        self.assertTrue(all(Path(r["preview"]).is_file() for r in requests))
        recognition.write_requests(self.workspace, requests)
        self.answer(
            [
                {
                    "photo_id": requests[0]["photo_id"],
                    "candidates": [],
                    "sky": {"condition": "overcast", "confidence": 0.9, "evidence": "Grey sky."},
                },
                {
                    "photo_id": requests[1]["photo_id"],
                    "candidates": [],
                    "sky": {"condition": "snow", "confidence": 0.85, "evidence": "Snowfall."},
                },
            ]
        )
        by_id = {p["id"]: p for p in report["photos"]}
        self.assertEqual(recognition.absorb_answers(self.workspace, by_id), 2)
        report, requests, _, paths = build(self.files(), self.workspace, OPTIONS)
        self.assertEqual(requests, [])
        check_intake(report)
        renders = {}
        for visit in report["visits"]:
            pid = visit["representative_photo_id"]
            renders[pid] = (paths[pid], sha256(paths[pid]), 2400, 1600)
        project, applied = make_project(
            report, recognition.load_cache(self.workspace), renders, project_id="t", title="T"
        )
        validate_shape(project, "project")
        clips = project["sequence"]["clips"]
        self.assertEqual(
            [c["weather"]["profile_id"] for c in clips], ["winter-overcast", "winter-snowfall"]
        )
        self.assertEqual(clips[1]["weather"]["basis"], "photo_model_inference")
        plan = compile_scene(project, PRESET)
        self.assertEqual([s["id"] for s in plan["stops"]], ["salzburg", "hallstatt"])
        self.assertEqual(len(plan["focus_regions"]), 1)

    def test_photos_without_gps_are_placed_by_the_agents_landmark(self):
        for k in range(4):
            photo(
                self.photos / f"castle-{k}.jpg",
                f"2026:02:01 1{k}:00:00",
                colour=(40 * k, 80, 120),
                size=(2400, 1600) if k else (1000, 1500),
            )
        report, requests, _, _ = build(self.files(), self.workspace, OPTIONS)
        self.assertEqual(len(requests), 3)  # at most three per segment
        self.assertTrue(all(r["tasks"] == ["place", "sky"] for r in requests))
        self.assertIsNone(report["segments"][0]["place_id"])
        castle = {
            "name": "Neuschwanstein",
            "locality": "Schwangau",
            "country": "DE",
            "longitude": 10.7498,
            "latitude": 47.5576,
            "confidence": 0.95,
            "kind": "landmark",
            "evidence": "White castle with slender towers above a forested gorge.",
        }
        self.answer(
            [
                {
                    "photo_id": r["photo_id"],
                    "candidates": [castle],
                    "sky": {"condition": "snow", "confidence": 0.9, "evidence": "Falling snow."},
                }
                for r in requests
            ]
        )
        by_id = {p["id"]: p for p in report["photos"]}
        recognition.absorb_answers(self.workspace, by_id)
        report, requests, _, paths = build(self.files(), self.workspace, OPTIONS)
        self.assertEqual(requests, [])
        check_intake(report)
        (segment,) = report["segments"]
        self.assertEqual(
            (segment["place_id"], segment["place_basis"]), ("schwangau", "visual_landmark")
        )
        (visit,) = report["visits"]
        renders = {
            visit["representative_photo_id"]: (
                paths[visit["representative_photo_id"]],
                "0" * 64,
                2400,
                1600,
            )
        }
        project, _ = make_project(
            report, recognition.load_cache(self.workspace), renders, project_id="c", title="C"
        )
        self.assertEqual(project["places"][0]["name"], "Neuschwanstein")
        self.assertEqual(project["sequence"]["season_track"]["initial"], "winter")

    def test_visit_date_is_local_to_the_recognized_place(self):
        # Camera on Shanghai time, no GPS: 01:46 on the 14th is the evening of the 13th in Zermatt.
        photo(self.photos / "peak.jpg", "2026:06:14 01:46:45", offset=None)
        options = {**OPTIONS, "camera_timezone": "Asia/Shanghai"}
        _, requests, _, _ = build(self.files(), self.workspace, options)
        peak = {
            "name": "Matterhorn",
            "locality": "Zermatt",
            "country": "CH",
            "longitude": 7.6586,
            "latitude": 45.9763,
            "confidence": 0.95,
            "kind": "landmark",
            "evidence": "Pyramidal peak.",
        }
        self.answer(
            [{"photo_id": r["photo_id"], "candidates": [peak], "sky": None} for r in requests]
        )
        report, _, _, _ = build(self.files(), self.workspace, options)
        recognition.absorb_answers(self.workspace, {p["id"]: p for p in report["photos"]})
        report, _, _, _ = build(self.files(), self.workspace, options)
        (visit,) = report["visits"]
        self.assertEqual(visit["date"], "2026-06-13")

    def test_inconsistent_or_malformed_answers(self):
        photo(self.photos / "a.jpg", "2026:05:16 12:00:00")
        report, requests, _, _ = build(self.files(), self.workspace, OPTIONS)
        by_id = {p["id"]: p for p in report["photos"]}
        far = {
            "name": "Turin",
            "locality": "Turin",
            "country": "IT",
            "longitude": 13.0,  # Turin's name, Salzburg's coordinates: discarded
            "latitude": 47.8,
            "confidence": 0.9,
            "kind": "townscape",
            "evidence": "Arcades.",
        }
        self.answer([{"photo_id": requests[0]["photo_id"], "candidates": [far], "sky": None}])
        recognition.absorb_answers(self.workspace, by_id)
        report, requests, _, _ = build(self.files(), self.workspace, OPTIONS)
        self.assertIsNone(report["segments"][0]["place_id"])
        self.assertIn("place_unresolved", {i["code"] for i in report["issues"]})
        self.answer([{"photo_id": "photo-000000000000", "candidates": []}])
        with self.assertRaisesRegex(recognition.AnswerError, "unknown photo"):
            recognition.absorb_answers(self.workspace, by_id)
        self.answer([{"photo_id": next(iter(by_id)), "candidates": [{**far, "kind": "castle"}]}])
        with self.assertRaisesRegex(recognition.AnswerError, "kind"):
            recognition.absorb_answers(self.workspace, by_id)

    def test_gazetteer_and_defaults(self):
        g = load()
        self.assertEqual(g.match("Torino", 7.68, 45.07).name, "Turin")
        self.assertEqual(g.nearest(13.6493, 47.5622, 20).name, "Hallstatt")
        self.assertEqual(season_of("2026-05-16"), "spring")
        self.assertEqual(season_of("2025-12-07"), "winter")
        self.assertEqual(profile_for("sunny", "summer")[0], "spring-clear-lake")
        self.assertIsNotNone(profile_for("rain", "spring")[1])


if __name__ == "__main__":
    unittest.main()
