# Terra Cantata

Cinematic journeys through terrain, seasons, weather and photographs.

Terra Cantata turns travel locations, personal photos and capture dates into Blender films. The current six-stop Alps workflow includes a globe opening, terrain-following fading route trails, arrival flags, seasonal change, photographs and an independently rotating date display.

The complete world-generation pipeline now lives in this repository: it builds the globe, terrain, lakes, seasons, lighting, camera, routes and flags from an empty Blender scene. Layered clouds, photographs and date drums connect to that scene. **The unit tests pass in CI; geographic rebuilding, saved-scene proofs and native weather integration have been checked. The revised complete film has not yet been rendered.** The [three-place preview](docs/journey-preview.md) now has 24-second timing, historical-weather evidence and shared terrain/cloud lighting. Its corrected 24-second MP4 is rendered and verified, using a documented camera-timezone inference and sunlit Hallstatt evidence; the ten-second study was rejected for weather and pacing. Earlier complete films remain historical outputs.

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

Install the package in editable mode with the development tools, then validate:

```sh
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
python tools/check_contracts.py
python -m unittest discover -s tests -q
ruff check . && ruff format --check .
```

Tests and plain tools import the installed `terra_cantata` package. Scripts run by Blender add `src/` to the path themselves, because Blender's bundled Python does not see the editable install. When `blender` is on the path, the tests also build the six-stop date drums in a real Blender scene and check their baked motion (about 5 seconds; set `TERRA_CANTATA_SKIP_BLENDER=1` to skip). GitHub Actions has no Blender and runs the same lint, contract and test steps on Python 3.11 (minimum), 3.13 (current Blender's bundled version) and 3.14. To keep `git blame` useful across the bulk formatting commit, run `git config blame.ignoreRevsFile .git-blame-ignore-revs` once.

## Build the film

The public geography sources, historical weather responses and cloud sprites are committed (binaries through Git LFS); personal photographs never are. Fetch them, rebuild the derived geography (about 30 seconds, no download), then build a saved scene and four small proof images:

```sh
git lfs install   # once per machine; afterwards clones fetch LFS files automatically
git lfs pull
python3 tools/prepare_world_data.py --rebuild
blender --background --factory-startup --python-exit-code 1 \
  --python tools/build_world.py -- --proof
```

An existing verified cache can instead be copied once with `--import-from /path/to/alps-3d`. Subsequent world builds require no old checkout or historical Blender file. See [world building](docs/world-building.md) for data, modules, checkpoints and native render commands.

After binding the local photographs and fonts:

```sh
python3 tools/build_weather_film.py --dry-run
# Build/render the world, then weather, photos, dates and the complete film:
python3 tools/build_weather_film.py
# A quick low-resolution test cut, written to artifacts/<project id>/test-960x540-s8/:
python3 tools/build_weather_film.py --resolution 960x540 --samples 8
# Resume a previously prepared film:
python3 tools/build_weather_film.py --skip-prepare
```

Outputs go to `artifacts/<project id>/world/` and `artifacts/<project id>/film/`, and prepared geography to `.local/world/assets/itineraries/<project id>/` (the six-stop example keeps its historical cache folders). Historical outputs are retained. `--prepare-only` requires an already complete base and cloud assets; it and `--dry-run` never start Blender. See the [rendering guide](docs/weather-rendering.md) for media prerequisites, resuming and the optional weather anthology.

## From your own photos

The easiest way is to ask a coding agent (Claude Code, Codex) in this repository to make the film: it follows the [agent runbook](docs/agent-runbook.md) (Claude Code also loads it as the `make-film` skill). `tools/check_setup.py` reports what a machine still needs and how to fix it; `tools/fetch_fonts.py` installs the checksum-pinned open-licence fonts.

The same steps by hand:

Any itinerary inside the Alps terrain works; nothing is tied to the six example stops. Focus regions, DEM tiles and travel lines are derived from the places:

```sh
python3 tools/intake_photos.py ~/Pictures/trip --workspace .local/projects/trip --recognizer-consent
# Exit code 3: the driving agent (Claude Code, Codex) looks at the listed previews,
# writes answers.json (docs/agent-recognition.md), and the command is run again.
python3 tools/prepare_world_data.py --project .local/projects/trip/project.json --download
python3 tools/build_weather_film.py --project .local/projects/trip/project.json
```

GPS photos are placed offline from the committed GeoNames gazetteer. Photos without GPS, and the weather each representative photo shows, are judged by the agent's own vision model; the tool checks every answer against the gazetteer. `--download` fetches only public DEM tiles for new regions. New travel legs are drawn as direct lines unless `--fetch-roads` asks the public OSRM server for roads (that sends the stop coordinates). The weather choices, timing and seasons applied by default are listed in the command's output and can be edited in `project.json`.

The independent V12 timing baseline remains 44 seconds, 24 fps and 1056 frames: Como → Salzburg → Hallstatt → Neuschwanstein → Turin → Lake Maggiore. The complete weather host extends only the held shots, producing 1462 frames and approximately 61 seconds.

## Guides

- [Application architecture and module boundaries](docs/architecture.md)
- [Agent runbook: from photos to a verified film](docs/agent-runbook.md)
- [Place and sky recognition by the driving agent](docs/agent-recognition.md)
- [Automation standards: photo intake, weather evidence and pipeline jobs](docs/standards.md)
- [Tools by workflow](tools/README.md)
- [Reusable asset library](docs/asset-library.md)
- [Globe, terrain, seasons, routes and flags](docs/world-building.md)
- [Three-place preview](docs/journey-preview.md)
- [Historical weather evidence](docs/historical-weather.md)
- [Public geographic and weather data, and attribution](data/alps/README.md)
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

The repository stores code, contracts, presets, small public vector snapshots and asset manifests. Photographs, binary terrain tiles, prepared meshes, Blender scenes, rendered frames and videos stay outside Git. Machine-specific media bindings are in `.local/asset-bindings.json`; geographic inputs live in `.local/world/`.
