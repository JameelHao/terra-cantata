# Tools

Command-line entry points, grouped by the workflow that uses them. **B** marks scripts that run inside Blender (`blender --background --python tools/<script>.py -- …`); the others run with the project's Python after `pip install -e '.[dev]'`.

Keep scripts at their current paths. Documentation, orchestrators and cache receipts refer to them by path, and render caches fingerprint their contents, so moving or renaming one breaks callers and invalidates caches.

## From photos to a project

| Script | | Purpose |
| --- | --- | --- |
| `check_setup.py` | | Reports missing prerequisites (Python package, Blender, FFmpeg, LFS data, fonts, disk) with the fix for each |
| `fetch_fonts.py` | | Downloads the pinned open-licence fonts and verifies their checksums |
| `intake_photos.py` | | Reads a photo folder into an intake report and a project; photos without GPS and each visit's sky are judged by the driving agent ([agent recognition](../docs/agent-recognition.md)) |

## Complete film

`build_weather_film.py` runs these in order, one Blender worker at a time. See [weather rendering](../docs/weather-rendering.md).

| Script | | Purpose |
| --- | --- | --- |
| `build_weather_film.py` | | Orchestrates the full animated journey |
| `prepare_world_data.py` | | Acquires public inputs and builds geography for any Alps itinerary; `--download` fetches missing DEM tiles, `--fetch-roads` asks OSRM for roads; `--library` takes verified files from the asset library |
| `build_world.py` | B | Builds the complete world from verified geography |
| `render_world_base.py` | B | Renders the world with verified per-frame resume |
| `render_cloud_bank_assets.py` | B | Renders isolated Cycles cloud banks |
| `prepare_weather_complete.py` | | Prepares the journey host and weather anthology for any project |
| `render_weather_content.py` | B | Renders the calendar and photo cards |
| `render_weather_world.py` | B | Renders deterministic Cycles weather passes |
| `assemble_weather_complete.py` | | Composes the journey and the weather anthology |
| `review_weather_complete.py` | | Audits the encoded films and their layers |

## Three-place preview

`build_journey_preview.py` runs these. See [journey preview](../docs/journey-preview.md).

| Script | | Purpose |
| --- | --- | --- |
| `build_journey_preview.py` | | Orchestrates the three-place review |
| `prepare_weather_history.py` | | Freezes historical weather evidence before rendering |
| `prepare_journey_preview.py` | | Prepares pacing and resolved weather evidence |
| `render_journey_preview.py` | B | Renders the preview world and 3D weather |
| `render_weather_content.py` | B | Shared with the complete film |
| `assemble_journey_preview.py` | | Composes the preview with weather, photos and date drums |

## Validation

| Script | | Purpose |
| --- | --- | --- |
| `check_contracts.py` | | Validates the example project against its schema and the saved V12 cues, and the automation-standard examples in `examples/standards/` (runs in CI) |
| `compile_weather.py` | | Compiles the weather contract without photos, Blender or FFmpeg |
| `check_combination_scene.py` | B | Checks drum independence in a baked scene (used by `tests/test_blender_smoke.py`) |

## Dates, photo cards and presentation

See [quarter wheel](../docs/quarter-wheel.md) and [date design](../design/date-design-v3/README.md).

| Script | | Purpose |
| --- | --- | --- |
| `design_date_studies.py` | | Draws the photo-date studies. **Also a shared module:** 12 tools import `ROOT`, `read` and `sha` from it |
| `render_quarter_wheel.py` | B | V12 quarter-wheel compatibility overlay |
| `assemble_quarter_wheel.py` | | Composites Cycles frames with the presentation layer |
| `preview_combination_wheel.py` | | CPU preview over a verified overlay cache |
| `prepare_almanac_motion.py` | | Prepares photo inputs and glyphs for Blender |
| `render_almanac_motion.py` | B | Renders glyphs on independent date drums |
| `assemble_almanac_motion.py` | | Composites the date pass with the photo layout plates |
| `render_photo_card.py` | B | Renders a photo card with real perspective |

## Weather and cloud studies

| Script | | Purpose |
| --- | --- | --- |
| `build_cloud_motion_study.py` | | Orchestrates the two-layer cloud study |
| `render_cloud_motion_study.py` | B | Overcast formation and cloud-opening studies |
| `assemble_cloud_motion_study.py` | | Assembles the cloud studies |
| `review_cloud_motion_study.py` | | Checks frames and both cloud movement layers |
| `render_cloud_passage.py` | B | Resumable arrival-weather design pass |
| `assemble_cloud_passage.py` | | Composes arrival weather over the original world frames |
| `prepare_layered_review.py` | | Places the photo between native volume passes |
| `prepare_arrival_review.py` | | Route excerpt with destination-triggered clouds (called by the layered review) |
| `review_terrain_weather.py` | | Verifies terrain clouds in the layered preview |
| `compare_weather_reviews.py` | | Places weather studies side by side |

## Assets and repository

| Script | | Purpose |
| --- | --- | --- |
| `asset_library.py` | | Fills, checks and materializes the shared [asset library](../docs/asset-library.md) |
| `setup_repository.py` | | Installs the checkout and publishes it to the private repository |
