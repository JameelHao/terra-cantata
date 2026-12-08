# Arrival clouds and photographs

Preserve geographic travel, the terrain-following trail and arrival flags. **Reach the destination first, then introduce its cloud curtain and reveal its photograph and weather.** Clouds do not switch geographic locations.

The Almanac typography and independent date rotation were selected before this study. An early six-second version switched static location backgrounds and lost the flight; that ordering was rejected. It remains a visual experiment only.

## Historical eight-second correction

The corrected segment uses V12 seconds 19.5–27.5, all 192 source frames 469–660 in sequence at their original speed. It includes the complete Hallstatt → Neuschwanstein flight, route and flag animation.

| Preview time | Source time | Action |
| --- | --- | --- |
| 0–1.9 s | 19.5–21.4 s | Hallstatt photo exits; date stays 2026 / 01 / 25 |
| 2–4.5 s | 21.5–24 s | Fly to Neuschwanstein with no foreground curtain or photo obscuring travel |
| 4.5–5.25 s | 24–24.75 s | Arrive, raise the flag, reveal the place and turn the date toward 2026 / 02 / 01 |
| From 5.25 s | From 24.75 s | Left/right volume banks enter after a 0.75-second arrival delay |
| About 5.98–6.25 s | 25.48–25.75 s | Reveal the destination photo while the map stays at Neuschwanstein |
| About 7.03–8 s | 26.53–27.5 s | Main clouds clear; fine snow remains |

The date settles around preview time 5.3 seconds with 2026 unchanged. German snowfall is user-confirmed. The cloud passage was shortened to about two seconds to fit the hold.

## Modules

| File | Responsibility |
| --- | --- |
| `weather/arrival.py` | Bind `place.arrived` and validate arrival, clouds, content and departure; no map-camera control |
| `weather/cloud_passage.py` | Seek-safe cloud motion and snow intensity |
| `adapters/blender/cloud_passage.py` | Three cloud depths, light, camera and native flakes |
| `presets/cloud-arrival.v2.json` | Arrival delay, reveal timing, cloud speed and snow evidence |
| `tools/prepare_arrival_review.py` | Original shot timing, EXIF dates and segment specs |
| `tools/render_cloud_passage.py` | Sequential, fingerprinted and resumable native passes |
| `tools/render_almanac_motion.py` | Distinct date states; unchanged year digits stay still |
| `tools/assemble_cloud_passage.py` | Original world frames plus transparent presentation and weather; complete-flight checks |

`Studies.almanac_layers()` produces transparent presentation with no world background, so a photo reveal cannot replace the map. The historical layout matched the selected Almanac pixel-for-pixel. Current regeneration uses English copy. `cloud-passage.v1.json` remains a historical appearance study.

## Run

Bind local assets, V12 world frames and Almanac digit assets. Prepare digits with `python3 tools/prepare_almanac_motion.py` when required, then run sequentially:

```sh
python3 tools/prepare_arrival_review.py
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset presets/cloud-arrival.v2.json --out artifacts/cloud-arrival-v2/weather
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/cloud-arrival-v2/date-spec.json
python3 tools/assemble_cloud_passage.py
python3 -m unittest discover -s tests -q
```

The historical pass combines cached Cycles terrain with EEVEE volume light and snow at native 1280 × 720. Map, text and final output are 2560 × 1440 at 24 fps. New cloud shadows on the terrain were not recomputed.

Output: `artifacts/cloud-arrival-v2/alps-arrival-cloud-8s-1440p.mp4`. Its JSON audit records source-world frames and hashes, weather frames, photo opacity, dates, versions, decoding and black-frame checks.

Historical playback: <http://localhost:3002/api/projects/alps-loop/preview/assets/alps-arrival-cloud-8s-1440p.mp4>.

Historical validation passed 35 tests, preserved all 60 inter-place flight frames without foreground weather/photos, kept year pixels unchanged and decoded all 192 frames without black intervals. Encoded travel, flag, cloud and photo samples were inspected. This eight-second study did not replace the original 44-second film; the complete host now uses the same arrival-first principle.
