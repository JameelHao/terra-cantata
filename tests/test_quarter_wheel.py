"""Behavioral checks for arrival state, chapter boundaries and independent seeking."""

from copy import deepcopy
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.presentation.timeline.quarter_wheel import (
    calendar_positions,
    compile_wheel,
    seconds,
)


class QuarterWheelTests(unittest.TestCase):
    def setUp(self):
        self.project = json.loads((ROOT / "examples/alps-six-stops/project.json").read_text())
        self.theme = json.loads((ROOT / "presets/combination-wheel.v2.json").read_text())
        self.plan = compile_wheel(self.project, self.theme)

    def test_cues_match_independently_recorded_v12(self):
        expected = json.loads((ROOT / "examples/alps-six-stops/expected-cues.json").read_text())
        for stop in self.plan.stops:
            for cue in (
                "travel_start",
                "arrival",
                "photo_start",
                "photo_end",
                "photo_exit",
                "clip_end",
            ):
                self.assertEqual(getattr(stop, cue), seconds(expected["clips"][stop.clip_id][cue]))
        self.assertEqual(self.plan.duration, expected["duration_seconds"])
        self.assertEqual(self.plan.frame_count, expected["frame_count"])

    def test_same_quarter_stays_still_across_three_locations(self):
        drums = self.plan.evaluate("13.5").drums
        for sample in ("13.5", "17.2", "18.5", "23.5", "24.5", "27"):
            self.assertEqual(self.plan.evaluate(sample).position, 1)
            self.assertEqual(self.plan.evaluate(sample).drums, drums)

    def test_2026_is_exactly_stationary_during_q1_to_q2(self):
        reference = self.plan.evaluate("28").drums[:4]
        quarter_positions = []
        for frame in range(28 * 24, 32 * 24):
            state = self.plan.evaluate_frame(frame)
            self.assertEqual(state.drums[:4], reference)
            quarter_positions.append(state.drums[-1].position)
        self.assertEqual(tuple(d.position for d in reference), (2, 0, 2, 6))
        self.assertEqual(quarter_positions[0], 4)
        self.assertEqual(quarter_positions[-1], 5)
        self.assertEqual(quarter_positions, sorted(quarter_positions))

    def test_cross_year_rotates_only_last_year_digit_and_quarter(self):
        before, middle, after = (self.plan.evaluate(t).drums for t in ("12.28", "12.64", "13"))
        self.assertEqual(before[:3], middle[:3])
        self.assertEqual(middle[:3], after[:3])
        self.assertEqual((before[3].position, middle[3].position, after[3].position), (5, 5.5, 6))
        self.assertEqual((before[4].position, middle[4].position, after[4].position), (3, 3.5, 4))
        self.assertEqual(after[4].symbols[int(after[4].position) % 4], "1")

    def test_year_carry_keeps_unchanged_digits_and_crosses_zero_continuously(self):
        before, after = calendar_positions(("2029 Q4", "2030 Q1"))
        self.assertEqual(before, (2, 0, 2, 9, 3))
        self.assertEqual(after, (2, 0, 3, 10, 4))
        self.assertEqual(after[:2], before[:2])

    def test_editorial_revisit_reverses_only_changed_drums(self):
        forward, back = calendar_positions(("2026 Q2", "2025 Q4"))
        self.assertEqual(forward[:3], back[:3])
        self.assertEqual(back[3], 5)
        self.assertEqual(back[4], -1)

    def test_v1_theme_remains_usable(self):
        legacy = json.loads((ROOT / "presets/quarter-wheel.v1.json").read_text())
        self.assertEqual(compile_wheel(self.project, legacy), self.plan)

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
        self.assertEqual(plan.periods[0], "Date pending")
        for sample in ("6.5", "10", "12.8"):
            state = plan.evaluate(sample)
            self.assertEqual(state.drums, ())
            self.assertEqual(state.date_label, "Date pending")
        self.assertIsNone(plan.evaluate("13").date_label)
        self.assertEqual(tuple(d.position for d in plan.evaluate("13").drums), (2, 0, 2, 6, 0))

    def test_rational_fps_and_short_travel(self):
        project = deepcopy(self.project)
        project["render"]["fps"] = {"numerator": 30000, "denominator": 1001}
        project["sequence"]["clips"][1]["timing"]["travel_seconds"] = 0.2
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
