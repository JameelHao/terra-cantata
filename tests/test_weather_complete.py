import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey
from terra_cantata.adapters.preview.weather import ScreenWeatherRenderer


class CompleteWeatherTests(unittest.TestCase):
    def setUp(self):
        self.library = WeatherLibrary(
            json.loads((ROOT / "presets/weather-library.v1.json").read_text())
        )
        self.baseline = json.loads(
            (ROOT / "examples/alps-six-stops/expected-cues.json").read_text()
        )
        names = ["Como", "Salzburg", "Hallstatt", "Neuschwanstein", "Turin", "Lake Maggiore"]
        states = ["sunny", "overcast", "overcast", "snow", "partly_cloudy", "sunny"]
        self.stops = [
            dict(clip_id=key, place=name, weather=state)
            for key, name, state in zip(self.baseline["clips"], names, states)
        ]
        self.journey = compile_journey(self.baseline, self.stops, self.library)

    def test_first_entry_never_fabricates_previous_observation(self):
        for target in self.library.states:
            plan = self.library.compile_entry(target, at=5)
            self.assertEqual(plan.source_state, "entry")
            self.assertFalse(plan.evaluate(4).active_effects)
            lead = plan.evaluate(5 + plan.lead_end / 2)
            self.assertTrue(any(e.space == "screen_2d" for e in lead.active_effects))
            self.assertFalse(any(e.space == "world_3d" for e in lead.active_effects))
            self.assertEqual(
                {e.space for e in plan.evaluate(20).active_effects}, {"screen_2d", "world_3d"}
            )

    def test_flights_and_ending_keep_every_original_frame(self):
        for visit in self.journey.visits:
            count = round((visit.arrival - visit.travel) * 24)
            for f in range(count):
                self.assertEqual(
                    self.journey.source_time(visit.travel + Fraction(f, 24)),
                    visit.source_travel + Fraction(f, 24),
                )
        for f in range(96):
            self.assertEqual(
                self.journey.source_time(self.journey.closing + Fraction(f, 24)),
                40 + Fraction(f, 24),
            )
        self.assertEqual(self.journey.duration * 24, 1462)

    def test_world_weather_waits_for_arrival_and_2d_lead(self):
        for visit in self.journey.visits:
            self.assertFalse(visit.weather_frame(visit.travel).active_effects)
            if visit.plan.recipe_id != "continue":
                mid = visit.plan.start + visit.plan.lead_end / 2
                self.assertFalse(
                    any(e.space == "world_3d" for e in visit.weather_frame(mid).active_effects)
                )
            self.assertTrue(
                any(
                    e.role == "terrain_clouds"
                    for e in visit.weather_frame(visit.photo_full).active_effects
                )
            )

    def test_photo_waits_for_content_gate_and_stays_readable(self):
        for visit in self.journey.visits:
            self.assertGreaterEqual(visit.photo_open, visit.plan.start + visit.plan.content_open)
            self.assertEqual(visit.photo_opacity(visit.photo_open), 0)
            self.assertEqual(visit.photo_opacity(visit.photo_full), 1)
            self.assertGreaterEqual(visit.photo_fade - visit.photo_full, 2)
            self.assertEqual(visit.photo_opacity(visit.departure), 0)
            self.assertFalse(visit.weather_frame(visit.departure).active_effects)

    def test_same_weather_changes_place_without_replaying_transition(self):
        visit = self.journey.visits[2]
        self.assertEqual(visit.plan.recipe_id, "continue")
        self.assertFalse(visit.plan.pulses)
        self.assertFalse(
            any(
                e.instance_id.startswith("transition.")
                for e in visit.weather_frame(visit.photo_full).effects
            )
        )

    def test_no_rain_added_to_actual_itinerary(self):
        for visit in self.journey.visits:
            self.assertFalse(
                any(
                    e.role == "rain_volume"
                    for e in visit.weather_frame(visit.photo_full).active_effects
                )
            )
        self.assertTrue(
            any(
                e.role == "snow_volume"
                for e in self.journey.visits[3]
                .weather_frame(self.journey.visits[3].photo_full)
                .active_effects
            )
        )

    def test_screen_sunbeams_have_shaped_shafts_and_survive_random_seek(self):
        from PIL import ImageStat

        renderer = ScreenWeatherRenderer(self.library.registry, (640, 360))
        plan = self.library.compile("sunny", "sunny")
        a = renderer.render(plan.evaluate(30), plan)["behind_content"].copy()
        renderer.render(plan.evaluate(1000), plan)
        b = renderer.render(plan.evaluate(30), plan)["behind_content"]
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertGreater(ImageStat.Stat(a.getchannel("A")).stddev[0], 5)

    def test_plan_change_reconciles_removed_screen_instances(self):
        renderer = ScreenWeatherRenderer(self.library.registry, (640, 360))
        rain = self.library.compile("rain", "rain")
        sun = self.library.compile("sunny", "sunny")
        self.assertIsNotNone(
            renderer.render(rain.evaluate(4), rain)["in_front_of_content"].getbbox()
        )
        self.assertIsNone(renderer.render(sun.evaluate(5), sun)["in_front_of_content"].getbbox())
        self.assertFalse(any(s["role"] == "rain_overlay" for s in renderer.current))

    def test_content_avoidance_is_an_optional_host_input(self):
        from PIL import ImageStat

        renderer = ScreenWeatherRenderer(self.library.registry, (640, 360))
        plan = self.library.compile("rain", "rain")
        frame = plan.evaluate(4)
        standalone = renderer.render(frame, plan)["in_front_of_content"].copy()
        protected = renderer.render(frame, plan, protected_regions=((0.5, 0.2, 0.9, 0.8),))[
            "in_front_of_content"
        ]
        region = (320, 72, 576, 288)
        self.assertGreater(
            ImageStat.Stat(standalone.getchannel("A").crop(region)).mean[0],
            ImageStat.Stat(protected.getchannel("A").crop(region)).mean[0] * 1.5,
        )
        self.assertEqual(
            standalone.crop((0, 0, 100, 100)).tobytes(), protected.crop((0, 0, 100, 100)).tobytes()
        )
        with self.assertRaises(ValueError):
            renderer.render(frame, plan, protected_regions=((0.8, 0.2, 0.1, 0.9),))

    def test_weather_periods_cannot_make_photography_unreadable(self):
        with self.assertRaises(ValueError):
            compile_journey(self.baseline, self.stops, self.library, hold_seconds=2)


if __name__ == "__main__":
    unittest.main()
