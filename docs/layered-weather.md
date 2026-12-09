# Layered 2D treatment and 3D space

This page records a terrain-cloud repair. Its v2 timing was later rejected: **2D must lead before the new 3D weather, and transitions must depend on source and target weather.** See the current [composer](weather-composer.md) and [weather requirements](weather-design.md).

The first layered study mistakenly used V11.2 terrain without local weather and lost the floating terrain clouds. V2 restored native V12 weather and cleared the foreground curtain earlier so clouds and photograph could remain visible together. Technical checks passed; that did not constitute choreography approval.

The design uses 2.5D composition with the selected Almanac typography and photo border. Depth comes from occlusion order, perspective and different speeds, not simply more cloud opacity.

## Back-to-front composition

| Layer | Treatment |
| --- | --- |
| Cycles map and terrain weather | Original flights, route, flags, two small native clouds and low haze |
| 2D light | A restrained warm accent after clouds open |
| Distant/middle volumes | Accepted cloud shapes, density, depth and lighting behind the photograph |
| Perspective photo | The intact photograph and ivory border on a Blender plane that turns slightly and moves forward |
| Near volumes | Two foreground banks cross the frame and photograph |
| Date and captions | Clear screen-space typography; only changed digits rotate |

Clouds are native Blender volumes. Photographs remain printed 2D content on moving 3D planes. Separate passes allow some clouds behind the photo and others in front.

## Historical sample

The six-second Lake Maggiore segment plays original frames 817–960, source seconds 34–40. Arrival is at 2.2 seconds, foreground weather at 3 seconds, and photo reveal at 3.45–3.85 seconds. The large clouds clear at about 4.61 seconds, retaining the photograph, terrain clouds and subtle light. Native terrain weather follows the original V12 envelope.

Cloud shapes and densities were retained while the passage was shortened by about 0.62 seconds. The 2D brightness gain dropped from 1.14 to 1.07. The selected typography, photographs and unchanged-digit rule remained. New English copy applies when these studies are regenerated.

This experiment focused on depth. Earlier sunny/partly-cloudy studies were rejected for insufficient layering. The accepted Neuschwanstein cloud-passage film remained untouched.

## Files and generation

Preparation and assembly verify the world cache, scene audit and destination cloud objects. A cloudless source cache is rejected. Encoded pixels are also checked to ensure that native clouds are actually visible.

- `presets/layered-arrival.v2.json`: native-weather base, shorter curtain, photo depth and layer order.
- `tools/prepare_layered_review.py`: V12 weather bindings, six foreground/middle/far banks, photo texture and two cloud-pass specs.
- `weather/world.py`: verifies the native destination-weather source.
- `presentation/photos/card_motion.py`: photo reveal, perspective, forward movement and settling.
- `tools/render_photo_card.py`: neutral-color photo pass in the shared perspective camera.
- `adapters/preview/layered.py`: composition between rear and foreground clouds.
- `tools/assemble_cloud_passage.py`: verifies camera/timing compatibility, route preservation and simultaneous clouds around the photo.
- `tools/review_terrain_weather.py`: compares encoded cloud regions against cloudy and cloudless world frames.

```sh
python3 tools/prepare_layered_review.py
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/terrain-weather-v2/background-spec.json --out artifacts/terrain-weather-v2/background
blender -b --factory-startup -P tools/render_cloud_passage.py -- --preset artifacts/terrain-weather-v2/foreground-spec.json --out artifacts/terrain-weather-v2/foreground
blender -b --factory-startup -P tools/render_photo_card.py -- --spec artifacts/terrain-weather-v2/card-spec.json
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/terrain-weather-v2/date-spec.json
python3 tools/assemble_cloud_passage.py --review artifacts/terrain-weather-v2/review-spec.json --output artifacts/terrain-weather-v2/alps-terrain-weather-v2-6s-1440p.mp4
python3 tools/review_terrain_weather.py
```

Run Blender sequentially. Cloud passes are native 1280 × 720; photos, text and map are 2560 × 1440 at 24 fps. Only distinct photo poses require rendering. The historical run reused validated date frames with `--date-manifest artifacts/layered-weather-v1/blender-8c98011f6abf/manifest.json`. Pixel checks require Pillow (installed by `pip install -e .`).

Historical verification passed 47 tests, retained all 53 flight frames, held the year fixed and decoded all 144 frames without black intervals. Ten frames showed clouds both behind and in front of the photo. Six encoded cloud-region checks at 2.75, 4.75 and 5.25 seconds passed and were inspected visually.

Terrain weather retains the V12 Cycles light. Added foreground/rear volumes have volume light and self-shadowing, but cross-pass terrain occlusion and projected shadows were not recomputed in this historical study. It did not replace the original 44-second film.
