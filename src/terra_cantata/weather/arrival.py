"""Destination weather starts after arrival; it never controls geographic travel."""

from dataclasses import dataclass
from fractions import Fraction

from terra_cantata.presentation.timeline.quarter_wheel import seconds, smooth


@dataclass(frozen=True)
class ArrivalState:
    place_id: str
    weather_time: Fraction | None
    photo_opacity: float


@dataclass(frozen=True)
class ArrivalWeatherCue:
    place_id: str
    arrival: Fraction
    cloud_start: Fraction
    photo_start: Fraction
    photo_full: Fraction
    departure: Fraction

    def __post_init__(self):
        if (
            not self.place_id
            or not self.arrival
            < self.cloud_start
            < self.photo_start
            < self.photo_full
            < self.departure
        ):
            raise ValueError(
                "Weather must follow arrival, reveal that place's photo, and end before departure"
            )

    @classmethod
    def from_clip(cls, place_id, clip, preset):
        trigger = preset["trigger"]
        if trigger["event"] != "place.arrived":
            raise ValueError("Clouds must be attached to place.arrived")
        arrival = seconds(clip["arrival"])
        begin = arrival + seconds(trigger["delay_seconds"])
        reveal = trigger["photo_reveal"]
        cue = cls(
            place_id,
            arrival,
            begin,
            begin + seconds(reveal[0]),
            begin + seconds(reveal[1]),
            seconds(clip["clip_end"]),
        )
        if seconds(preset["duration"]) != cue.departure - cue.cloud_start:
            raise ValueError("Weather render duration must match the destination dwell")
        return cue

    def evaluate(self, time):
        time = seconds(time)
        if not self.cloud_start <= time < self.departure:
            return ArrivalState(self.place_id, None, 0.0)
        opacity = smooth((time - self.photo_start) / (self.photo_full - self.photo_start))
        return ArrivalState(self.place_id, time - self.cloud_start, opacity)
