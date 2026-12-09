"""Prepare a three-place review with explicit pacing and resolved weather evidence."""

import argparse
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.geography.assets import digest
from terra_cantata.scene.preview import PreviewTimeline, three_stop_cut
from terra_cantata.weather.history import require_render_weather
from terra_cantata.weather.library import WeatherLibrary
from terra_cantata.weather.sequence import compile_journey


def read(p):
    return json.loads(Path(p).read_text())


def write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--journey", type=Path, default=ROOT / "artifacts/world-rebuilt-integration-check/spec.json"
    )
    p.add_argument("--output", type=Path, default=ROOT / "artifacts/three-cities-v2")
    p.add_argument("--timing", choices=("review", "compact"), default="review")
    p.add_argument(
        "--weather-evidence", type=Path, default=ROOT / "artifacts/weather-history-v1/evidence.json"
    )
    a = p.parse_args()
    out = a.output.resolve()
    source = read(a.journey)
    if digest(source["source_blend"]) != source["source_blend_sha256"]:
        raise ValueError("Built world changed")
    if not a.weather_evidence.exists():
        raise ValueError(
            "Prepare historical weather evidence with tools/prepare_weather_history.py first"
        )
    evidence = read(a.weather_evidence)
    for key in ("inputs", "project"):
        if digest(evidence[key]) != evidence[key + "_sha256"]:
            raise ValueError("Weather " + key + " changed; prepare evidence again")
    place_ids = [visit["anchor"] for visit in source["visits"][:3]]
    conditions = require_render_weather(evidence, place_ids)
    date = copy.deepcopy(read(source["date_spec"]))
    for i, key in enumerate(place_ids):
        record = evidence["places"][key]
        if record["photo_sha256"] != date["cues"][i]["photo_sha256"]:
            raise ValueError("Weather evidence belongs to a different photograph")
        for item in record["source_records"]:
            if digest(item["output"]) != item["sha256"]:
                raise ValueError("Historical weather response changed")
        if source["stops"][i]["weather"] != conditions[key]:
            source["stops"][i]["cloud_motion"] = (
                "part" if conditions[key] in ("sunny", "partly_cloudy") else "gather"
            )
        source["stops"][i]["weather"] = conditions[key]
        if record["capture_instant"]:
            date["cues"][i]["date"] = record["capture_instant"]["local"][:10]
            date["cues"][i]["capture_instant"] = record["capture_instant"]
    source["weather_evidence"] = {
        "path": str(a.weather_evidence.resolve()),
        "sha256": digest(a.weather_evidence),
    }
    source["weather_basis"] = {
        key: {"condition": conditions[key], "basis": evidence["places"][key]["basis"]}
        for key in place_ids
    }
    library = WeatherLibrary(read(source["library"]))
    journey = compile_journey(
        read(source["baseline"]),
        source["stops"],
        library,
        fps=source["fps"],
        cloud_choreography=True,
    )
    segments = three_stop_cut(journey, profile=a.timing)
    timeline = PreviewTimeline(segments)
    duration = float(timeline.duration)
    fps = 24
    frame_count = int(timeline.duration * fps)
    for i, visit in enumerate(journey.visits[:3]):
        source["visits"][i]["weather"] = visit.weather
        source["visits"][i]["recipe"] = visit.plan.recipe_id
    # Photo cards are rendered beside their spec. Copy the source specs byte for
    # byte into this output, so cards render here (with unchanged fingerprints)
    # instead of inside the source journey's artifacts.
    for visit in source["visits"][:3]:
        source_card = Path(visit["card_spec"])
        local_card = out / "cards" / source_card.parent.name / source_card.name
        local_card.parent.mkdir(parents=True, exist_ok=True)
        local_card.write_bytes(source_card.read_bytes())
        visit["card_spec"] = str(local_card)
    journey_path = out / "journey.json"
    write(journey_path, source)
    date.update(
        duration=duration,
        frame_count=frame_count,
        fps=fps,
        kind="Three-stop preview; timezone-aware dates with recorded inference provenance and independent digit drums",
    )
    date["cues"] = date["cues"][:3]
    for i, cue in enumerate(date["cues"]):
        cue["settled_at"] = (
            0
            if i == 0
            else float(timeline.output_time(journey.visits[i].arrival)) + date["turn_seconds"]
        )
    date_path = out / "date/spec.json"
    write(date_path, date)
    content = {"date_spec": str(date_path), "visits": source["visits"][:3]}
    write(out / "content-spec.json", content)
    spec = {
        "version": 2,
        "duration": duration,
        "fps": fps,
        "frame_count": frame_count,
        "resolution": [1920, 1080],
        "samples": 16,
        "weather_resolution": [960, 540],
        "weather_samples": 16,
        "journey_spec": str(journey_path),
        "journey_sha256": digest(journey_path),
        "source_blend": source["source_blend"],
        "source_blend_sha256": source["source_blend_sha256"],
        "date_spec": str(date_path),
        "date_spec_sha256": digest(date_path),
        "content_spec": str(out / "content-spec.json"),
        "segments": segments,
        "places": [v.place for v in journey.visits[:3]],
        "timing_profile": a.timing,
        "minimum_clear_photo_frames": 72 if a.timing == "review" else 0,
        "weather_evidence": source["weather_evidence"],
        "ground_weather_lighting": True,
        "video_name": f"terra-cantata-three-cities-{duration:g}s-1080p.mp4",
        "policy": "Fresh Cycles world and native weather; reviewed evidence and three unobscured photo seconds per stop in review timing. No full-film render is implied.",
    }
    write(out / "spec.json", spec)
    print(
        json.dumps(
            {
                "spec": str(out / "spec.json"),
                "seconds": duration,
                "frames": frame_count,
                "places": spec["places"],
            }
        )
    )


if __name__ == "__main__":
    main()
