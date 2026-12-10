# Place and sky recognition by the driving agent

Terra Cantata runs no vision model of its own. When photos carry no GPS, or when the film needs to know the weather a photo shows, the intake tool asks the coding agent that drives the repository (Claude Code, Codex or a similar agent) to look at small previews and answer in a fixed JSON format. The tool then checks every answer against the offline gazetteer before using it.

## Flow

```sh
python tools/intake_photos.py PHOTOS --workspace .local/projects/<name> --recognizer-consent
```

1. The tool reads EXIF (time, offset, GPS, camera), splits the photos into segments, and places every segment with GPS on the nearest gazetteer locality.
2. Photos that still need eyes are listed in `<workspace>/intake/recognition/requests.json`, each with a 1024-pixel preview under `previews/` and a `tasks` list:
   - `["place", "sky"]` – at most three photos of each segment without GPS;
   - `["sky"]` – the representative photo of each visit, so the weather follows what the photo shows.
3. The tool exits with code **3** (`needs_recognition`).
4. **The agent** opens every preview, writes `answers.json` next to `requests.json`, and reruns the same command.
5. The tool validates and caches the answers by photo hash (`cache.json`), renames `answers.json` to `answers.absorbed.json`, finishes the intake report and writes `<workspace>/project.json` (exit code 0). It may ask again (exit 3) when a newly placed visit needs its sky.

`--recognizer-consent` is required because the previews are shown to the agent's hosted model. Use `--recognizer none` to keep the photos entirely local; segments without GPS then stay unplaced.

## What the agent writes

```json
{
  "model": "claude-opus-5-5",
  "prompt_version": "place-sky-v1",
  "answers": [
    {
      "photo_id": "photo-3f2a9c41d0be",
      "candidates": [
        {
          "name": "Neuschwanstein",
          "locality": "Schwangau",
          "country": "DE",
          "longitude": 10.7498,
          "latitude": 47.5576,
          "confidence": 0.95,
          "kind": "landmark",
          "evidence": "White castle with slender towers on a crag above a forested gorge."
        }
      ],
      "sky": {"condition": "snow", "confidence": 0.9, "evidence": "Snow falling in front of the towers."}
    }
  ]
}
```

- Answer every request. For a `["sky"]` request give `"candidates": []`.
- `name` is what is shown (a landmark, lake or town), as people would caption it. `locality` is the town or village it belongs to, spelled as on a map. Coordinates are those of the shown place.
- `kind`: `landmark` (a specific named building or monument), `townscape` (streets or a skyline) or `landscape` (lakes, mountains, valleys).
- `confidence` is honest: 0.85 or more only when you would bet on it. Give no candidate rather than a guess; the context in the request (date, places already identified that day) only helps choose between look-alikes.
- `sky.condition` is one of `sunny`, `partly_cloudy`, `overcast`, `rain`, `snow`; use `null` for `sky` when no sky or weather is visible.

## How answers are used

- A candidate is kept only if a gazetteer locality with its `locality` (or `name`) lies within 25 km of its coordinates; otherwise it is discarded as inconsistent.
- A `landmark` at confidence ≥ 0.85 places the segment (`visual_landmark`); otherwise the summed confidences vote (`visual_vote`, needs review).
- A landmark recognized on the representative photo names the stop in the film (Neuschwanstein rather than Hohenschwangau).
- A sky reading at confidence ≥ 0.8 sets the visit's weather (`photo_model_inference`); otherwise the draft uses partly cloudy and says so in `defaults_applied`.

The gazetteer is GeoNames populated places inside the Alps terrain coverage (`data/alps/gazetteer/`), so places outside it cannot be filmed yet.
