"""Weather fragments compose without photos and cannot lose their depth contract."""

from dataclasses import replace
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.composition import RendererBindings
from terra_cantata.weather.library import WeatherLibrary


def signatures(frame, space=None):
    return {
        sample.instance_id: (sample.effect_id, sample.strength, sample.parameters, sample.seed)
        for sample in frame.active_effects
        if space is None or sample.space == space
    }


class WeatherCompositionTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / "presets/weather-library.v1.json").read_text())
        self.library = WeatherLibrary(self.spec)

    def test_all_20_directed_changes_and_five_continuations_compile_without_album_inputs(self):
        for old in self.library.states:
            for new in self.library.states:
                with self.subTest(old=old, new=new):
                    plan = self.library.compile(old, new)
                    frame = plan.evaluate(100)
                    self.assertEqual(
                        {e.space for e in frame.active_effects}, {"screen_2d", "world_3d"}
                    )
                    self.assertTrue(frame.content_ready and frame.weather_settled)

    def test_2d_leads_and_world_weather_holds_until_the_handoff_for_every_pair(self):
        for old in self.library.states:
            for new in self.library.states:
                if old == new:
                    continue
                with self.subTest(old=old, new=new):
                    plan = self.library.compile(old, new, at=10)
                    before = plan.evaluate(9)
                    lead = plan.evaluate(plan.start + plan.lead_end / 2)
                    self.assertEqual(signatures(before, "world_3d"), signatures(lead, "world_3d"))
                    self.assertNotEqual(
                        signatures(before, "screen_2d"), signatures(lead, "screen_2d")
                    )

    def test_sunny_hold_keeps_beams_and_terrain_clouds_long_after_transition(self):
        plan = self.library.compile("overcast", "sunny")
        for time in (3, 30, 3000):
            frame = plan.evaluate(time)
            effects = {e.role: e for e in frame.active_effects}
            self.assertGreater(effects["sunbeams"].strength, 0)
            self.assertGreater(effects["terrain_clouds"].strength, 0)
            self.assertFalse(
                any(e.instance_id.startswith("transition.") for e in frame.active_effects)
            )

    def test_rain_and_snow_use_separate_components_during_the_overlap(self):
        plan = self.library.compile("rain", "snow")
        effects = {e.instance_id: e for e in plan.evaluate(1.3).effects}
        self.assertGreater(effects["terrain.rain"].strength, 0)
        self.assertGreater(effects["terrain.snow"].strength, 0)
        self.assertNotEqual(effects["terrain.rain"].effect_id, effects["terrain.snow"].effect_id)
        self.assertNotEqual(plan.recipe_id, self.library.compile("snow", "rain").recipe_id)

    def test_same_weather_does_not_repeat_a_transition_or_reset_component_time(self):
        first = self.library.compile("sunny", "rain", at=10, seed=42)
        continuation = self.library.compile("rain", "rain", at=20, seed=42)
        self.assertEqual(continuation.pulses, ())
        self.assertEqual(
            first.evaluate(20).active_effects, continuation.evaluate(20).active_effects
        )

    def test_registered_replacement_changes_only_the_selected_component_and_cache_identity(self):
        original = self.library.registry.get("screen.sunbeams")
        custom = replace(original, id="studio.sunbeams", version="2")
        self.library.registry.register(custom)
        base = self.library.compile("overcast", "sunny")
        modified = self.library.compile(
            "overcast", "sunny", replacements={"light.beams": custom.id}
        )
        a, b = signatures(base.evaluate(5)), signatures(modified.evaluate(5))
        self.assertEqual(b.pop("light.beams")[0], custom.id)
        a.pop("light.beams")
        self.assertEqual(a, b)
        self.assertNotEqual(base.fingerprint, modified.fingerprint)

    def test_3d_cloud_plugin_cannot_be_replaced_by_a_2d_overlay(self):
        with self.assertRaisesRegex(ValueError, "role, space and layer"):
            self.library.compile(
                "overcast", "sunny", replacements={"terrain.clouds": "screen.cloud_veil"}
            )

    def test_optional_component_can_be_unplugged_but_required_weather_cannot(self):
        plan = self.library.compile("partly_cloudy", "sunny", disabled=["air.haze"])
        self.assertNotIn("air.haze", signatures(plan.evaluate(5)))
        for instance in ("light.beams", "terrain.clouds"):
            with self.assertRaisesRegex(ValueError, "required roles"):
                self.library.compile("sunny", "sunny", disabled=[instance])

    def test_renderer_preflight_prevents_partial_output_when_a_plugin_is_missing(self):
        plan = self.library.compile("sunny", "rain")
        calls = []
        bindings = RendererBindings(
            ["world.volumes", "world.depth", "world.lighting", "world.particles", "screen.rgba"]
        )
        bindings.bind(self.library.registry.get("world.cloud_volume"), calls.append)
        with self.assertRaisesRegex(ValueError, "Missing renderer"):
            bindings.dispatch(plan.evaluate(10))
        self.assertEqual(calls, [])
        with self.assertRaisesRegex(ValueError, "Missing renderer"):
            bindings.validate_plan(plan)

    def test_bound_plugins_receive_each_active_fragment_once(self):
        plan = self.library.compile("sunny", "snow")
        effects = {t.target.effect for t in plan.tracks} | {p.component.effect for p in plan.pulses}
        bindings = RendererBindings({cap for effect in effects for cap in effect.capabilities})
        for effect in effects:
            bindings.bind(effect, lambda sample: sample.instance_id)
        bindings.validate_plan(plan)
        frame = plan.evaluate(1.6)
        self.assertEqual(bindings.dispatch(frame), tuple(e.instance_id for e in frame.effects))

    def test_one_effect_type_supports_multiple_independent_instances(self):
        components = self.spec["states"]["sunny"]["components"]
        components["ridge.clouds"] = copy.deepcopy(components["terrain.clouds"])
        components["ridge.clouds"]["parameters"]["coverage"] = 0.06
        frame = WeatherLibrary(self.spec).compile("sunny", "sunny").evaluate(3)
        clouds = [e for e in frame.effects if e.role == "terrain_clouds"]
        self.assertEqual(len(clouds), 2)
        self.assertEqual(len({e.effect_id for e in clouds}), 1)
        self.assertEqual(len({e.seed for e in clouds}), 2)

    def test_zero_strength_is_dispatched_so_old_rain_does_not_remain_on_screen(self):
        plan = self.library.compile("rain", "sunny")
        effects = {t.target.effect for t in plan.tracks} | {p.component.effect for p in plan.pulses}
        bindings = RendererBindings({cap for effect in effects for cap in effect.capabilities})
        for effect in effects:
            bindings.bind(effect, lambda sample: (sample.instance_id, sample.strength))
        values = dict(bindings.dispatch(plan.evaluate(10)))
        self.assertEqual(values["terrain.rain"], 0)
        self.assertEqual(values["foreground.rain"], 0)
        self.assertEqual(values["transition.wet_air"], 0)
        self.assertGreater(values["light.beams"], 0)

    def test_random_seek_and_input_mutation_do_not_change_a_compiled_plan(self):
        plan = self.library.compile("sunny", "rain", at=3, seed=17)
        expected = [plan.evaluate(t) for t in (3, 3.4, 4.2, 6, 12)]
        self.spec["states"]["sunny"]["components"].clear()
        for index in (4, 1, 3, 0, 2):
            self.assertEqual(plan.evaluate((3, 3.4, 4.2, 6, 12)[index]), expected[index])
        self.assertEqual(plan.evaluate_frame(144, 24), plan.evaluate(6))

    def test_invalid_route_or_early_3d_change_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "explicit known"):
            self.library.compile("unknown", "rain")
        self.spec["recipes"]["rain_entry"]["windows"]["rain_volume"] = [0, 2]
        with self.assertRaisesRegex(ValueError, "before the 2D lead"):
            WeatherLibrary(self.spec).compile("sunny", "rain")


if __name__ == "__main__":
    unittest.main()
