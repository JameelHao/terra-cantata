"""Fair weather leaves the centre open and never creates snowfall or early light."""

import json
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.adapters.preview.daylight import apply_daylight, daylight_state
from terra_cantata.weather.arrival import ArrivalWeatherCue
from terra_cantata.weather.cloud_passage import bank_pose


class FairWeatherTests(unittest.TestCase):
    def setUp(self):
        self.specs = [
            json.loads((ROOT / "presets" / name).read_text())
            for name in ("sunny-arrival.v1.json", "partly-cloudy-arrival.v1.json")
        ]

    def test_daylight_does_not_change_the_world_before_its_arrival_trigger(self):
        source = Image.new("RGBA", (64, 36), (70, 100, 85, 255))
        for spec in self.specs:
            for time in (-1, 0):
                result = apply_daylight(source, None, spec["daylight"], time)
                self.assertEqual(result.tobytes(), source.tobytes())

    def test_fair_weather_has_no_precipitation_or_cloud_centres_over_the_subject(self):
        for spec in self.specs:
            self.assertEqual(spec["snow"]["count"], 0)
            for bank in spec["banks"]:
                for f in range(72):
                    pose = bank_pose(bank, f / 24)
                    self.assertFalse(0.25 < pose.screen_x < 0.75 and 0.25 < pose.screen_y < 0.75)

    def test_sunlight_rises_gently_and_stays_bounded(self):
        for spec in self.specs:
            gains = [daylight_state(spec["daylight"], f / 24)[1] for f in range(72)]
            self.assertTrue(all(1 <= value <= 1.18 for value in gains))
            self.assertLess(max(abs(b - a) for a, b in zip(gains, gains[1:])), 0.02)
        sunny = self.specs[0]["daylight"]
        self.assertEqual(daylight_state(sunny, 2), daylight_state(sunny, 2.9))

    def test_both_designs_share_the_same_lake_arrival_and_photo_cue(self):
        clip = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())[
            "clips"
        ]["clip-lake-maggiore"]
        cues = [ArrivalWeatherCue.from_clip("lake-maggiore", clip, p) for p in self.specs]
        self.assertEqual(cues[0], cues[1])
        self.assertEqual(cues[0].cloud_start, 37)
        self.assertIsNone(cues[0].evaluate(36.9).weather_time)


if __name__ == "__main__":
    unittest.main()
