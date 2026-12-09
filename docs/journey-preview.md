# Three-place preview

The current review workflow prepares a 24-second, 1920 × 1080, 24 fps journey through Como, Salzburg and Hallstatt. Each photograph receives three consecutive seconds at full visibility with no foreground cloud curtain. Geographic flights last 2.5 and 2 seconds. The prior ten-second movie is retained as a rejected historical study.

The local entrance, clear photo hold and exit are retimed independently. There is no full-film speed multiplier. Route trails, arrival flags, native terrain clouds, layered 2D weather and independent date drums remain in the composition.

| Output time | Action |
| --- | --- |
| 0–0.50 s | Final approach to Como |
| 0.50–6.83 s | Como; clear photograph from 2.83–5.83 s |
| 6.83–9.33 s | Geographic flight to Salzburg |
| 9.33–15.67 s | Salzburg; clear photograph from 11.67–14.67 s |
| 15.67–17.67 s | Geographic flight to Hallstatt |
| 17.67–24.00 s | Hallstatt; clear photograph from 20.00–23.00 s |

All boundaries are exact frame boundaries internally; table values are rounded. The three clean photo intervals contain 72 frames each. The displayed dates use destination-local capture dates using the documented camera-timezone hypothesis or EXIF offset, and otherwise retain the original camera calendar dates.

## Weather inputs

The workflow consumes [historical weather evidence](historical-weather.md). User confirmations and exclusions live in `examples/alps-six-stops/weather-inputs.json`. The current facts are:

- Como and Salzburg are user-confirmed overcast.
- Hallstatt uses a sunlit rendering profile inferred from the photograph and nearby station sunshine; exact cloud fraction is unknown.
- The photographs have no EXIF timezone offset. Asia/Shanghai is the documented working hypothesis, supported by daylight in all six reviewed photographs; it remains labeled as an inference.

`tools/prepare_weather_history.py` validates photo hashes, normalizes capture time with its explicit or inferred timezone provenance, verifies cached API responses, and writes a frozen evidence manifest. Compatible supported model estimates can be used automatically; they remain labeled as estimates. They never override a user confirmation or exclusion. Unknown capture time disables hourly selection; it does not invalidate a separately confirmed weather observation.

An unresolved destination stops preparation before Blender starts. Documented photographic inferences are accepted without requiring another user confirmation. The Hallstatt inference is checked against quality-controlled sunshine in the containing hour at Bad Goisern, 6.67 km away. Provider values and conflicts remain visible in the evidence.

## Run

First build the repository world and prepare a journey source specification following [world building](world-building.md). The local source is `artifacts/world-rebuilt-integration-check/spec.json`; this preview renders its own world frames, so that source's incomplete base cache is sufficient.

The reviewed input file now supports the complete build:

```sh
python3 tools/build_journey_preview.py
```

The wrapper runs evidence preparation, preview preparation, date/photo passes, one native world/weather Blender worker, and MP4 assembly sequentially. `--prepare-only` writes the spec without starting Blender. `--dry-run` lists commands without writing files. `--fetch-weather` fetches missing Open-Meteo responses; otherwise only verified offline caches are used. No network requests occur during rendering.

This workflow has been verified with the prepared local assets and caches. A fresh clone still needs the journey source specification, photograph/font bindings and cloud assets described above. GeoSphere station responses and station metadata must currently be supplied in the verified cache manifest; `--fetch-weather` does not download them. Automatic station acquisition and a complete build from a fresh checkout remain follow-up work. The historical-weather selection and shared light controls currently apply to this three-place preview; the full six-place film has not yet adopted them.

The individual steps remain available:

```sh
python3 tools/prepare_weather_history.py
python3 tools/prepare_journey_preview.py
blender --background --factory-startup --python-exit-code 1 \
  --python tools/render_weather_content.py -- \
  --spec artifacts/three-cities-v2/content-spec.json
blender --background --factory-startup artifacts/world-rebuilt-v1/world.blend \
  --python-exit-code 1 --python tools/render_journey_preview.py -- \
  --spec artifacts/three-cities-v2/spec.json
python3 tools/assemble_journey_preview.py \
  --spec artifacts/three-cities-v2/spec.json
```

The native renderer accepts selected zero-based proof frames through `--frames`; the compositor accepts `--proof-frames`. Omit those arguments to produce all 576 frames. The old compact timing remains available as `--timing compact` for timing comparisons, while newly prepared specs still require valid weather evidence.

## Lighting, caching and checks

The world and transparent native clouds receive the same per-frame light controls. Light changes begin after arrival and the 2D lead; the light from the previous destination remains during flight. The renderer samples the saved seasonal key-light animation, temporarily detaches its action so Blender cannot overwrite the weather values during rendering, then restores it before sampling the next frame. This changes the actual Cycles terrain illumination, not just a screen tint.

During stable terrain holds, geometry reuse retains camera and flag animation. LOD transitions and live route geometry use cold rendering. No changes are saved to the source Blender file. `--cold` disables the geometry optimization.

Assembly checks duration, dimensions, frame count, full video decoding, base and encoded luminance, two unobscured route flights, persistent flags, synchronized ground/cloud lighting, fixed year digits after reaching 2026, and the three uninterrupted clear photo intervals.

Completed output: `artifacts/three-cities-v2/terra-cantata-three-cities-24s-1080p.mp4` (16,580,228 bytes). SHA-256: `7219ae11530e52e0d01a1ae43dc9e714fc3bd871560449ee6d2397853ba7e83e`. All 576 world frames and 408 native cloud frames are complete. Full decoding, all three 72-frame unobscured photo holds, persistent arrival flags, fixed 2026 year digits and shared lighting checks passed. Twelve frames extracted from the encoded MP4 were visually reviewed, including both flights, cloud transitions, photos and ending. The full six-place film remains a separate pending output.

Local Chrome playback: [24-second preview](http://127.0.0.1:3002/api/projects/alps-loop/preview/assets/terra-cantata-three-cities-24s-1080p.mp4). Full HTTP download returned 200 and matched the original MP4 checksum; a byte-range request returned 206 with matching bytes. This URL uses the existing local server and is not a public hosted link. Verification is recorded in `artifacts/three-cities-v2/verification.json`.
