"""A short editorial cut of an existing journey, sampled without losing flights."""

from dataclasses import dataclass
from fractions import Fraction

from terra_cantata.weather.composition import seconds


@dataclass(frozen=True)
class PreviewSegment:
    start: Fraction
    end: Fraction
    source_start: Fraction
    source_end: Fraction
    visit_id: str
    kind: str
    phase: str | None = None

    def source_time(self, time):
        progress = (seconds(time) - self.start) / (self.end - self.start)
        return self.source_start + progress * (self.source_end - self.source_start)


class PreviewTimeline:
    def __init__(self, segments):
        self.segments = tuple(
            PreviewSegment(
                **{
                    k: seconds(v) if k in ("start", "end", "source_start", "source_end") else v
                    for k, v in item.items()
                }
            )
            for item in segments
        )
        if not self.segments or self.segments[0].start != 0:
            raise ValueError("Preview must start at zero")
        previous = None
        for part in self.segments:
            if part.end <= part.start or part.source_end <= part.source_start:
                raise ValueError("Preview intervals must advance")
            if previous and (
                part.start != previous.end or part.source_start != previous.source_end
            ):
                raise ValueError("Preview contains a time or geographic jump")
            previous = part
        self.duration = self.segments[-1].end

    def segment(self, time):
        t = seconds(time)
        if not 0 <= t < self.duration:
            raise ValueError("Frame outside preview")
        return next(p for p in self.segments if p.start <= t < p.end)

    def source_time(self, time):
        return self.segment(time).source_time(time)

    def output_time(self, time):
        t = seconds(time)
        for p in self.segments:
            if p.source_start <= t <= p.source_end:
                return p.start + (t - p.source_start) / (p.source_end - p.source_start) * (
                    p.end - p.start
                )
        raise ValueError("Source cue outside preview")


def three_stop_cut(journey, *, profile="review"):
    """Retain both flights and reserve three unobscured photo seconds per stop.

    The 24-second review timing allocates time to each phase independently.
    ``compact`` reproduces the rejected ten-second study for comparisons only.
    """
    if len(journey.visits) < 3:
        raise ValueError("Three visits are required")
    first, second, third = journey.visits[:3]
    if profile == "compact":
        entries = [
            (0.35, first.arrival - seconds(0.6), first.arrival, first.id, "approach", None),
            (2.6, first.arrival, first.departure, first.id, "hold", None),
            (1.1, second.travel, second.arrival, second.id, "flight", None),
            (2.6, second.arrival, second.departure, second.id, "hold", None),
            (0.7, third.travel, third.arrival, third.id, "flight", None),
            (2.65, third.arrival, third.departure, third.id, "hold", None),
        ]
    elif profile == "review":
        entries = [
            (
                Fraction(1, 2),
                first.arrival - seconds(0.6),
                first.arrival,
                first.id,
                "approach",
                None,
            )
        ]
        for i, visit in enumerate((first, second, third)):
            if i:
                entries.append(
                    (
                        Fraction(5, 2) if i == 1 else Fraction(2),
                        visit.travel,
                        visit.arrival,
                        visit.id,
                        "flight",
                        None,
                    )
                )
            clear_start = visit.photo_full
            clear_end = visit.photo_fade
            if visit.cloud_motion:
                clear_start = max(clear_start, seconds(visit.cloud_motion.start) + seconds("3.4"))
                if visit.cloud_motion.exit_at is not None:
                    clear_end = min(clear_end, seconds(visit.cloud_motion.exit_at))
            if clear_end <= clear_start:
                raise ValueError("No unobscured source photo interval")
            entries.extend(
                [
                    (Fraction(7, 3), visit.arrival, clear_start, visit.id, "hold", "entry"),
                    (Fraction(3), clear_start, clear_end, visit.id, "hold", "photo"),
                    (Fraction(1), clear_end, visit.departure, visit.id, "hold", "exit"),
                ]
            )
    else:
        raise ValueError("Unknown preview timing profile: " + profile)
    cursor = Fraction()
    result = []
    for duration, start, end, visit, kind, phase in entries:
        stop = cursor + seconds(duration)
        result.append(
            dict(
                start=str(cursor),
                end=str(stop),
                source_start=str(start),
                source_end=str(end),
                visit_id=visit,
                kind=kind,
                phase=phase,
            )
        )
        cursor = stop
    PreviewTimeline(result)
    return result
