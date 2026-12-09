"""Regression coverage for the user's unchanged-year and photo-date requirements."""

from fractions import Fraction
from pathlib import Path
import sys
import unittest

from terra_cantata.presentation.timeline.date_wheel import DateWheelPlan, PhotoDateCue


class DateWheelTests(unittest.TestCase):
    def setUp(self):
        self.plan = DateWheelPlan(
            tuple(
                PhotoDateCue(a, d, Fraction(t))
                for a, d, t in (
                    ("salzburg", "2026-01-24", 0),
                    ("hallstatt", "2026-01-25", 3),
                    ("germany", "2026-02-01", 6),
                )
            ),
            Fraction(24),
            Fraction(8),
        )

    def test_year_never_moves_across_both_transitions(self):
        reference = self.plan.evaluate(0)[:4]
        for frame in range(self.plan.frame_count):
            self.assertEqual(self.plan.evaluate_frame(frame)[:4], reference)

    def test_same_month_changes_only_last_day_digit(self):
        original = self.plan.evaluate(0)
        saw_motion = False
        for frame in range(53, 72):
            state = self.plan.evaluate_frame(frame)
            self.assertEqual(state[:7], original[:7])
            saw_motion |= state[7].moving
        self.assertTrue(saw_motion)
        self.assertEqual("".join(g.new for g in self.plan.evaluate(3)), "20260125")

    def test_month_boundary_changes_only_three_slots(self):
        old = self.plan.evaluate(5)
        middle = self.plan.evaluate("5.6")
        self.assertEqual([g.slot for g in middle if g.moving], [5, 6, 7])
        self.assertEqual(old[:5], middle[:5])
        self.assertEqual("".join(g.new for g in self.plan.evaluate(6)), "20260201")

    def test_jump_does_not_show_intermediate_dates(self):
        middle = self.plan.evaluate("5.6")
        self.assertEqual((middle[6].old, middle[6].new), ("2", "0"))
        self.assertEqual((middle[7].old, middle[7].new), ("5", "1"))

    def test_random_seek_is_order_independent(self):
        sequential = [self.plan.evaluate_frame(i) for i in range(self.plan.frame_count)]
        for i in (180, 65, 0, 135, 12, 72, 135):
            self.assertEqual(self.plan.evaluate_frame(i), sequential[i])

    def test_cross_year_preserves_202_prefix(self):
        plan = DateWheelPlan(
            (
                PhotoDateCue("como", "2025-12-07", Fraction(0)),
                PhotoDateCue("salzburg", "2026-01-24", Fraction(3)),
            ),
            Fraction(24),
            Fraction(4),
        )
        self.assertEqual(plan.evaluate(0)[:3], plan.evaluate("2.6")[:3])
        self.assertEqual((plan.evaluate("2.6")[3].old, plan.evaluate("2.6")[3].new), ("5", "6"))

    def test_invalid_missing_and_quarter_dates_are_rejected(self):
        for value in ("", "2026 Q1", "2026-02-30", "20260124"):
            with self.assertRaises(ValueError):
                PhotoDateCue("bad", value, Fraction(0))

    def test_bounds_and_overlapping_transitions_are_rejected(self):
        for i in (-1, self.plan.frame_count):
            with self.assertRaises(ValueError):
                self.plan.evaluate_frame(i)
        with self.assertRaises(ValueError):
            DateWheelPlan(
                (self.plan.cues[0], PhotoDateCue("later", "2026-02-01", Fraction(1, 2))),
                Fraction(24),
                Fraction(8),
            )


if __name__ == "__main__":
    unittest.main()
