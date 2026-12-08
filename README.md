# Terra Cantata

Cinematic journeys through terrain, seasons, weather and photographs.

Terra Cantata turns travel locations, personal photos and capture dates into Blender films. The current six-stop Alps workflow includes a globe opening, terrain-following fading route trails, arrival flags, seasonal change, photographs and an independently rotating date display.

The latest code integrates layered cloud formation, parting and spatial exits into the complete journey. It preserves every original flight frame and all 96 closing panorama frames. **85 tests and 18 native Blender scene checks passed; the revised complete film has not yet been rendered.** The existing 61-second film and 44-second weather anthology remain historical outputs. The 16-second fixed-camera cloud study is a motion reference, not a replacement for the journey.

The selected presentation is **The Traveller's Almanac**, with Fraunces and Space Grotesk. All current copy, captions, presets and documentation are in English. Only changed date digits rotate. Existing videos keep their original typography until regenerated.

Repository: [JameelHao/terra-cantata](https://github.com/JameelHao/terra-cantata).

## Implementation status

The weather composer provides 10 effect types, 5 sustained states, 8 directed transition families and 20 weather-change paths. Native Blender/Cycles weather and layered 2D atmosphere share deterministic timing. Photographs consume reveal signals; changing a photograph does not restart the weather.

All weather combines native 3D effects with layered 2D treatment. Sunny holds retain light shafts and small terrain clouds. Como and Salzburg are confirmed overcast; snowfall in Germany is confirmed by the user.

The application runs locally and uses one Blender worker at a time. The browser editor, application server, generalized scene adapters and full 19-stop itinerary remain future work. Blender produces the 3D imagery; Python manages the current scripts and FFmpeg assembles the videos.

## Setup and repository

From an authenticated GitHub CLI environment:

```sh
python3 tools/setup_repository.py --dry-run
python3 tools/setup_repository.py
```

The setup script defaults to `~/codes/terra-cantata` and the private `JameelHao/terra-cantata` repository. It does not overwrite a checkout or remote with different content. Existing checkouts should be synchronized through Git rather than initialized again. Private asset bindings stay local.

Install the validation and preview dependencies:

```sh
python3 -m pip install -r requirements-design.txt -r requirements-preview.txt
python3 tools/check_contracts.py
python3 -m unittest discover -s tests -q
```

## Build the film

After binding the local media and preparing the required assets:

```sh
python3 tools/build_weather_film.py --prepare-only
python3 tools/build_weather_film.py --dry-run
# Start the sequential render pipeline when ready:
python3 tools/build_weather_film.py --skip-prepare
```

The default output is `artifacts/weather-complete-v2/`. Historical `weather-complete-v1/` files are retained. `--prepare-only` and `--dry-run` do not start Blender. See the [rendering guide](docs/weather-rendering.md) for prerequisites, resumable rendering and the optional weather anthology.

The independent V12 timing baseline remains 44 seconds, 24 fps and 1056 frames: Como → Salzburg → Hallstatt → Neuschwanstein → Turin → Lake Maggiore. The complete weather host extends only the held shots, producing 1462 frames and approximately 61 seconds.

## Guides

- [Application architecture and module boundaries](docs/architecture.md)
- [Photos, captions and the film timeline](src/terra_cantata/presentation/README.md)
- [Independent combination-lock date drums](docs/quarter-wheel.md)
- [Photo dates, typography and presentation studies](design/date-design-v3/README.md)
- [Date rotation study](design/date-design-v3/MOTION.md)
- [Arrival cloud passage](docs/cloud-passage.md)
- [Layered weather requirements](docs/weather-design.md)
- [Composable weather and directed transitions](docs/weather-composer.md)
- [Complete film rendering and verification](docs/weather-rendering.md)
- [Cloud formation, parting and spatial departure](docs/cloud-choreography.md)
- [Migration from the original V12 project](docs/migration.md)
- [Project contract](contracts/project.schema.json)
- [Six-stop example](examples/alps-six-stops/project.json)
- [Independent timing baseline](examples/alps-six-stops/expected-cues.json)
- [Relief style preset](presets/alps-relief.v1.json)

## Data flow

```mermaid
flowchart LR
    A[Itinerary and assets] --> B[Film composition]
    B --> C[Deterministic shot and frame plan]
    C --> D[Blender scene and presentation]
    D --> E[Cached sequential rendering]
    E --> F[Composition, validation and MP4]
```

Actual travel dates and film time are separate. A place can have multiple visits; a visit can reference multiple candidate photographs; a sequence selects which visits appear. The current schema supports one displayed photograph per clip. Season state is shared by the globe and regional terrain, while local weather is tied to visits and arrival events.

The repository stores code, contracts, presets and asset metadata. Photographs, terrain data, Blender scenes, rendered frames and videos stay outside Git. Machine-specific bindings are in `.local/asset-bindings.json`.
