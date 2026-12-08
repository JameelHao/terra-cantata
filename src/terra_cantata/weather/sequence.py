"""Host scheduling: arrival, weather, content, departure; no image dependencies."""
from dataclasses import dataclass, replace
from fractions import Fraction
from .composition import WeatherFrame, seconds
from .cloud_passage import smooth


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
        if self.plan.recipe_id == 'continue':
            lead = self.arrival  # No new transition for unchanged weather.
        world_in = smooth(float((t - lead) / seconds('.45')))
        screen_in = smooth(float((t - self.plan.start) / seconds('.18')))
        fade = 1 - smooth(float((t - self.photo_fade) / (self.departure - self.photo_fade)))
        samples = tuple(replace(e, strength=e.strength * fade * (world_in if e.space == 'world_3d' else screen_in)) for e in frame.effects)
        return replace(frame, effects=samples, content_ready=t >= self.photo_open)

    def photo_opacity(self, time):
        t = seconds(time)
        return smooth(float((t-self.photo_open)/(self.photo_full-self.photo_open))) * (1-smooth(float((t-self.photo_fade)/(self.photo_end-self.photo_fade))))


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


def compile_journey(baseline, stops, library, *, fps=24, hold_seconds=6.4, seed=2026):
    """Extend held shots; preserve every flight and the complete ending exactly."""
    def tick(t):
        return Fraction(round(float(t) * fps), fps)
    cursor = tick(baseline['clips'][stops[0]['clip_id']]['travel_start'])
    visits = []; previous = None
    for stop in stops:
        cue = baseline['clips'][stop['clip_id']]
        a, b, c = (tick(cue[key]) for key in ('travel_start', 'arrival', 'clip_end'))
        arrival = cursor + b - a
        departure = arrival + tick(hold_seconds)
        start = arrival + tick(.35)
        plan = library.compile(previous, stop['weather'], at=start, seed=seed) if previous else library.compile_entry(stop['weather'], at=start, seed=seed)
        photo_open = max(start + plan.content_open, arrival + tick(1.25))
        photo_full = photo_open + tick(.5)
        photo_fade, photo_end = departure-tick(.8), departure-tick(.2)
        if photo_fade-photo_full < seconds(2):
            raise ValueError('A visit needs two seconds of readable photography after weather opens')
        visits.append(Visit(stop['clip_id'], stop['place'], stop['weather'], cursor, arrival, departure,
                            a,b,c,plan,photo_open,photo_full,photo_fade,photo_end))
        previous=stop['weather']; cursor=departure
    closing = tick(baseline['closing_start'])
    return Journey(tuple(visits), cursor, cursor+tick(baseline['duration_seconds'])-closing, closing)
