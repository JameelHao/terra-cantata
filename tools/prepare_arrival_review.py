"""Prepare an actual route excerpt with destination-triggered clouds and dates."""
import argparse
from dataclasses import asdict
from pathlib import Path

from design_date_studies import ROOT, read, sha256, photo_date
from terra_cantata.weather.arrival import ArrivalWeatherCue


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/cloud-arrival-v2")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bindings = read(ROOT / ".local/asset-bindings.json")
    project = read(ROOT / "examples/alps-six-stops/project.json")
    baseline = read(ROOT / "examples/alps-six-stops/expected-cues.json")
    weather = read(ROOT / "presets/cloud-arrival.v2.json")
    cue = ArrivalWeatherCue.from_clip("neuschwanstein", baseline["clips"]["clip-neuschwanstein"], weather)
    # Preserve every original world frame, including the entire 21.5–24s flight.
    source_start, source_end = 19.5, 27.5
    spec = read(ROOT / "artifacts/almanac-motion-v1/spec.json")
    previous = {c["asset_id"]: c for c in spec["cues"]}
    assets = {a["id"]: a for a in project["assets"]}
    cues = []
    for asset_id, settled in (("photo-hallstatt", 0), ("photo-neuschwanstein", float(cue.arrival) - source_start + spec["turn_seconds"])):
        source = Path(bindings["assets"][asset_id])
        capture = photo_date(source)
        if sha256(source) != assets[asset_id]["sha256"] or capture["date"] != previous[asset_id]["date"]:
            raise ValueError("Photo or its recorded date changed")
        cues.append({"asset_id": asset_id, "date": capture["date"], "settled_at": settled,
                     "photo_sha256": sha256(source), "capture": capture})
    spec.update(kind="Arrival date rotation over uninterrupted V12 camera travel", duration=source_end - source_start,
                frame_count=round((source_end - source_start) * spec["fps"]), cues=cues)
    spec.pop("unique_date_states", None)
    from terra_cantata.presentation.timeline.date_wheel import plan_from_spec
    plan_from_spec(spec)
    review = {"source_start": source_start, "source_end": source_end, "fps": 24,
              "base_manifest": str(Path(bindings["legacy_root"]) / "renders/production-v12/base-render-status.json"),
              "cue": {key: value if isinstance(value, str) else float(value) for key, value in asdict(cue).items()},
              "cloud_preset": str(ROOT / "presets/cloud-arrival.v2.json"),
              "date_spec": str(args.out.resolve() / "date-spec.json"),
              "world_policy": "One original source frame per output frame; no retime, freeze, or place crossfade"}
    import json
    for name, value in (("date-spec.json", spec), ("review-spec.json", review)):
        (args.out / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(review, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
