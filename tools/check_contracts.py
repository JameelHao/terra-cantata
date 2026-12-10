"""Check the design example against its schema and the independently saved V12 cues,
and the automation-standard examples against their contracts (docs/standards.md).

This is a design-data checker, not the application compiler or a renderer.
"""

import json
from fractions import Fraction
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from terra_cantata.standards import check_examples

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def seconds(value):
    return Fraction(str(value))


def keyed(items, label):
    result = {item["id"]: item for item in items}
    require(len(result) == len(items), f"Duplicate {label} IDs")
    return result


def main():
    schema = read(ROOT / "contracts/project.schema.json")
    project = read(ROOT / "examples/alps-six-stops/project.json")
    expected = read(ROOT / "examples/alps-six-stops/expected-cues.json")
    preset = read(ROOT / "presets/alps-relief.v1.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(project)
    require(project["style_id"] == preset["id"], "Style reference is unresolved")
    region = project["region"]
    require(
        region["west"] < region["east"] and region["south"] < region["north"],
        "v0.1 region must be a non-wrapping, non-empty geographic rectangle",
    )

    assets = keyed(project["assets"], "asset")
    places = keyed(project["places"], "place")
    visits = keyed(project["visits"], "visit")
    sequence = project["sequence"]
    clips = keyed(sequence["clips"], "clip")
    itinerary = project["visit_order"]
    require(len(set(itinerary)) == len(itinerary), "Duplicate Visit in visit_order")
    require(set(itinerary) == set(visits), "visit_order must cover the Visit records")
    for visit in visits.values():
        require(visit["place_id"] in places, f"Unknown place: {visit['id']}")
        require(set(visit["asset_ids"]) <= assets.keys(), f"Unknown Visit asset: {visit['id']}")

    fps = Fraction(project["render"]["fps"]["numerator"], project["render"]["fps"]["denominator"])
    cursor = sum((seconds(step["seconds"]) for step in sequence["opening"]), Fraction(0))
    resolved = {}
    visit_indices = []
    for clip in clips.values():
        require(clip["visit_id"] in visits, f"Unknown Visit: {clip['id']}")
        visit = visits[clip["visit_id"]]
        visit_indices.append(itinerary.index(visit["id"]))
        require(
            set(clip["photo_asset_ids"]) <= set(visit["asset_ids"]),
            "Photo is not assigned to this Visit",
        )
        require(
            clip["weather"]["reference_asset_id"] in visit["asset_ids"],
            "Weather reference is not a Visit asset",
        )
        require(
            clip["weather"]["profile_id"] in preset["weather_profiles"], "Unknown weather profile"
        )
        if clip["weather"]["basis"] == "user_confirmed":
            condition = {"snow": "snowfall", "rain": "rainfall"}.get(
                clip["weather"]["precipitation"]
            )
            if condition is None:
                condition = preset["weather_profiles"][clip["weather"]["profile_id"]].get(
                    "condition"
                )
            require(
                condition
                and any(
                    o["basis"] == "user_confirmed" and o["condition"] == condition
                    for o in visit["weather_observations"]
                ),
                "Missing confirmed weather evidence",
            )
        timing = clip["timing"]
        require(
            seconds(timing["photo_seconds"]) >= seconds(preset["photo"]["reveal_seconds"]),
            "Photo shorter than reveal",
        )
        cues = {"travel_start": cursor}
        for name, duration in [
            ("arrival", "travel_seconds"),
            ("photo_start", "settle_seconds"),
            ("photo_end", "photo_seconds"),
            ("photo_exit", "exit_seconds"),
        ]:
            cursor += seconds(timing[duration])
            cues[name] = cursor
        cursor += seconds(timing["gap_seconds"])
        cues["clip_end"] = cursor
        for name, anchor in sequence["weather_envelope"].items():
            cues["weather_" + name] = cues[anchor["cue"]] + seconds(anchor["offset_seconds"])
        require(
            cues["travel_start"]
            <= cues["weather_start"]
            <= cues["weather_full"]
            <= cues["weather_fade_start"]
            <= cues["weather_end"]
            <= cues["clip_end"],
            "Invalid weather envelope",
        )
        resolved[clip["id"]] = cues

    if sequence["ordering"] == "itinerary":
        require(visit_indices == sorted(visit_indices), "Film order conflicts with itinerary mode")
    closing_start = cursor
    cursor += sum((seconds(step["seconds"]) for step in sequence["closing"]), Fraction(0))
    frame_count = cursor * fps
    require(frame_count.denominator == 1, "Duration must produce an integral frame count")

    season = sequence["season_track"]["initial"]
    previous_end = Fraction(0)
    for transition in sequence["season_track"]["transitions"]:
        require(transition["from"] == season, "Discontinuous season track")
        bounds = []
        for edge in ("start", "end"):
            anchor = transition[edge]
            require(anchor["clip_id"] in resolved, "Unknown season anchor clip")
            bounds.append(
                resolved[anchor["clip_id"]][anchor["cue"]] + seconds(anchor["offset_seconds"])
            )
        require(
            previous_end <= bounds[0] < bounds[1] <= cursor, "Invalid/overlapping season transition"
        )
        previous_end, season = bounds[1], transition["to"]

    require(set(resolved) == set(expected["clips"]), "Baseline clip identities differ")
    for clip_id, values in expected["clips"].items():
        for cue, value in values.items():
            require(resolved[clip_id][cue] == seconds(value), f"Baseline mismatch: {clip_id}.{cue}")
    require(cursor == seconds(expected["duration_seconds"]), "Baseline duration differs")
    require(
        closing_start == seconds(expected["closing_start"]),
        "Baseline closing starts at a different time",
    )
    require(frame_count == expected["frame_count"], "Baseline frame count differs")
    print(
        json.dumps(
            {
                "status": "valid",
                "scope": "design-data validation only",
                "visits": len(visits),
                "clips": len(clips),
                "seconds": float(cursor),
                "frame_count": int(frame_count),
                "v12_cues_match": True,
                "automation_standards": check_examples(ROOT / "examples/standards"),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
