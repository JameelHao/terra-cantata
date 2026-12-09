"""Weather entry/exit and photo-associated snowfall must survive random seeking."""

import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.cloud_passage import bank_pose, snow_strength


class CloudPassageTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / "presets/cloud-passage.v1.json").read_text())

    def test_clouds_are_absent_at_the_start_and_clear_the_photo_at_the_end(self):
        for bank in self.spec["banks"]:
            self.assertEqual(bank_pose(bank, 0).strength, 0)
            self.assertEqual(
                bank_pose(bank, self.spec["duration"] - 1 / self.spec["fps"]).strength, 0
            )

    def test_banks_enter_from_opposite_sides_and_travel_past_each_other(self):
        for bank in self.spec["banks"]:
            start, end = bank_pose(bank, bank["start"]), bank_pose(bank, bank["end"])
            if bank["side"] < 0:
                self.assertLess(start.screen_x, 0)
                self.assertGreater(end.screen_x, 1)
            else:
                self.assertGreater(start.screen_x, 1)
                self.assertLess(end.screen_x, 0)

    def test_snow_waits_for_the_confirmed_german_photo(self):
        snow = self.spec["snow"]
        self.assertEqual(snow_strength(snow, self.spec["date_transition"][1]), 0)
        self.assertEqual(snow_strength(snow, snow["full"]), 1)

    def test_cloud_motion_is_repeatable_and_bounded_when_seeking_backwards(self):
        for bank in self.spec["banks"]:
            sequential = [bank_pose(bank, f / 24) for f in range(144)]
            for f in (132, 36, 66, 0, 80, 36):
                self.assertEqual(bank_pose(bank, f / 24), sequential[f])
            self.assertTrue(all(0 <= p.strength <= 1 for p in sequential))
            self.assertTrue(all(p.z < self.spec["camera_z"] for p in sequential))


if __name__ == "__main__":
    unittest.main()
