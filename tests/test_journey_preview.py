"""The short review must retain travel and a readable photo at every place."""

import copy
import json
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.scene.preview import PreviewTimeline, three_stop_cut
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.lighting import weather_light
from terra_cantata.weather.sequence import compile_journey


class PreviewTests(unittest.TestCase):
    def journey(self, last_weather="overcast"):
        baseline = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())
        library = WeatherLibrary(json.loads((ROOT / "presets/weather-library.v1.json").read_text()))
        stops = [
            dict(clip_id="clip-" + key, place=key, weather="overcast", cloud_motion=kind)
            for key, kind in [("como", "gather"), ("salzburg", "part"), ("hallstatt", "gather")]
        ]
        stops[-1]["weather"] = last_weather
        if last_weather in ("sunny", "partly_cloudy"):
            stops[-1]["cloud_motion"] = "part"
        return compile_journey(baseline, stops, library, cloud_choreography=True)

    def test_ten_seconds_contains_two_continuous_flights_and_three_readable_photos(self):
        journey = self.journey()
        cut = PreviewTimeline(three_stop_cut(journey, profile="compact"))
        self.assertEqual(cut.duration, 10)
        readable = {v.id: 0 for v in journey.visits}
        flights = set()
        previous = None
        for f in range(240):
            time = Fraction(f, 24)
            clock = cut.source_time(time)
            visit = journey.active(clock)
            self.assertIsNotNone(visit)
            if previous is not None:
                self.assertGreater(clock, previous)
            previous = clock
            if cut.segment(time).kind == "flight":
                self.assertLess(clock, visit.arrival)
                self.assertEqual(visit.photo_opacity(clock), 0)
                flights.add(visit.id)
            if visit.photo_opacity(clock) > 0.99:
                readable[visit.id] += 1
        self.assertEqual(len(flights), 2)
        self.assertTrue(all(count >= 18 for count in readable.values()), readable)
        for visit in journey.visits:
            self.assertAlmostEqual(
                float(cut.source_time(cut.output_time(visit.arrival))), float(visit.arrival)
            )

    def test_gaps_and_source_jumps_are_rejected(self):
        segments = three_stop_cut(self.journey())
        bad = copy.deepcopy(segments)
        bad[1]["source_start"] = "10"
        with self.assertRaisesRegex(ValueError, "jump"):
            PreviewTimeline(bad)
        with self.assertRaisesRegex(ValueError, "outside"):
            PreviewTimeline(segments).source_time(24)

    def test_review_reserves_three_unobscured_seconds_at_each_place(self):
        for weather in ("sunny", "partly_cloudy", "overcast", "rain", "snow"):
            with self.subTest(weather=weather):
                journey = self.journey(weather)
                cut = PreviewTimeline(three_stop_cut(journey))
                self.assertEqual(cut.duration, 24)
                clear = {v.id: 0 for v in journey.visits}
                flight_frames = 0
                last_clock = None
                for f in range(576):
                    time = Fraction(f, 24)
                    part = cut.segment(time)
                    clock = cut.source_time(time)
                    visit = journey.active(clock)
                    if last_clock is not None:
                        self.assertGreater(clock, last_clock)
                    last_clock = clock
                    if part.phase == "photo":
                        self.assertGreater(visit.photo_opacity(clock), 0.99)
                        if visit.cloud_motion is not None:
                            self.assertFalse(visit.cloud_motion.screen(float(clock)))
                        self.assertIn(
                            "terrain_clouds",
                            {e.role for e in visit.weather_frame(clock).active_effects},
                        )
                        clear[visit.id] += 1
                    if part.kind == "flight":
                        flight_frames += 1
                        self.assertLess(clock, visit.arrival)
                        self.assertEqual(visit.photo_opacity(clock), 0)
                self.assertEqual(set(clear.values()), {72})
                self.assertEqual(flight_frames, 108)

    def test_weather_lighting_changes_after_arrival_and_the_screen_lead(self):
        journey = self.journey("sunny")
        visit = journey.visits[-1]
        before = weather_light(journey, visit.travel)
        lead = weather_light(journey, visit.plan.start + visit.plan.lead_end)
        hold = weather_light(journey, visit.photo_full)
        self.assertEqual(before["blend"], 0)
        self.assertEqual(lead["blend"], 0)
        self.assertEqual(hold["blend"], 1)
        self.assertGreater(hold["energy_factor"], before["energy_factor"] * 2)
        self.assertLess(hold["sun_angle_degrees"], before["sun_angle_degrees"])


if __name__ == "__main__":
    unittest.main()
