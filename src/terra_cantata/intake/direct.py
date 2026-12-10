"""Intake report → editable project (the pipeline's ``direct`` stage).

Every default is recorded in ``defaults_applied`` so a person can see and
override it; nothing here is specific to one itinerary.
"""

from datetime import date

from terra_cantata.intake.gazetteer import distance_km
from terra_cantata.intake.report import LANDMARK_CONFIDENCE

SKY_CONFIDENCE = 0.8
DRAFT_CONDITION = "partly_cloudy"
OPENING = [
    {"kind": "globe_hold", "seconds": 1.2},
    {"kind": "approach_region", "seconds": 3.2},
    {"kind": "region_hold", "seconds": 0.4},
]
CLOSING = [{"kind": "pullback", "seconds": 3}, {"kind": "overview_hold", "seconds": 1}]
ENVELOPE = {
    "start": {"cue": "arrival", "offset_seconds": -0.35},
    "full": {"cue": "photo_start", "offset_seconds": 0},
    "fade_start": {"cue": "photo_end", "offset_seconds": 0},
    "end": {"cue": "photo_exit", "offset_seconds": 0},
}
RENDER = {
    "fps": {"numerator": 24, "denominator": 1},
    "resolution": {"width": 2560, "height": 1440},
    "profile": "final",
}


def season_of(day):
    month = date.fromisoformat(day).month
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring"}.get(
        month, "summer" if month in (6, 7, 8) else "autumn"
    )


def profile_for(condition, season):
    """Weather profile of presets/alps-relief.v1.json for a condition in a season.

    Rain has no journey treatment yet (rain volumes are an anthology study), so it
    renders as overcast and says so.
    """
    if condition == "sunny":
        return ("winter-soft-sun" if season == "winter" else "spring-clear-lake"), None
    if condition == "partly_cloudy":
        return "spring-broken-cloud", None
    if condition == "snow":
        return "winter-snowfall", None
    if condition == "rain":
        return "winter-overcast", "Rain renders as overcast; the journey has no rain treatment."
    return "winter-overcast", None


def travel_seconds(previous, place):
    if previous is None:
        return 1.6
    km = distance_km(
        previous["longitude"], previous["latitude"], place["longitude"], place["latitude"]
    )
    return round(min(3.2, max(1.5, 1.5 + km / 150)), 1)


def caption_name(place, photo):
    """A recognized landmark names the stop (Neuschwanstein); otherwise its locality does."""
    recognition = photo.get("recognition") or {}
    for c in recognition.get("candidates", []):
        if (
            c["kind"] == "landmark"
            and c["confidence"] >= LANDMARK_CONFIDENCE
            and c["locality"] == place["name"]
        ):
            return c["name"]
    return place["name"]


def make_project(report, cache, renders, *, project_id, title):
    """Build a project from a finished intake report.

    ``cache`` holds recognition answers by photo sha256 (for the visible sky);
    ``renders`` maps a photo id to ``(path, sha256, width, height)`` of the file
    the film renders.
    """
    photos = {p["id"]: p for p in report["photos"]}
    places = {p["id"]: p for p in report["places"]}
    visits = [
        v
        for v in (next(x for x in report["visits"] if x["id"] == i) for i in report["visit_order"])
    ]
    if not visits:
        raise ValueError("The intake report has no visits to film")
    applied, project_places, project_visits, assets, clips = [], {}, [], [], []
    previous = None
    seasons = []
    for visit in visits:
        place = places[visit["place_id"]]
        photo = photos[visit["representative_photo_id"]]
        path, digest, width, height = renders[photo["id"]]
        asset_id = photo["id"]
        if place["id"] not in project_places:
            project_places[place["id"]] = {
                "id": place["id"],
                "name": caption_name(place, photo),
                "country": place["country"],
                "longitude": place["longitude"],
                "latitude": place["latitude"],
            }
        if asset_id not in {a["id"] for a in assets}:
            assets.append(
                {
                    "id": asset_id,
                    "kind": "image",
                    "logical_name": f"{place['id']}-{visit['date']}.jpg",
                    "sha256": digest,
                    "width": width,
                    "height": height,
                    "source": {"kind": "user_collection", "reference": f"intake:{photo['sha256']}"},
                }
            )
        sky = (cache.get(photo["sha256"]) or {}).get("sky")
        observations = []
        if sky and sky["confidence"] >= SKY_CONFIDENCE:
            condition, basis = sky["condition"], "photo_model_inference"
            observations.append(
                {"condition": condition, "basis": "photo_model_inference", "note": sky["evidence"]}
            )
        else:
            condition, basis = DRAFT_CONDITION, "draft_default"
            applied.append(f"{visit['id']}: weather {DRAFT_CONDITION} (no confident sky reading)")
        season = season_of(visit["date"])
        profile, note = profile_for(condition, season)
        if note:
            applied.append(f"{visit['id']}: {note}")
        project_visits.append(
            {
                "id": visit["id"],
                "place_id": place["id"],
                "when": {"precision": "date", "value": visit["date"], "basis": "photo_exif"},
                "asset_ids": [asset_id],
                "weather_observations": observations,
            }
        )
        clips.append(
            {
                "id": "clip-" + visit["id"],
                "visit_id": visit["id"],
                "photo_asset_ids": [asset_id],
                "timing": {
                    "travel_seconds": travel_seconds(previous, place),
                    "settle_seconds": 0.5,
                    "photo_seconds": 2.6,
                    "exit_seconds": 0.4,
                    "gap_seconds": 0.1,
                },
                "weather": {
                    "profile_id": profile,
                    "precipitation": "snow" if condition == "snow" else "none",
                    "basis": basis,
                    "reference_asset_id": asset_id,
                },
            }
        )
        seasons.append((clips[-1]["id"], season))
        previous = place
    transitions = []
    for (_, before), (clip_id, after) in zip(seasons, seasons[1:]):
        if after != before:
            transitions.append(
                {
                    "from": before,
                    "to": after,
                    "start": {"clip_id": clip_id, "cue": "travel_start", "offset_seconds": 0},
                    "end": {"clip_id": clip_id, "cue": "arrival", "offset_seconds": 0},
                }
            )
    applied.append("timing: travel 1.5-3.2 s by distance, photo 2.6 s, settle 0.5 s")
    project = {
        "schema_version": "0.1",
        "id": project_id,
        "title": title,
        "style_id": "alps-relief-v1",
        "region": report["region"],
        "assets": assets,
        "places": list(project_places.values()),
        "visits": project_visits,
        "visit_order": [v["id"] for v in project_visits],
        "sequence": {
            "id": "photo-journey",
            "ordering": "itinerary",
            "opening": OPENING,
            "clips": clips,
            "closing": CLOSING,
            "weather_envelope": ENVELOPE,
            "season_track": {"initial": seasons[0][1], "transitions": transitions},
        },
        "render": RENDER,
    }
    return project, applied
