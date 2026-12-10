"""Seekable, independent date glyph turns; no counting through invented dates."""

import math
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from .quarter_wheel import seconds, smooth


@dataclass(frozen=True)
class PhotoDateCue:
    asset_id: str
    captured_date: str
    settled_at: Fraction

    def __post_init__(self):
        parsed = date.fromisoformat(self.captured_date)
        if parsed.isoformat() != self.captured_date:
            raise ValueError("Date must be an exact ISO calendar date")

    @property
    def digits(self):
        return self.captured_date.replace("-", "")


@dataclass(frozen=True)
class GlyphTurn:
    slot: int
    old: str
    new: str
    progress: float = 0
    direction: int = 1

    @property
    def moving(self):
        return self.old != self.new


@dataclass(frozen=True)
class DateWheelPlan:
    cues: tuple[PhotoDateCue, ...]
    fps: Fraction
    duration: Fraction
    turn_seconds: Fraction = Fraction(4, 5)
    stagger_seconds: Fraction = Fraction(1, 40)

    def __post_init__(self):
        if not self.cues or self.fps <= 0 or self.duration <= 0 or self.turn_seconds <= 0:
            raise ValueError("Expected dates and positive frame rate, duration and turn time")
        if self.stagger_seconds < 0 or 7 * self.stagger_seconds >= self.turn_seconds:
            raise ValueError("Digit stagger must leave a positive turning interval")
        if self.cues[0].settled_at != 0:
            raise ValueError("The first date must be available at time zero")
        if self.cues[-1].settled_at >= self.duration:
            raise ValueError("The final date must settle before the end")
        for old, new in zip(self.cues, self.cues[1:]):
            if new.settled_at - old.settled_at < self.turn_seconds:
                raise ValueError("Overlapping date changes")

    @property
    def frame_count(self):
        return math.ceil(self.fps * self.duration)

    @staticmethod
    def stationary(cue):
        return tuple(GlyphTurn(i, value, value) for i, value in enumerate(cue.digits))

    def evaluate(self, time):
        time = seconds(time)
        if not 0 <= time < self.duration:
            raise ValueError("Time outside date plan")
        current = self.cues[0]
        for incoming in self.cues[1:]:
            if time >= incoming.settled_at:
                current = incoming
                continue
            begin = incoming.settled_at - self.turn_seconds
            if time <= begin:
                return self.stationary(current)
            changed = [i for i, (a, b) in enumerate(zip(current.digits, incoming.digits)) if a != b]
            glyphs = []
            span = self.turn_seconds - max(0, len(changed) - 1) * self.stagger_seconds
            direction = 1 if incoming.captured_date > current.captured_date else -1
            for i, (old, new) in enumerate(zip(current.digits, incoming.digits)):
                if old == new:
                    glyphs.append(GlyphTurn(i, old, old))
                    continue
                start = begin + changed.index(i) * self.stagger_seconds
                progress = smooth((time - start) / span)
                if progress <= 0:
                    glyphs.append(GlyphTurn(i, old, old))
                elif progress >= 1:
                    glyphs.append(GlyphTurn(i, new, new))
                else:
                    glyphs.append(GlyphTurn(i, old, new, progress, direction))
            return tuple(glyphs)
        return self.stationary(current)

    def evaluate_frame(self, frame):
        if not isinstance(frame, int) or not 0 <= frame < self.frame_count:
            raise ValueError("Frame outside date plan")
        return self.evaluate(Fraction(frame, 1) / self.fps)


def plan_from_spec(spec):
    return DateWheelPlan(
        tuple(
            PhotoDateCue(c["asset_id"], c["date"], seconds(c["settled_at"])) for c in spec["cues"]
        ),
        seconds(spec["fps"]),
        seconds(spec["duration"]),
        seconds(spec["turn_seconds"]),
        seconds(spec["stagger_seconds"]),
    )


def last_year_change(cues):
    """Seconds at which the last year turn has settled; year digits never move after it."""
    settled = 0.0
    for before, cue in zip(cues, cues[1:]):
        if cue["date"][:4] != before["date"][:4]:
            settled = cue["settled_at"]
    return settled
