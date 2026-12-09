"""Cloud depth must survive photo reveal instead of becoming one flat overlay."""

import json
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.adapters.preview.layered import compose_weather_depth
from terra_cantata.adapters.preview.daylight import daylight_state
from terra_cantata.presentation.photos.card_motion import card_pose


class LayeredWeatherTests(unittest.TestCase):
    def setUp(self):
        self.design = json.loads((ROOT / "presets/layered-arrival.v1.json").read_text())
        self.reference = json.loads(
            (ROOT / "presets" / self.design["reference_cloud_preset"]).read_text()
        )

    def test_photo_occludes_back_cloud_but_near_cloud_occludes_photo(self):
        world = Image.new("RGBA", (3, 1), "black")
        back = Image.new("RGBA", (3, 1), "blue")
        card = Image.new("RGBA", (3, 1))
        card.putpixel((1, 0), (255, 255, 255, 255))
        card.putpixel((2, 0), (255, 255, 255, 255))
        near = Image.new("RGBA", (3, 1))
        near.putpixel((2, 0), (255, 0, 0, 255))
        result = compose_weather_depth(world, back, card, near)
        self.assertEqual(
            [result.getpixel((x, 0)) for x in range(3)],
            [(0, 0, 255, 255), (255, 255, 255, 255), (255, 0, 0, 255)],
        )
        self.assertEqual(world.getpixel((0, 0)), (0, 0, 0, 255))

    def test_original_cloud_banks_are_partitioned_at_the_photo_depth(self):
        back = self.design["background_banks"]
        front = self.design["foreground_banks"]
        self.assertEqual(sorted(back + front), sorted(b["id"] for b in self.reference["banks"]))
        card_z = self.design["card"]["settled_z"]
        for bank in self.reference["banks"]:
            if bank["id"] in back:
                self.assertLess(bank["z"], card_z)
            else:
                self.assertGreater(bank["z"] - bank["size"][2] / 2, card_z)

    def test_card_reveals_in_perspective_then_holds_still(self):
        spec = {"motion": self.design["card"], "reveal": self.design["trigger"]["photo_reveal"]}
        self.assertEqual(card_pose(spec, 0).opacity, 0)
        moving = card_pose(spec, 0.9)
        settled = card_pose(spec, 1.15)
        self.assertTrue(0 < moving.opacity < 1)
        self.assertLess(moving.z, settled.z)
        self.assertNotEqual(moving.yaw, settled.yaw)
        self.assertEqual(settled, card_pose(spec, 2.9))

    def test_light_waits_for_clouds_to_part(self):
        light = self.design["daylight"]
        self.assertEqual(daylight_state(light, 1.15), (0, 1))
        self.assertGreater(daylight_state(light, 2)[1], 1)


if __name__ == "__main__":
    unittest.main()
