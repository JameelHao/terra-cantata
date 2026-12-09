"""Keep travel visible and reveal weather/photos only at the arrived place."""

from fractions import Fraction
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.arrival import ArrivalWeatherCue


class ArrivalWeatherTests(unittest.TestCase):
    def setUp(self):
        preset = json.loads((ROOT / "presets/cloud-arrival.v2.json").read_text())
        self.clip = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())[
            "clips"
        ]["clip-neuschwanstein"]
        self.cue = ArrivalWeatherCue.from_clip("neuschwanstein", self.clip, preset)

    def test_travel_and_flag_arrival_have_no_foreground_cloud_or_photo(self):
        for frame in range(round(self.clip["travel_start"] * 24), round(self.cue.cloud_start * 24)):
            state = self.cue.evaluate(Fraction(frame, 24))
            self.assertIsNone(state.weather_time)
            self.assertEqual(state.photo_opacity, 0)
        self.assertEqual(self.cue.cloud_start - self.cue.arrival, Fraction(3, 4))

    def test_clouds_reveal_the_same_destination_and_clear_before_departure(self):
        self.assertEqual(self.cue.evaluate(self.cue.cloud_start).weather_time, 0)
        self.assertEqual(self.cue.evaluate(self.cue.photo_start).photo_opacity, 0)
        self.assertEqual(self.cue.evaluate(self.cue.photo_full).photo_opacity, 1)
        for frame in range(594, 660):
            self.assertEqual(self.cue.evaluate(Fraction(frame, 24)).place_id, "neuschwanstein")
        self.assertIsNone(self.cue.evaluate(self.cue.departure).weather_time)
        self.assertEqual(self.cue.evaluate(self.cue.departure).photo_opacity, 0)

    def test_travel_cannot_be_used_as_cloud_transition(self):
        with self.assertRaises(ValueError):
            ArrivalWeatherCue(
                "neuschwanstein",
                Fraction(24),
                Fraction(23),
                Fraction(25),
                Fraction(26),
                Fraction(27),
            )

    def test_random_seek_preserves_the_arrival_gate(self):
        frames = [648, 540, 608, 576, 640, 594, 540]
        sequential = {f: self.cue.evaluate(Fraction(f, 24)) for f in sorted(set(frames))}
        self.assertEqual(
            [self.cue.evaluate(Fraction(f, 24)) for f in frames], [sequential[f] for f in frames]
        )


if __name__ == "__main__":
    unittest.main()
