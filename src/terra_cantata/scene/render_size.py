"""Render size and sample overrides for quick test cuts.

Kept apart from plan.py, whose digest fingerprints every rendered world."""

import copy


def parse_resolution(text):
    """'960x540' -> [960, 540]; both even, as the encoder needs."""
    width, height = (int(v) for v in text.lower().split("x"))
    if width < 16 or height < 16 or width % 2 or height % 2:
        raise ValueError(f"Resolution must be even and at least 16x16: {text}")
    return [width, height]


def with_render(plan, resolution=None, samples=None):
    """The plan rendered at another size or sample count, e.g. a quick test cut.

    Geography and timing are untouched, so the result still matches the project."""
    plan = copy.deepcopy(plan)
    if resolution:
        plan["resolution"] = list(resolution)
    if samples:
        plan["render"]["samples"] = int(samples)
    return plan
