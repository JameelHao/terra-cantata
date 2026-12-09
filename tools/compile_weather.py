"""Compile the modular weather contract without photos, Blender or FFmpeg."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.library import WeatherLibrary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", type=Path, default=ROOT / "presets/weather-library.v1.json")
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--at", default="0")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    library = WeatherLibrary(json.loads(args.library.read_text()))
    plan = library.compile(args.source, args.target, at=args.at, seed=args.seed)
    samples = sorted(
        {
            plan.start,
            plan.start + plan.lead_end / 2,
            plan.start + plan.lead_end,
            plan.start + plan.content_open,
            plan.start + plan.duration,
            plan.start + plan.duration + 5,
        }
    )
    report = {
        "kind": "weather_control_plan_not_rendered_video",
        "plan": asdict(plan),
        "samples": [
            {"time": float(time), "frame": asdict(plan.evaluate(time))} for time in samples
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n")
    print(
        json.dumps(
            {
                "plan": str(args.out.resolve()),
                "recipe": plan.recipe_id,
                "fingerprint": plan.fingerprint,
                "persistent_components": len(plan.tracks),
                "transition_components": len(plan.pulses),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
