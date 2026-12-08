# Sunny and partly cloudy studies

This is a **rejected historical visual experiment**, not the standard for current weather. All new presets follow the [layered 3D and 2D requirements](weather-design.md). The V11.2 base used here lacks V12 terrain clouds and must not substitute for required native weather.

The accepted Neuschwanstein arrival established the ordering: **travel along the route → arrive and raise the flag → introduce local weather → reveal the photograph**.

| Weather | Historical arrival treatment | Photo relationship |
| --- | --- | --- |
| Sunny | Very thin edge haze clears and upper-left light grows softly, retaining terrain shading | Photo appears as light builds, without a full-screen cover |
| Partly cloudy | Three small banks at different depths cross the edges with subtle light and shadow changes | The center stays readable |
| Snow | Retain the surrounding left/right cloud curtain, then leave fine snow | Reveal the photograph within the clouds |

The sunny direction avoids a large sun icon or strong lens flare. Partly cloudy weather uses parallax and gentle light changes rather than prolonged photo obstruction.

## Synchronized comparison

Both versions use the same Lake Maggiore shot, photograph, date and photo timing: source seconds 34–40, six seconds at 24 fps, 144 frames. Arrival is at 2.2 seconds, weather at 3 seconds and photo reveal at 3.45–3.95 seconds. The date changes from 2026 / 05 / 16 to 17 while year and month stay still.

The cached Cycles base plays every original frame, preserving camera, route, flags and season. It deliberately excludes the later V12 weather, which exposed the missing-terrain-cloud problem in this experiment.

- `presets/sunny-arrival.v1.json`: retreating edge haze and gradually stronger light.
- `presets/partly-cloudy-arrival.v1.json`: small edge clouds without snowfall.
- `adapters/preview/daylight.py`: composited light and soft cloud-shadow treatment.
- `tools/prepare_arrival_review.py`: selectable destination, preset and source interval.
- `tools/compare_weather_reviews.py`: verifies matching source frames and photo timing before comparison.

Clouds were rendered separately in EEVEE over cached Cycles terrain. Light gain and moving shadows are compositing studies; they do not recompute shadows against actual mountain geometry. Native light, depth and projection require separate validation in the full integration.

## Run

For the partly cloudy version, replace the preset and output directory accordingly:

```sh
python3 tools/prepare_arrival_review.py --preset presets/sunny-arrival.v1.json --clip-id clip-lake-maggiore --source-start 34 --base-version production-v11-2 --out artifacts/fair-weather-v1/sunny
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset presets/sunny-arrival.v1.json --out artifacts/fair-weather-v1/sunny/weather
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/fair-weather-v1/sunny/date-spec.json
python3 tools/assemble_cloud_passage.py --review artifacts/fair-weather-v1/sunny/review-spec.json --output artifacts/fair-weather-v1/sunny/alps-sunny-arrival-6s-1440p.mp4
```

Render the second file as `partly-cloudy/alps-partly-cloudy-arrival-6s-1440p.mp4`, then run `python3 tools/compare_weather_reviews.py`. Use one Blender process at a time.

The synchronized comparison is `artifacts/fair-weather-v1/alps-fair-weather-comparison-6s.mp4` at 2560 × 800. Each standalone film is 2560 × 1440. These presets demonstrate design options; they do not rewrite actual dates or weather observations. Confirmed German snowfall remains unchanged.
