import json
import math
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np

from terra_cantata.weather.cloud_choreography import CloudChoreography
from terra_cantata.weather.cloud_layout import (
    LANDMARK,
    MAX_CLOUDS,
    MIN_CLOUDS,
    MIN_GAP,
    PHOTO_CARD,
    TITLE,
    layout,
    stable_seed,
)
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey
from terra_cantata.weather.visibility import (
    MAX_KM,
    MIN_KM,
    haze_for,
    haze_score,
    visibility_km,
)

ROOT = Path(__file__).resolve().parents[1]


def landscape(fog=0.0, size=(240, 360)):
    """A textured synthetic scene: dark ridges, bright snow, mid-tone fields."""
    rng = np.random.default_rng(7)
    h, w = size
    y, x = np.mgrid[0:h, 0:w] / np.array([h, w])[:, None, None]
    ridges = (np.sin(x * 40 + np.sin(y * 9) * 3) > 0.2).astype(float)
    base = 0.15 + 0.6 * ridges + 0.15 * rng.random((h, w))
    rgb = np.stack([base * 0.9, base, base * 1.05], axis=-1)
    rgb = np.clip(rgb, 0, 1)
    air = np.array([0.86, 0.88, 0.9])
    return (rgb * (1 - fog) + air * fog) * 255


class CloudLayoutTests(unittest.TestCase):
    def test_same_seed_same_layout_different_seed_different_layout(self):
        a = layout(stable_seed(2026, "clip-como"), 0.82)
        self.assertEqual(a, layout(stable_seed(2026, "clip-como"), 0.82))
        self.assertNotEqual(a, layout(stable_seed(2026, "clip-salzburg"), 0.82))

    def test_count_follows_coverage_and_varies_between_stops(self):
        sparse = [len(layout(stable_seed("s", i), 0.16)) for i in range(40)]
        dense = [len(layout(stable_seed("d", i), 0.82)) for i in range(40)]
        self.assertTrue(all(MIN_CLOUDS <= n <= MAX_CLOUDS for n in sparse + dense))
        self.assertLess(sum(sparse) / 40, sum(dense) / 40 - 2)
        self.assertGreater(len(set(dense)), 1, "overcast stops should not all get one count")
        self.assertLessEqual(max(sparse), 4)

    def test_clouds_keep_title_photo_and_landmark_clear_and_spread_out(self):
        for i in range(60):
            slots = layout(stable_seed("clear", i), 0.9)
            for s in slots:
                for x0, y0, x1, y1 in (TITLE, PHOTO_CARD):
                    self.assertFalse(x0 <= s.x <= x1 and y0 <= s.y <= y1)
                cx, cy, r = LANDMARK
                self.assertGreaterEqual(math.hypot((s.x - cx) * 1.78, s.y - cy), r * 1.78)
            gaps = [
                math.hypot((a.x - b.x) * 1.78, a.y - b.y)
                for j, a in enumerate(slots)
                for b in slots[j + 1 :]
            ]
            self.assertGreaterEqual(min(gaps), MIN_GAP)

    def test_curtain_motion_uses_the_stop_layout(self):
        slots = layout(stable_seed("x"), 0.82)
        rests = tuple((s.x, s.y, s.altitude) for s in slots)
        cue = CloudChoreography(0, "gather", rests=rests)
        poses = cue.world(30)
        self.assertEqual(len(poses), len(slots))
        for pose, (x, y, _h) in zip(poses, rests):
            self.assertAlmostEqual(pose.x, x, delta=0.02)
            self.assertAlmostEqual(pose.y, y, delta=0.02)
        with self.assertRaises(ValueError):
            CloudChoreography(0, rests=())


class VisibilityTests(unittest.TestCase):
    def test_fog_lowers_estimated_visibility_monotonically(self):
        km = [visibility_km(haze_score(landscape(f))) for f in (0, 0.25, 0.5, 0.75)]
        self.assertEqual(km, sorted(km, reverse=True))
        self.assertGreater(km[0], 20)
        self.assertLess(km[-1], 5)

    def test_mapping_range_and_haze_direction(self):
        self.assertEqual(visibility_km(0), MAX_KM)
        self.assertEqual(visibility_km(1), MIN_KM)
        strengths = [haze_for(k) for k in (0.3, 2, 10, 60)]
        self.assertEqual(strengths, sorted(strengths, reverse=True))
        with self.assertRaises(ValueError):
            haze_score(np.zeros((10, 10)))


class JourneyLayoutTests(unittest.TestCase):
    def journey(self, visibility=None):
        baseline = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())
        library = WeatherLibrary(json.loads((ROOT / "presets/weather-library.v1.json").read_text()))
        states = ["overcast", "overcast", "overcast", "snow", "partly_cloudy", "sunny"]
        stops = [
            dict(clip_id=key, place=key, weather=weather, visibility_km=visibility)
            for key, weather in zip(baseline["clips"], states)
        ]
        return compile_journey(baseline, stops, library, cloud_choreography=True)

    def test_every_stop_gets_its_own_cloud_arrangement(self):
        journey = self.journey()
        layouts = [v.cloud_layout for v in journey.visits]
        self.assertEqual(len(set(layouts)), len(layouts))
        for v in journey.visits:
            if v.cloud_motion:
                self.assertEqual(len(v.cloud_motion.rests), len(v.cloud_layout))

    def test_visibility_sets_haze_strength_and_distance(self):
        def haze(journey):
            visit = journey.visits[1]
            t = Fraction(round((visit.photo_full + 1) * 24), 24)
            return next(e for e in visit.weather_frame(t).active_effects if e.role == "air_haze")

        default, foggy, clear = self.journey(), self.journey(1.0), self.journey(50.0)
        self.assertNotIn("distance", dict(haze(default).parameters))
        self.assertGreater(haze(foggy).strength, haze(clear).strength)
        self.assertGreater(
            dict(haze(foggy).parameters)["distance"], dict(haze(clear).parameters)["distance"]
        )


if __name__ == "__main__":
    unittest.main()
