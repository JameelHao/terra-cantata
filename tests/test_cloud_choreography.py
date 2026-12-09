import sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.cloud_choreography import CloudChoreography


class CloudChoreographyTests(unittest.TestCase):
    def test_2d_enters_before_any_world_cloud(self):
        for kind in ("gather", "part"):
            cue = CloudChoreography(1, kind)
            self.assertFalse(cue.screen(0.9))
            self.assertTrue(cue.screen(1.5))
            self.assertFalse(any(p.active for p in cue.world(1.5)))
            self.assertTrue(any(p.active for p in cue.world(2)))

    def test_native_banks_translate_and_change_volume_shape(self):
        for kind in ("gather", "part"):
            cue = CloudChoreography(0, kind)
            a = cue.world(1.05)
            b = cue.world(2.8)
            self.assertGreater(sum(abs(x.x - y.x) + abs(x.y - y.y) for x, y in zip(a, b)), 0.2)
            self.assertTrue(any(abs(x.scale - y.scale) > 0.2 for x, y in zip(a, b)))
            self.assertTrue(all(x.evolution != y.evolution for x, y in zip(a, b)))

    def test_clouds_clear_screen_but_world_clouds_remain(self):
        cue = CloudChoreography(0, "gather")
        self.assertFalse(cue.screen(4))
        self.assertTrue(all(p.active for p in cue.world(4)))
        self.assertTrue(all(p.active for p in cue.world(400)))

    def test_spatial_departure_precedes_deactivation(self):
        cue = CloudChoreography(0, exit_at=6)
        a = cue.world(6)
        b = cue.world(7.2)
        self.assertTrue(all(p.active for p in b))
        self.assertTrue(all(y.x > x.x + 0.6 for x, y in zip(a, b)))
        self.assertFalse(any(p.active for p in cue.world(8)))

    def test_opacity_does_not_perform_the_main_screen_movement(self):
        cue = CloudChoreography(0)
        a = cue.screen(0.65)
        b = cue.screen(1.4)
        c = cue.screen(2.3)
        for left, right in zip(a, b):
            self.assertEqual(left.opacity, right.opacity)
            self.assertNotEqual(left.x, right.x)
        self.assertNotEqual(b[0].x, c[0].x)
        self.assertNotEqual(b[0].y, c[0].y)

    def test_forward_and_parting_profiles_are_distinct_and_seek_safe(self):
        a = CloudChoreography(0, "gather")
        b = CloudChoreography(0, "part")
        expected = (a.screen(1.8), a.world(1.8))
        self.assertNotEqual(a.screen(1.8), b.screen(1.8))
        self.assertNotEqual(a.world(1.8), b.world(1.8))
        a.screen(100)
        a.world(0.1)
        self.assertEqual(expected, (a.screen(1.8), a.world(1.8)))

    def test_premature_departure_and_unknown_motion_rejected(self):
        with self.assertRaises(ValueError):
            CloudChoreography(0, "fade")
        with self.assertRaises(ValueError):
            CloudChoreography(0, exit_at=1)


if __name__ == "__main__":
    unittest.main()
