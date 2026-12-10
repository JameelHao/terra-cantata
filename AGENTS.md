# Notes for coding agents

## Making a film from someone's photos

Follow [docs/agent-runbook.md](docs/agent-runbook.md) step by step. It covers the preflight check, photo intake (where you look at previews and answer as [docs/agent-recognition.md](docs/agent-recognition.md) specifies), the review with the person, geography, the hours-long render, and verification. In short:

```sh
.venv/bin/python tools/check_setup.py                       # fix what it reports
.venv/bin/python tools/intake_photos.py PHOTOS --workspace .local/projects/<name> --recognizer-consent
# exit 3: answer intake/recognition/requests.json in answers.json, rerun until exit 0
# review stops, dates and weather with the person; edit project.json
.venv/bin/python tools/prepare_world_data.py --project .local/projects/<name>/project.json --rebuild --download
.venv/bin/python tools/build_weather_film.py --project .local/projects/<name>/project.json > artifacts/<name>.log 2>&1
# verify artifacts/<name>/film/verification-journey.json says "passed"
```

## Privacy

Photos, previews, workspaces under `.local/` and everything in `artifacts/` are private: never commit or upload them. Pass `--recognizer-consent` only when the photos' owner agreed that previews may be shown to your model, and `--fetch-roads` only when they agreed to send stop coordinates to OSRM. Only public geography, weather responses, cloud sprites, code and documentation are committed.

## Working on the code

```sh
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python tools/check_contracts.py
```

Nothing may be specific to one itinerary: places, regions, routes, captions and checks are derived from the project. Changes to world-building code invalidate rendered world caches (hours to rebuild), so mention that cost when proposing them.
