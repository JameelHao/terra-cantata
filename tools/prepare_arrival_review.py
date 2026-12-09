"""Prepare an actual route excerpt with destination-triggered clouds and dates."""

import argparse
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from design_date_studies import ROOT, photo_date, read, sha256

from terra_cantata.weather.arrival import ArrivalWeatherCue


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/cloud-arrival-v2")
    parser.add_argument("--preset", type=Path, default=ROOT / "presets/cloud-arrival.v2.json")
    parser.add_argument("--clip-id", default="clip-neuschwanstein")
    parser.add_argument("--source-start", type=float, default=19.5)
    parser.add_argument(
        "--base-version", choices=("production-v12", "production-v11-2"), default="production-v12"
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bindings = read(ROOT / ".local/asset-bindings.json")
    project = read(ROOT / "examples/alps-six-stops/project.json")
    baseline = read(ROOT / "examples/alps-six-stops/expected-cues.json")
    weather = read(args.preset)
    from design_date_studies import compile_wheel

    stops = compile_wheel(project, read(ROOT / "presets/combination-wheel.v2.json")).stops
    clips = project["sequence"]["clips"]
    index = next(i for i, c in enumerate(clips) if c["id"] == args.clip_id)
    if index == 0:
        raise ValueError("This review needs a preceding stop for the calendar")
    cue = ArrivalWeatherCue.from_clip(
        stops[index].place_id, baseline["clips"][args.clip_id], weather
    )
    # Preserve every original world frame, including the complete geographic flight.
    source_start, source_end = args.source_start, float(cue.departure)
    spec = read(ROOT / "artifacts/almanac-motion-v1/spec.json")
    assets = {a["id"]: a for a in project["assets"]}
    cues = []
    settled_at = float(
        cue.arrival - Fraction(str(source_start)) + Fraction(str(spec["turn_seconds"]))
    )
    for stop_index, settled in ((index - 1, 0), (index, settled_at)):
        asset_id = clips[stop_index]["photo_asset_ids"][0]
        source = Path(bindings["assets"][asset_id])
        capture = photo_date(source)
        if sha256(source) != assets[asset_id]["sha256"] or not capture["date"]:
            raise ValueError("Photo or its recorded date changed")
        cues.append(
            {
                "asset_id": asset_id,
                "date": capture["date"],
                "settled_at": settled,
                "photo_sha256": sha256(source),
                "capture": capture,
            }
        )
    spec.update(
        kind="Arrival date rotation over uninterrupted V12 camera travel",
        duration=source_end - source_start,
        frame_count=round((source_end - source_start) * spec["fps"]),
        cues=cues,
    )
    spec.pop("unique_date_states", None)
    from terra_cantata.presentation.timeline.date_wheel import plan_from_spec

    plan_from_spec(spec)
    review = {
        "source_start": source_start,
        "source_end": source_end,
        "fps": 24,
        "destination_clip_id": args.clip_id,
        "destination_place_id": cue.place_id,
        "base_manifest": str(
            Path(bindings["legacy_root"])
            / "renders"
            / args.base_version
            / "base-render-status.json"
        ),
        "cue": {
            key: value if isinstance(value, str) else float(value)
            for key, value in asdict(cue).items()
        },
        "cloud_preset": str(args.preset.resolve()),
        "date_spec": str(args.out.resolve() / "date-spec.json"),
        "world_policy": "One original source frame per output frame; no retime, freeze, or place crossfade",
    }
    import json

    for name, value in (("date-spec.json", spec), ("review-spec.json", review)):
        (args.out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(review, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
