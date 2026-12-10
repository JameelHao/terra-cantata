"""Regression checks for integrating cloud motion without losing the route."""

import copy
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_weather_film import render_commands
from render_weather_world import requests
from review_weather_complete import check_route_frames

from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey


class FullCloudIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads(
            (ROOT / "examples/alps-six-stops/expected-cues.json").read_text()
        )
        self.library = WeatherLibrary(
            json.loads((ROOT / "presets/weather-library.v1.json").read_text())
        )
        places = ["Como", "Salzburg", "Hallstatt", "Neuschwanstein", "Turin", "Lake Maggiore"]
        states = ["overcast", "overcast", "overcast", "snow", "partly_cloudy", "sunny"]
        motions = ["gather", "part", "gather", "gather", "part", "part"]
        self.stops = [
            dict(clip_id=key, place=name, weather=weather, cloud_motion=motion)
            for key, name, weather, motion in zip(self.baseline["clips"], places, states, motions)
        ]
        self.journey = compile_journey(
            self.baseline, self.stops, self.library, cloud_choreography=True
        )
        self.spec = {
            "baseline": str(ROOT / "examples/alps-six-stops/expected-cues.json"),
            "library": str(ROOT / "presets/weather-library.v1.json"),
            "stops": self.stops,
            "fps": 24,
            "frame_count": 1462,
            "cloud_choreography": True,
            "gallery": {
                "segment_seconds": 5.5,
                "native_fps": 12,
                "trigger_seconds": 0.75,
                "pairs": [],
            },
            "anchors": {"lake-maggiore": {"reference_frame": 900}},
            "source_blend": "/fixture/earth.blend",
        }

    def audit(self):
        records = []
        for f in range(self.spec["frame_count"]):
            t = Fraction(f, 24)
            records.append(
                {
                    "frame": f,
                    "source_frame": round(self.journey.source_time(t) * 24) + 1,
                    "world_roles": [],
                    "screen_roles": [],
                    "photo_opacity": 0,
                    "cloud_banks_2d": 0,
                }
            )
        return records

    def test_new_cloud_host_preserves_every_flight_and_all_closing_frames(self):
        records = self.audit()
        count = check_route_frames(self.spec, records)
        self.assertEqual(
            count, sum(round((v.arrival - v.travel) * 24) for v in self.journey.visits)
        )
        self.assertEqual([r["source_frame"] for r in records[-96:]], list(range(961, 1057)))
        self.assertEqual(self.journey.duration * 24, 1462)

    def test_route_audit_rejects_a_fixed_reference_frame(self):
        records = self.audit()
        f = round((self.journey.visits[1].travel + Fraction(1, 2)) * 24)
        records[f]["source_frame"] = 900
        with self.assertRaisesRegex(AssertionError, "source frame replaced"):
            check_route_frames(self.spec, records)
        records = self.audit()
        records[f]["cloud_banks_2d"] = 6
        with self.assertRaises(AssertionError):
            check_route_frames(self.spec, records)

    def test_arrival_cue_waits_for_flight_and_photo_waits_for_both_cloud_layers(self):
        for visit in self.journey.visits:
            cue = visit.cloud_motion
            if cue is None:
                continue
            self.assertGreater(cue.start, float(visit.arrival))
            self.assertFalse(cue.screen(float(visit.arrival)))
            self.assertFalse(any(p.active for p in cue.world(float(visit.arrival))))
            self.assertGreaterEqual(float(visit.photo_open) + 1e-9, cue.reveal_at)
            self.assertGreater(float(visit.photo_open), cue.world_start)
            self.assertGreaterEqual(visit.photo_fade - visit.photo_full, 2)
            before = visit.weather_frame(cue.world_start - 0.01)
            self.assertFalse(any(e.space == "world_3d" for e in before.active_effects))
            self.assertFalse(visit.weather_frame(visit.departure).active_effects)
            self.assertFalse(cue.screen(float(visit.departure)))
            if cue.exit_at is not None:
                self.assertFalse(any(p.active for p in cue.world(float(visit.departure))))

    def test_overcast_arrivals_do_not_fabricate_sunshine_or_weather_changes(self):
        for visit in self.journey.visits[:3]:
            for f in range(round(visit.arrival * 24), round(visit.departure * 24)):
                effects = visit.weather_frame(Fraction(f, 24)).active_effects
                self.assertFalse(any(e.role in ("sunbeams", "cloud_veil") for e in effects))
        for visit in self.journey.visits[1:3]:
            self.assertEqual(visit.plan.recipe_id, "continue")
            self.assertFalse(visit.plan.pulses)
            # Unchanged weather continues; it does not replay a cloud curtain.
            self.assertIsNone(visit.cloud_motion)

    def test_curtains_only_mark_real_arrivals_into_cloud(self):
        curtains = {v.place: v.cloud_motion for v in self.journey.visits if v.cloud_motion}
        self.assertEqual(set(curtains), {"Como", "Neuschwanstein"})
        # Como's next stop is also overcast: no closing curtain on departure.
        self.assertIsNone(curtains["Como"].exit_at)
        self.assertIsNotNone(curtains["Neuschwanstein"].exit_at)
        for visit in self.journey.visits[4:]:
            for f in range(round(visit.arrival * 24), round(visit.departure * 24)):
                roles = {e.role for e in visit.weather_frame(Fraction(f, 24)).active_effects}
                self.assertNotIn("cloud_veil", roles)

    def test_clouds_without_a_closing_curtain_fade_out_instead_of_popping(self):
        visit = self.journey.visits[0]
        strengths = [
            sum(
                e.strength
                for e in visit.weather_frame(Fraction(f, 24)).active_effects
                if e.role == "terrain_clouds"
            )
            for f in range(round(visit.photo_fade * 24), round(visit.departure * 24) + 1)
        ]
        self.assertGreater(strengths[0], 0.5)
        self.assertEqual(strengths[-1], 0)
        self.assertTrue(all(abs(a - b) < 0.25 for a, b in zip(strengths, strengths[1:])))

    def test_native_job_schedule_matches_movie_clock_and_excludes_flights(self):
        jobs = list(requests(self.spec, self.library))
        self.assertTrue(jobs)
        self.assertEqual(len({j[0] for j in jobs}), len(jobs))
        for key, anchor, source, frame, motion, clock, clouds in jobs:
            visit = self.journey.active(clock)
            self.assertGreaterEqual(clock, visit.arrival)
            if motion is not None:
                self.assertGreaterEqual(float(clock) + 1e-9, motion.world_start)
            self.assertEqual(clock, Fraction(int(key.split("_")[1]), 24))
            self.assertEqual(source, round(self.journey.source_time(clock) * 24) + 1)
            self.assertEqual(anchor, visit.id.removeprefix("clip-"))
            self.assertEqual(motion, visit.cloud_motion)
            self.assertEqual(clouds, visit.cloud_layout)
            self.assertTrue(all(e.time_seconds == float(clock) for e in frame.effects))

    def test_optional_anthology_keeps_its_own_clock_without_album_cues(self):
        spec = copy.deepcopy(self.spec)
        spec["gallery"]["pairs"] = [["sunny", "rain"]]
        gallery = [j for j in requests(spec, self.library) if j[0].startswith("gallery_")]
        self.assertEqual(len(gallery), 67)
        for i, (_, anchor, source, _frame, motion, clock, clouds) in enumerate(gallery):
            self.assertEqual(clock, Fraction(i, 12))
            self.assertIsNone(motion)
            self.assertIsNone(clouds)
            self.assertEqual(anchor, "lake-maggiore")
            self.assertEqual(source, 900)

    def test_build_commands_target_one_spec_and_do_not_render_unrequested_films(self):
        path = Path("/fixture/v2/spec.json")
        journey = render_commands(path, self.spec, "journey")
        self.assertEqual(len(journey), 4)
        self.assertTrue(all(str(path) in command for command in journey))
        world = journey[1]
        self.assertLess(world.index(self.spec["source_blend"]), world.index("--python"))
        self.assertEqual(world[-2:], ["--group", "journey"])
        self.assertTrue(all(command[-2:] == ["--kind", "journey"] for command in journey[2:]))
        gallery = render_commands(path, self.spec, "gallery")
        self.assertEqual(len(gallery), 3)
        self.assertFalse(any("render_weather_content.py" in " ".join(c) for c in gallery))
        both = render_commands(path, self.spec, "both")
        self.assertEqual(both[1][-2:], ["--group", "all"])


if __name__ == "__main__":
    unittest.main()
