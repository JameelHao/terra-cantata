"""Build the revised three-place review with one sequential Blender worker."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.history import require_render_weather


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--journey", type=Path, default=ROOT / "artifacts/world-rebuilt-integration-check/spec.json"
    )
    p.add_argument(
        "--weather-inputs", type=Path, default=ROOT / "examples/alps-six-stops/weather-inputs.json"
    )
    p.add_argument("--weather-output", type=Path, default=ROOT / "artifacts/weather-history-v1")
    p.add_argument("--output", type=Path, default=ROOT / "artifacts/three-cities-v2")
    p.add_argument(
        "--fetch-weather",
        action="store_true",
        help="Fetch missing historical model responses before preparation",
    )
    p.add_argument(
        "--prepare-only",
        action="store_true",
        help="Write the resolved spec without starting Blender",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without writing files or starting Blender",
    )
    args = p.parse_args()
    output = args.output.resolve()
    weather = args.weather_output.resolve()
    source = json.loads(args.journey.read_text())
    spec = output / "spec.json"
    evidence = weather / "evidence.json"
    prepare_history = [
        sys.executable,
        str(ROOT / "tools/prepare_weather_history.py"),
        "--inputs",
        str(args.weather_inputs.resolve()),
        "--output",
        str(weather),
    ]
    if args.fetch_weather:
        prepare_history.append("--fetch")
    commands = [
        prepare_history,
        [
            sys.executable,
            str(ROOT / "tools/prepare_journey_preview.py"),
            "--journey",
            str(args.journey.resolve()),
            "--output",
            str(output),
            "--weather-evidence",
            str(evidence),
        ],
        [
            "blender",
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(ROOT / "tools/render_weather_content.py"),
            "--",
            "--spec",
            str(output / "content-spec.json"),
        ],
        [
            "blender",
            "--background",
            "--factory-startup",
            source["source_blend"],
            "--python-exit-code",
            "1",
            "--python",
            str(ROOT / "tools/render_journey_preview.py"),
            "--",
            "--spec",
            str(spec),
        ],
        [sys.executable, str(ROOT / "tools/assemble_journey_preview.py"), "--spec", str(spec)],
    ]
    if args.dry_run:
        print(
            json.dumps(
                {
                    "commands": commands,
                    "worker_count": 1,
                    "duration_seconds": 24,
                    "minimum_clear_photo_seconds": 3,
                },
                indent=2,
            )
        )
        return
    subprocess.run(commands[0], cwd=ROOT, check=True)
    try:
        require_render_weather(
            json.loads(evidence.read_text()), [v["anchor"] for v in source["visits"][:3]]
        )
    except ValueError as exc:
        p.error(
            str(exc)
            + "; record the available observations or photographic inference before rendering"
        )
    subprocess.run(commands[1], cwd=ROOT, check=True)
    if args.prepare_only:
        return
    for command in commands[2:]:
        subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
