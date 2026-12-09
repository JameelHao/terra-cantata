"""A rendered foreground cloud must not conceal a missing terrain cloud layer."""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.world import validate_world_clouds
from terra_cantata.weather.arrival import ArrivalWeatherCue
from terra_cantata.presentation.photos.card_motion import card_pose


class WorldWeatherTests(unittest.TestCase):
    def setUp(self):
        self.base = {"status": "complete", "engine": "CYCLES", "blend_sha256": "weather-scene"}
        self.audit = {
            "status": "base_scene_ready",
            "original_camera_geometry_flags_unchanged": True,
            "blend_sha256": "weather-scene",
            "clouds": [
                {
                    "stop": "Lake Maggiore",
                    "object": "local cloud",
                    "density": 105,
                    "scale": [0.165, 0.11, 0.095],
                }
            ],
        }

    def test_cloudless_cache_is_rejected_even_when_its_frames_are_complete(self):
        wrong = self.base | {"blend_sha256": "cloudless-scene"}
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_world_clouds(wrong, self.audit, "Lake Maggiore")
        self.assertEqual(
            validate_world_clouds(self.base, self.audit, "Lake Maggiore"), ["local cloud"]
        )

    def test_clouds_at_another_destination_do_not_satisfy_the_requirement(self):
        with self.assertRaisesRegex(ValueError, "No valid native"):
            validate_world_clouds(self.base, self.audit, "Hallstatt")

    def test_removed_or_disabled_world_clouds_are_rejected(self):
        for change in ({"density": 0}, {"scale": [0.1, 0, 0.1]}):
            audit = copy.deepcopy(self.audit)
            audit["clouds"][0].update(change)
            with self.assertRaisesRegex(ValueError, "No valid native"):
                validate_world_clouds(self.base, audit, "Lake Maggiore")
        with self.assertRaisesRegex(ValueError, "objects changed"):
            validate_world_clouds(self.base, self.audit, "Lake Maggiore", ["missing cloud"])

    def test_new_choreography_leaves_clear_time_for_photo_and_terrain_weather(self):
        design = json.loads((ROOT / "presets/layered-arrival.v2.json").read_text())
        reference = json.loads((ROOT / "presets" / design["reference_cloud_preset"]).read_text())
        clip = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())[
            "clips"
        ]["clip-lake-maggiore"]
        cue = ArrivalWeatherCue.from_clip("lake-maggiore", clip, design)
        clouds_clear = (
            float(cue.cloud_start)
            + max(b["end"] for b in reference["banks"]) * design["cloud_time_scale"]
        )
        self.assertGreater(float(cue.cloud_start - cue.arrival), 0)
        self.assertLess(clouds_clear, 38.61)
        self.assertGreater(39.8 - clouds_clear, 1.19)
        card = {"motion": design["card"], "reveal": design["trigger"]["photo_reveal"]}
        self.assertEqual(card_pose(card, clouds_clear - float(cue.cloud_start)).opacity, 1)


if __name__ == "__main__":
    unittest.main()
