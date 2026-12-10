"""Host scheduling: arrival, weather, content, departure; no image dependencies."""

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil

from .cloud_choreography import CloudChoreography
from .cloud_layout import layout, stable_seed
from .cloud_passage import smooth
from .composition import seconds
from .visibility import haze_for

# Clear skies never get a cloud curtain: the camera simply lands in the light.
CLEAR_SKIES = ("sunny", "partly_cloudy")


def uses_cloud_curtain(weather, recipe_id):
    """A curtain marks a real arrival into cloud, never clear or unchanged weather."""
    return weather not in CLEAR_SKIES and recipe_id != "continue"


@dataclass(frozen=True)
class Visit:
    id: str
    place: str
    weather: str
    travel: Fraction
    arrival: Fraction
    departure: Fraction
    source_travel: Fraction
    source_arrival: Fraction
    source_departure: Fraction
    plan: object
    photo_open: Fraction
    photo_full: Fraction
    photo_fade: Fraction
    photo_end: Fraction
    cloud_motion: CloudChoreography | None = None
    # Per-stop native cloud arrangement; None keeps the adapter's default.
    cloud_layout: tuple | None = None
    # Visibility in km sets the 2D air haze; None keeps the weather default.
    visibility_km: float | None = None

    def source_time(self, time):
        t = seconds(time)
        if t < self.arrival:
            return self.source_travel + t - self.travel
        p = (t - self.arrival) / (self.departure - self.arrival)
        return self.source_arrival + p * (self.source_departure - self.source_arrival)

    def weather_frame(self, time):
        t = seconds(time)
        frame = self.plan.evaluate(t)
        # Destination-local actors enter AFTER the 2D lead. They are not visible
        # during the geographic flight, even when the source state has clouds.
        lead = self.plan.start + self.plan.lead_end
        if self.plan.recipe_id == "continue":
            lead = self.arrival  # No new transition for unchanged weather.
        if self.cloud_motion is not None:
            lead = seconds(self.cloud_motion.world_start)
        world_in = smooth(float((t - lead) / seconds(".45")))
        screen_in = smooth(float((t - self.plan.start) / seconds(".18")))
        fade = 1 - smooth(float((t - self.photo_fade) / (self.departure - self.photo_fade)))
        samples = []
        for effect in frame.effects:
            if self.cloud_motion is not None and effect.role == "cloud_veil":
                continue  # The spatial cloud controller owns the curtain.
            amount = fade * (world_in if effect.space == "world_3d" else screen_in)
            if (
                self.cloud_motion is not None
                and self.cloud_motion.exit_at is not None
                and effect.role == "terrain_clouds"
            ):
                # Position and formation control the cloud reveal and exit;
                # do not fade the entire bank away during departure.
                amount = float(lead <= t < self.departure)
            if (
                self.visibility_km is not None
                and effect.role == "air_haze"
                and not effect.instance_id.startswith("transition.")
            ):
                strength, distance = haze_for(self.visibility_km)
                params = dict(effect.parameters) | {"distance": distance}
                effect = replace(
                    effect, strength=strength, parameters=tuple(sorted(params.items()))
                )
            samples.append(replace(effect, strength=effect.strength * amount))
        return replace(frame, effects=tuple(samples), content_ready=t >= self.photo_open)

    def photo_opacity(self, time):
        t = seconds(time)
        return smooth(float((t - self.photo_open) / (self.photo_full - self.photo_open))) * (
            1 - smooth(float((t - self.photo_fade) / (self.photo_end - self.photo_fade)))
        )


@dataclass(frozen=True)
class Journey:
    visits: tuple[Visit, ...]
    closing: Fraction
    duration: Fraction
    source_closing: Fraction

    def active(self, time):
        t = seconds(time)
        return next((v for v in self.visits if v.travel <= t < v.departure), None)

    def source_time(self, time):
        t = seconds(time)
        if t >= self.closing:
            return self.source_closing + t - self.closing
        visit = self.active(t)
        return visit.source_time(t) if visit else t


def compile_plan(library, previous, weather, start, seed, disabled=()):
    if previous:
        return library.compile(previous, weather, at=start, seed=seed, disabled=disabled)
    return library.compile_entry(weather, at=start, seed=seed, disabled=disabled)


def compile_journey(
    baseline, stops, library, *, fps=24, hold_seconds=6.4, seed=2026, cloud_choreography=False
):
    """Extend held shots; preserve every flight and the complete ending exactly."""
    fps = seconds(fps)
    if fps <= 0:
        raise ValueError("Frame rate must be positive")

    def tick(t):
        return Fraction(round(float(t) * fps), fps)

    cursor = tick(baseline["clips"][stops[0]["clip_id"]]["travel_start"])
    visits = []
    previous = None
    for index, stop in enumerate(stops):
        cue = baseline["clips"][stop["clip_id"]]
        a, b, c = (tick(cue[key]) for key in ("travel_start", "arrival", "clip_end"))
        arrival = cursor + b - a
        departure = arrival + tick(hold_seconds)
        start = arrival + tick(0.35)
        weather = stop["weather"]
        plan = compile_plan(library, previous, weather, start, seed)
        if cloud_choreography and weather in CLEAR_SKIES:
            # Drop the recipe's 2D cloud veil too, when another 2D lead remains.
            veils = {
                p.component.instance_id
                for p in plan.pulses
                if p.component.effect.role == "cloud_veil"
            }
            if veils:
                try:
                    plan = compile_plan(library, previous, weather, start, seed, veils)
                except ValueError:
                    pass
        photo_open = max(start + plan.content_open, arrival + tick(1.25))
        clouds = None
        if cloud_choreography:
            clouds = layout(
                stable_seed(seed, stop["clip_id"], stop.get("date", "")),
                library.cloud_coverage(weather),
            )
        motion = None
        if cloud_choreography and uses_cloud_curtain(weather, plan.recipe_id):
            following = stops[index + 1]["weather"] if index + 1 < len(stops) else None
            motion = CloudChoreography(
                start=float(start),
                kind=stop.get("cloud_motion") or "gather",
                # Close the curtain only when the next stop's weather differs.
                exit_at=(
                    float(departure - tick(1.7))
                    if following is not None and following != weather
                    else None
                ),
                seed=seed,
                world_delay=max(0.72, float(plan.lead_end)),
                rests=tuple((c.x, c.y, c.altitude) for c in clouds),
            )
            reveal_frame = ceil(motion.reveal_at * fps - 1e-9)
            photo_open = max(photo_open, Fraction(reveal_frame, fps))
        photo_full = photo_open + tick(0.5)
        photo_fade, photo_end = departure - tick(0.8), departure - tick(0.2)
        if photo_fade - photo_full < seconds(2):
            raise ValueError(
                "A visit needs two seconds of readable photography after weather opens"
            )
        visits.append(
            Visit(
                stop["clip_id"],
                stop["place"],
                stop["weather"],
                cursor,
                arrival,
                departure,
                a,
                b,
                c,
                plan,
                photo_open,
                photo_full,
                photo_fade,
                photo_end,
                motion,
                clouds,
                stop.get("visibility_km"),
            )
        )
        previous = stop["weather"]
        cursor = departure
    closing = tick(baseline["closing_start"])
    return Journey(
        tuple(visits), cursor, cursor + tick(baseline["duration_seconds"]) - closing, closing
    )


def gallery_anchor(spec):
    """The stop the weather studies play over: the clearest one, so every state reads."""
    chosen = spec.get("gallery", {}).get("anchor")
    if chosen:
        return chosen
    visits = spec.get("visits") or []
    for weather in ("sunny", "partly_cloudy"):
        for visit in visits:
            if visit["weather"] == weather:
                return visit["anchor"]
    return visits[-1]["anchor"] if visits else list(spec["anchors"])[-1]
