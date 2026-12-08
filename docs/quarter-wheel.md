# Independent date drums

The legacy quarter display uses independent year and quarter drums. **During `2026 Q1 → Q2`, all four year digits remain completely still.** The earlier whole-row scroll is retained only as a historical reference. Current output uses English captions and the original English film title.

## Behavior

- `2025 Q4 → 2026 Q1` moves only year digit 5→6 and quarter 4→1. Carries across 9→0 stay continuous.
- A change of place within the same quarter leaves every digit still. Editorial revisits can run backwards.
- Unknown dates display `Date pending`; they never borrow an adjacent date.
- Rolling uses at most 0.72 seconds of travel and settles at arrival. Counts and place captions update only after arrival.
- The fixed Q label does not rotate. A compact dark reading window, warm digits, curved compression and edge masking define the historical v2 style.
- Place, country and season appear below the date; the caption region collapses after departure.
- Season labels follow the project season track. Quarter dates do not infer actual weather.

The current photo-date presentation is documented in the [Almanac study](../design/date-design-v3/MOTION.md). The quarter wheel remains a compatibility and behavior reference.

## Modules

| Path | Responsibility |
| --- | --- |
| `presentation/timeline/quarter_wheel.py` | Rational time, chapters, arrivals and independent drum state |
| `presentation/captions/place.py` | English place, country and season text |
| `adapters/blender/combination_wheel.py` | Curved drums, reading mask, collapsing panel and baking |
| `adapters/preview/combination_wheel.py` | CPU preview using the same state and theme |
| `presets/combination-wheel.v2.json` | Layout, type sizes, colors and motion |
| `tools/preview_combination_wheel.py` | Preview over the specific historical V1 cache |
| `tools/render_quarter_wheel.py` | Native adapter selection and scene/pass generation |
| `tools/assemble_quarter_wheel.py` | MP4 composition, format and decode checks |
| `tools/check_combination_scene.py` | Baked-scene checks for stationary digits, carries, seeking and hidden captions |

Old adapters and `presets/quarter-wheel.v1.json` remain available. Each render directory records input, font and code fingerprints. Evaluation is independent at any time or frame; public frames start at zero, Blender frames at one.

## Local preview

Bind `serif` and `sans` in the ignored `.local/presentation-fonts.json`, following `examples/local-fonts.example.json`. Optional `digits` defaults to `sans`. A CJK font is no longer required by the English presentation. Font collections can choose an unexpected first face; use a standalone Regular font when needed.

```sh
python3 -m pip install -r requirements-design.txt -r requirements-preview.txt
python3 tools/check_contracts.py
python3 -m unittest discover -s tests -v
```

The original behavior suite included 15 state checks and four optional pixel checks. Pixel checks explicitly skip when Pillow or local fonts are unavailable. Historical tests verified that year pixels stay identical during Q1→Q2, only changed digits turn at a year boundary, random seeking is deterministic, and the unused caption region collapses.

The following CPU preview reuses the reviewed V1 cache and exports seconds 25–35:

```sh
python3 tools/preview_combination_wheel.py \
  --project examples/alps-six-stops/project.json \
  --theme presets/combination-wheel.v2.json \
  --fonts .local/presentation-fonts.json \
  --cached-overlay-manifest artifacts/quarter-wheel-v1/overlay-719d5c78cc97/manifest.json \
  --out artifacts/combination-wheel-v2 --start 25 --end 35
```

Read the actual manifest from `latest.json`, then assemble:

```sh
python3 tools/assemble_quarter_wheel.py \
  --manifest artifacts/combination-wheel-v2/cpu-preview-<fingerprint>/manifest.json \
  --output artifacts/combination-wheel-v2/alps-lock-v2-10s-1440p-preview.mp4 \
  --start 25 --end 35
```

This compatibility preview clears only the old HUD rectangle `(24,24)-(868,424)` before adding the new layer. Pixels outside that rectangle remain from the historical overlay, so this shortcut can retain old captions and is not the English final-film path. The complete film pipeline builds fresh English presentation artwork. World frames are reused unchanged.

## Native scene checks

In a runtime that supports local Blender graphics access:

```sh
blender -b ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --python-exit-code 1 --python tools/render_quarter_wheel.py -- \
  --project examples/alps-six-stops/project.json \
  --theme presets/combination-wheel.v2.json \
  --fonts .local/presentation-fonts.json \
  --source-overlay ~/movie/alps-3d/alps-production-v12-overlay.blend \
  --source-config ~/movie/alps-3d/assets/production-v12.json \
  --base-status ~/movie/alps-3d/renders/production-v12/base-render-status.json \
  --out artifacts/combination-wheel-v2 --proof-frames 304,313,608,724,776,1045
```

After inspecting the proofs, replace `--proof-frames ...` with `--start 25 --end 35` for a segment, or omit the range for the 44-second baseline. Run one Blender process at a time.

```sh
blender -b artifacts/combination-wheel-v2/overlay-<fingerprint>/quarter-wheel.blend \
  --python-exit-code 1 --python tools/check_combination_scene.py
```

Historical runs found that direct Blender invocation worked while shell redirection could place execution in a restricted environment where Metal initialization failed. Treat this as an observed environment distinction, not a confirmed Blender root cause.

## Compatibility limits

The legacy adapter verifies the original six-stop content, photo hashes, cues, frame rate and size before reusing world frames. It preserves photo geometry/motion, map anchors, foreground snow and closing flags, and removes the old HUD and photo subtitle objects only in a derived scene. Original V12 files remain unchanged.

Native proofs were rendered and checked for smooth transparency and complete hiding of invisible digits and captions. CPU previews support quick design review; native layers support the film. Verify output dimensions, frame rate, frame count and full decoding, then inspect the actual movement. Generalized itinerary compilation, photo templates and editor UI remain separate work.
