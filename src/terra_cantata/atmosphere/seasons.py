"""One seasonal state for the globe, mountains, snow line and key light."""

from dataclasses import dataclass

from terra_cantata.geography.surface import smooth


@dataclass(frozen=True)
class SeasonState:
    atlas_mix: float
    snowline: float
    clay: tuple
    sunlight: tuple
    energy: float


STATES = {
    "winter": SeasonState(0, 650, (0.29, 0.34, 0.33, 1), (0.84, 0.92, 1), 2.65),
    "spring": SeasonState(1, 2500, (0.26, 0.37, 0.28, 1), (1, 0.96, 0.87), 2.85),
    "summer": SeasonState(1, 3200, (0.26, 0.35, 0.26, 1), (1, 0.96, 0.89), 2.90),
    "autumn": SeasonState(0.65, 2350, (0.38, 0.32, 0.22, 1), (1, 0.84, 0.68), 2.70),
}


def evaluate_season(track, time):
    current = track["initial"]
    if current not in STATES:
        raise ValueError("Unknown initial season")
    previous_end = -float("inf")
    for change in track["transitions"]:
        start, end = change["start"], change["end"]
        if (
            change["from"] != current
            or change["to"] not in STATES
            or end <= start
            or start < previous_end
        ):
            raise ValueError("Season transitions must be ordered, continuous and non-overlapping")
        a, b = STATES[current], STATES[change["to"]]
        if time < start:
            return a
        if time < end:
            p = float(smooth((time - start) / (end - start)))
            mix = lambda x, y: x + (y - x) * p  # noqa: B023 - used before p changes
            return SeasonState(
                mix(a.atlas_mix, b.atlas_mix),
                mix(a.snowline, b.snowline),
                tuple(map(mix, a.clay, b.clay)),
                tuple(map(mix, a.sunlight, b.sunlight)),
                mix(a.energy, b.energy),
            )
        current, previous_end = change["to"], end
    return STATES[current]
