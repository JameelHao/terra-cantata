"""Weather lighting shared by terrain and native weather passes.

These bounded presentation values translate resolved conditions into light;
they are not a claim to reconstruct radiometry at the capture location.
"""

from .cloud_passage import smooth


LOOKS = {
    "sunny": {
        "energy_factor": 1.08,
        "sun_color": (1.0, 0.965, 0.90),
        "sun_angle_degrees": 2.8,
        "sky_color": (0.34, 0.40, 0.47, 1),
        "sky_strength": 0.46,
    },
    "partly_cloudy": {
        "energy_factor": 0.83,
        "sun_color": (0.99, 0.965, 0.92),
        "sun_angle_degrees": 5.0,
        "sky_color": (0.43, 0.49, 0.55, 1),
        "sky_strength": 0.50,
    },
    "overcast": {
        "energy_factor": 0.36,
        "sun_color": (0.89, 0.94, 1.0),
        "sun_angle_degrees": 65.0,
        "sky_color": (0.68, 0.74, 0.80, 1),
        "sky_strength": 0.60,
    },
    "rain": {
        "energy_factor": 0.24,
        "sun_color": (0.85, 0.92, 1.0),
        "sun_angle_degrees": 75.0,
        "sky_color": (0.57, 0.64, 0.72, 1),
        "sky_strength": 0.55,
    },
    "snow": {
        "energy_factor": 0.38,
        "sun_color": (0.87, 0.94, 1.0),
        "sun_angle_degrees": 70.0,
        "sky_color": (0.64, 0.71, 0.80, 1),
        "sky_strength": 0.60,
    },
}


def weather_light(journey, time):
    """Keep preceding light in flight; change ground light after the 2D lead."""
    visit = journey.active(time)
    if visit is None:
        state = (
            journey.visits[0].weather
            if time < journey.visits[0].travel
            else journey.visits[-1].weather
        )
        return {**LOOKS[state], "from": state, "to": state, "blend": 1.0}
    index = journey.visits.index(visit)
    previous = journey.visits[max(0, index - 1)].weather
    target = visit.weather
    lead = visit.plan.start + visit.plan.lead_end
    progress = (
        1.0 if previous == target else smooth(float((time - lead) / (visit.photo_full - lead)))
    )
    left, right = LOOKS[previous], LOOKS[target]
    values = {}
    for key, start in left.items():
        end = right[key]
        values[key] = (
            tuple(a + (b - a) * progress for a, b in zip(start, end))
            if isinstance(start, tuple)
            else start + (end - start) * progress
        )
    return {**values, "from": previous, "to": target, "blend": progress}
