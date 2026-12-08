"""Behavioral checks for arrival state, chapter boundaries and independent seeking."""
from copy import deepcopy
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from terra_cantata.presentation.timeline.quarter_wheel import compile_wheel, seconds


class QuarterWheelTests(unittest.TestCase):
    def setUp(self):
        self.project = json.loads((ROOT / "examples/alps-six-stops/project.json").read_text())
        self.theme = json.loads((ROOT / "presets/quarter-wheel.v1.json").read_text())
        self.plan = compile_wheel(self.project, self.theme)

    def test_cues_match_independently_recorded_v12(self):
        expected = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())
        for stop in self.plan.stops:
            for cue in ("travel_start", "arrival", "photo_start", "photo_end", "photo_exit", "clip_end"):
                self.assertEqual(getattr(stop, cue), seconds(expected["clips"][stop.clip_id][cue]))
        self.assertEqual(self.plan.duration, expected["duration_seconds"])
        self.assertEqual(self.plan.frame_count, expected["frame_count"])

    def test_same_quarter_stays_still_across_three_locations(self):
        for sample in ("13.5", "17.2", "18.5", "23.5", "24.5", "27"):
            self.assertEqual(self.plan.evaluate(sample).position, 1)

    def test_cross_quarter_roll_finishes_at_arrival_without_early_visit(self):
        begin = self.plan.evaluate("29.78")
        middle = self.plan.evaluate("30.14")
        end = self.plan.evaluate("30.5")
        self.assertEqual(begin.position, 1)
        self.assertAlmostEqual(middle.position, 1.5)
        self.assertEqual(middle.visited_count, 4)
        self.assertEqual(middle.caption_opacity, 0)
        self.assertEqual(end.position, 2)
        self.assertEqual(end.visited_count, 5)
        self.assertEqual(end.caption_opacity, 0)
        self.assertEqual(self.plan.evaluate("31").caption_opacity, 1)

    def test_nonintegral_arrival_never_appears_on_previous_frame(self):
        stop = self.plan.stops[-1]
        boundary = math.ceil(stop.arrival * self.plan.fps)
        self.assertEqual(self.plan.evaluate_frame(boundary - 1).visited_count, 5)
        self.assertEqual(self.plan.evaluate_frame(boundary).visited_count, 6)

    def test_random_access_matches_sequential_evaluation(self):
        selected = (0, 181, 435, 719, 725, 732, 745, 1000)
        sequential = [self.plan.evaluate_frame(frame) for frame in range(self.plan.frame_count)]
        for frame in reversed(selected):
            self.assertEqual(self.plan.evaluate_frame(frame), sequential[frame])

    def test_revisit_is_not_collapsed_into_a_place(self):
        project = deepcopy(self.project)
        repeated = deepcopy(project["sequence"]["clips"][0])
        repeated["id"] = "clip-como-again"
        project["sequence"]["clips"].append(repeated)
        plan = compile_wheel(project, self.theme)
        self.assertEqual(len(plan.stops), 7)
        self.assertEqual(plan.periods[-1], "2025 Q4")
        self.assertEqual(plan.stops[-1].chapter, 3)

    def test_unknown_date_does_not_get_invented(self):
        project = deepcopy(self.project)
        project["visits"][0]["when"] = {"precision": "unknown", "value": None, "basis": "unknown"}
        plan = compile_wheel(project, self.theme)
        self.assertEqual(plan.periods[0], "日期待定")

    def test_rational_fps_and_short_travel(self):
        project = deepcopy(self.project)
        project["render"]["fps"] = {"numerator": 30000, "denominator": 1001}
        project["sequence"]["clips"][1]["timing"]["travel_seconds"] = .2
        plan = compile_wheel(project, self.theme)
        stop = plan.stops[1]
        self.assertEqual(plan.fps, Fraction(30000, 1001))
        self.assertEqual(plan.evaluate(stop.travel_start).position, 0)
        self.assertEqual(plan.evaluate(stop.arrival).position, 1)

    def test_single_stop_and_zero_travel(self):
        project = deepcopy(self.project)
        project["sequence"]["clips"] = project["sequence"]["clips"][:1]
        project["sequence"]["season_track"]["transitions"] = []
        project["sequence"]["clips"][0]["timing"]["travel_seconds"] = 0
        plan = compile_wheel(project, self.theme)
        self.assertEqual(plan.evaluate(plan.opening_end).visited_count, 1)
        self.assertEqual(plan.periods, ("2025 Q4",))

    def test_end_frame_is_exclusive(self):
        with self.assertRaises(ValueError):
            self.plan.evaluate_frame(self.plan.frame_count)
        with self.assertRaises(ValueError):
            self.plan.evaluate(self.plan.duration)


if __name__ == "__main__":
    unittest.main()
