"""Deterministic quarter-wheel and arrival state, independent of Blender.

This is a presentation compiler for the existing Project contract, not the
general scene compiler. Time is kept rational until continuous easing is sampled.
"""

import math
import re
from dataclasses import asdict, dataclass
from datetime import date
from fractions import Fraction


def seconds(value):
    return Fraction(str(value))


def smooth(value):
    value = max(0.0, min(1.0, float(value)))
    return value**3 * (value * (value * 6 - 15) + 10)


@dataclass(frozen=True)
class Stop:
    clip_id: str
    visit_id: str
    place_id: str
    name: str
    country: str
    period: str
    chapter: int
    season: str
    travel_start: Fraction
    arrival: Fraction
    photo_start: Fraction
    photo_end: Fraction
    photo_exit: Fraction
    clip_end: Fraction


@dataclass(frozen=True)
class DrumState:
    """An unwrapped mechanical position; unchanged digits have identical state."""

    symbols: tuple[str, ...]
    position: float


def calendar_positions(periods):
    """Move only changed digits, with continuous carries such as 9 -> 0.

    Editorial revisits run backwards. Unknown dates break continuity and never
    borrow numbers from an adjacent known date.
    """
    result = []
    previous = None
    for period in periods:
        match = re.fullmatch(r"(\d{4}) Q([1-4])", period)
        if not match:
            result.append(None)
            previous = None
            continue
        year, quarter = match.groups()
        ordinal = int(year) * 4 + int(quarter) - 1
        digits = tuple(map(int, year)) + (int(quarter) - 1,)
        if previous is None:
            positions = digits
        else:
            positions = []
            for old, new, size in zip(previous[1], digits, (10, 10, 10, 10, 4)):
                delta = (new - old) % size if ordinal >= previous[0] else -((old - new) % size)
                positions.append(old + delta)
            positions = tuple(positions)
        result.append(positions)
        previous = ordinal, positions
    return tuple(result)


@dataclass(frozen=True)
class WheelState:
    position: float
    visited_count: int
    current_stop: int | None
    caption_opacity: float
    hud_opacity: float
    outro: bool
    drums: tuple[DrumState, ...]
    date_label: str | None


@dataclass(frozen=True)
class WheelPlan:
    title: str
    fps: Fraction
    width: int
    height: int
    periods: tuple[str, ...]
    drum_positions: tuple[tuple[int, ...] | None, ...]
    stops: tuple[Stop, ...]
    opening_end: Fraction
    closing_start: Fraction
    duration: Fraction
    roll_seconds: Fraction
    caption_delay: Fraction
    caption_reveal: Fraction
    caption_exit: Fraction

    @property
    def frame_count(self):
        return math.ceil(self.duration * self.fps)

    def evaluate_frame(self, frame):
        """The public frame is zero-based; Blender converts its frame minus one."""
        if not isinstance(frame, int) or frame < 0 or frame >= self.frame_count:
            raise ValueError("Frame outside the presentation plan")
        return self.evaluate(Fraction(frame, 1) / self.fps)

    def evaluate(self, time):
        time = seconds(time)
        if time < 0 or time >= self.duration:
            raise ValueError("Time outside the presentation plan")
        position = 0.0
        previous_chapter = 0
        for stop in self.stops:
            if stop.chapter != previous_chapter:
                start = max(stop.travel_start, stop.arrival - self.roll_seconds)
                if time >= stop.arrival:
                    position = float(stop.chapter)
                elif time >= start:
                    span = stop.arrival - start
                    progress = smooth((time - start) / span) if span else 1.0
                    position = previous_chapter + (stop.chapter - previous_chapter) * progress
                else:
                    break
            previous_chapter = stop.chapter
        visited = sum(stop.arrival <= time for stop in self.stops)
        current = visited - 1 if visited else None
        opacity = 0.0
        if current is not None:
            stop = self.stops[current]
            opacity = smooth((time - stop.arrival - self.caption_delay) / self.caption_reveal)
            if current + 1 < len(self.stops):
                upcoming = self.stops[current + 1]
                exit_duration = min(self.caption_exit, upcoming.arrival - upcoming.travel_start)
                if time >= upcoming.travel_start:
                    opacity *= (
                        1 - smooth((time - upcoming.travel_start) / exit_duration)
                        if exit_duration
                        else 0
                    )
            else:
                opacity *= 1 - smooth((time - self.closing_start) / self.caption_exit)
        hud_start = max(Fraction(0), self.opening_end - Fraction(3, 5))
        hud = smooth((time - hud_start) / Fraction(3, 5))
        chapter = min(math.floor(position), len(self.periods) - 1)
        next_chapter = min(chapter + 1, len(self.periods) - 1)
        old, new = self.drum_positions[chapter], self.drum_positions[next_chapter]
        drums = ()
        if old is not None:
            progress = position - chapter
            target = new if new is not None else old
            drums = tuple(
                DrumState(tuple("0123456789" if index < 4 else "1234"), a + (b - a) * progress)
                for index, (a, b) in enumerate(zip(old, target))
            )
        label = self.periods[chapter] if old is None else None
        return WheelState(
            position, visited, current, opacity * hud, hud, time >= self.closing_start, drums, label
        )


def period_label(when):
    if when["precision"] == "quarter":
        # Date precision is validated by the existing project schema.
        return when["value"]
    if when["precision"] == "date":
        actual = date.fromisoformat(when["value"])
        return f"{actual.year:04d} Q{(actual.month - 1) // 3 + 1}"
    if when["precision"] == "unknown":
        return "Date pending"
    raise ValueError("Unsupported date precision")


def compile_wheel(project, theme):
    places = {p["id"]: p for p in project["places"]}
    visits = {v["id"]: v for v in project["visits"]}
    if len(places) != len(project["places"]) or len(visits) != len(project["visits"]):
        raise ValueError("Duplicate place or visit ID")
    sequence = project["sequence"]
    timing = theme["motion"]
    for key in ("roll_seconds", "caption_reveal_seconds", "caption_exit_seconds"):
        if seconds(timing[key]) <= 0:
            raise ValueError(f"Expected a positive {key}")
    if seconds(timing["caption_delay_seconds"]) < 0:
        raise ValueError("Caption delay cannot be negative")
    opening_end = sum((seconds(s["seconds"]) for s in sequence["opening"]), Fraction(0))
    cursor = opening_end
    temporary = []
    periods = []
    seen = set()
    for clip in sequence["clips"]:
        if clip["id"] in seen:
            raise ValueError("Duplicate clip ID")
        seen.add(clip["id"])
        visit = visits[clip["visit_id"]]
        place = places[visit["place_id"]]
        period = period_label(visit["when"])
        # Consecutive chapters preserve editorial order, including a revisit.
        if not periods or period != periods[-1]:
            periods.append(period)
        cues = {"travel_start": cursor}
        for cue, duration in (
            ("arrival", "travel_seconds"),
            ("photo_start", "settle_seconds"),
            ("photo_end", "photo_seconds"),
            ("photo_exit", "exit_seconds"),
            ("clip_end", "gap_seconds"),
        ):
            span = seconds(clip["timing"][duration])
            if span < 0:
                raise ValueError("Negative clip duration")
            cursor += span
            cues[cue] = cursor
        temporary.append((clip, visit, place, period, len(periods) - 1, cues))
    if not temporary:
        raise ValueError("A wheel needs at least one clip")
    cue_index = {item[0]["id"]: item[-1] for item in temporary}
    transitions = []
    for transition in sequence["season_track"]["transitions"]:
        anchor = transition["end"]
        end = cue_index[anchor["clip_id"]][anchor["cue"]] + seconds(anchor["offset_seconds"])
        transitions.append((end, transition["to"]))
    transitions.sort()
    stops = []
    for clip, visit, place, period, chapter, cues in temporary:
        season = sequence["season_track"]["initial"]
        for end, target in transitions:
            if end <= cues["arrival"]:
                season = target
        stops.append(
            Stop(
                clip["id"],
                visit["id"],
                place["id"],
                place["name"],
                place["country"],
                period,
                chapter,
                season,
                **cues,
            )
        )
    closing_start = cursor
    cursor += sum((seconds(s["seconds"]) for s in sequence["closing"]), Fraction(0))
    fps_data = project["render"]["fps"]
    fps = Fraction(fps_data["numerator"], fps_data["denominator"])
    if fps <= 0 or cursor <= 0:
        raise ValueError("Expected positive frame rate and duration")
    resolution = project["render"]["resolution"]
    return WheelPlan(
        project["title"],
        fps,
        resolution["width"],
        resolution["height"],
        tuple(periods),
        calendar_positions(periods),
        tuple(stops),
        opening_end,
        closing_start,
        cursor,
        seconds(timing["roll_seconds"]),
        seconds(timing["caption_delay_seconds"]),
        seconds(timing["caption_reveal_seconds"]),
        seconds(timing["caption_exit_seconds"]),
    )


def plan_summary(plan):
    result = asdict(plan)
    result["stops"] = [
        {
            key: str(value) if isinstance(value, Fraction) else value
            for key, value in asdict(stop).items()
        }
        for stop in plan.stops
    ]
    for key, value in list(result.items()):
        if isinstance(value, Fraction):
            result[key] = str(value)
    result["frame_count"] = plan.frame_count
    result["frame_convention"] = "zero-based; time = frame / fps"
    return result
