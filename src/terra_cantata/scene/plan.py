"""Compile scene timing and locations from the same editable travel project."""

import copy
from fractions import Fraction
from math import ceil

from terra_cantata.atmosphere.seasons import evaluate_season
from terra_cantata.geography.regions import auto_focus_regions, check_regions


def compile_scene(project, preset):
    places = {p["id"]: p for p in project["places"]}
    visits = {v["id"]: v for v in project["visits"]}
    sequence = project["sequence"]
    cursor = sum((Fraction(str(p["seconds"])) for p in sequence["opening"]), Fraction())
    stops, cues = [], {}
    for clip in sequence["clips"]:
        place = places[visits[clip["visit_id"]]["place_id"]]
        timing = {"travel_start": float(cursor)}
        for cue, duration in [
            ("arrival", "travel_seconds"),
            ("photo_start", "settle_seconds"),
            ("photo_end", "photo_seconds"),
            ("photo_exit", "exit_seconds"),
            ("clip_end", "gap_seconds"),
        ]:
            span = Fraction(str(clip["timing"][duration]))
            if span < 0:
                raise ValueError("Negative scene duration")
            cursor += span
            timing[cue] = float(cursor)
        if timing["arrival"] <= timing["travel_start"]:
            raise ValueError("Travel must have a positive interval")
        cues[clip["id"]] = timing
        stops.append(
            {
                "id": place["id"],
                "clip_id": clip["id"],
                "name": place["name"],
                "lon": place["longitude"],
                "lat": place["latitude"],
                **timing,
            }
        )
    if not stops:
        raise ValueError("A scene needs at least one stop")
    closing = float(cursor)
    cursor += sum((Fraction(str(p["seconds"])) for p in sequence["closing"]), Fraction())
    seasons = copy.deepcopy(sequence["season_track"])
    for change in seasons["transitions"]:
        for boundary in ("start", "end"):
            anchor = change[boundary]
            change[boundary] = cues[anchor["clip_id"]][anchor["cue"]] + anchor["offset_seconds"]
    evaluate_season(seasons, float(cursor))
    coverage = preset["coverage"]
    world = project.get("world", {})
    regions = world.get("focus_regions") or auto_focus_regions(stops, coverage)
    focus = []
    for region in regions:
        members = [i for i, s in enumerate(stops) if s["id"] in region["place_ids"]]
        if members:
            focus.append({**region, "stops": members})
    check_regions(focus, stops, coverage)
    fps = Fraction(project["render"]["fps"]["numerator"], project["render"]["fps"]["denominator"])
    if fps <= 0:
        raise ValueError("Frame rate must be positive")
    # Coverage is a property of the prepared terrain, not of this scene.
    base = {k: v for k, v in copy.deepcopy(preset).items() if k != "coverage"}
    return {
        **base,
        "title": project["title"],
        "stops": stops,
        "focus_regions": focus,
        "season_track": seasons,
        "fps": fps.numerator if fps.denominator == 1 else float(fps),
        "frame_count": ceil(cursor * fps),
        "duration_seconds": float(cursor),
        "opening": sequence["opening"],
        "closing_start": closing,
        "closing": sequence["closing"],
        "resolution": [project["render"]["resolution"][k] for k in ("width", "height")],
    }


def prepared_cache(project):
    """Data-root folder holding this itinerary's focus meshes and routes."""
    return project.get("world", {}).get("prepared_cache") or f"assets/itineraries/{project['id']}"
