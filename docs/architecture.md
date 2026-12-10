# Application architecture

Status: implemented Alps world construction, geographic preparation, shared seasons, date wheels, place captions, photo cards, a six-stop host and composable weather adapters. The local visual editor and generalized application services remain planned.

## Product and scope

Users edit travel content and visual treatment; the application produces reproducible films with previews, cached frames and resumable rendering. The first implementation follows the existing six-stop V12 film. Other regions require their own terrain-coverage and asset-quality checks.

The complete 19-stop travel history and the current six-stop film are different objects. Importing a visit does not automatically include it in a sequence. The initial architecture uses one repository, one local service and one sequential Blender worker. Collaboration, remote rendering and packaged desktop distribution are later extensions.

## Travel time and film time

| Entity | Stores | Example |
| --- | --- | --- |
| Place | Geographic name, coordinates and elevation | Neuschwanstein |
| Visit | Place reference, real date precision, editorial order, photos and weather evidence | Neuschwanstein in 2026 Q1 |
| Asset | Digest, dimensions, source, rights and local binding | An original castle photograph |
| Sequence | Selected visits, order, output format and style | The 44-second baseline film |
| Clip | Travel, settlement, photo, exit and gap durations; overrides | Arrival at 24 seconds, photo at 24.5 seconds |
| SeasonTrack | Global seasonal state and event-based interpolation | Winter to spring while travelling to Turin |
| RenderJob | Frozen revision, quality, frame range, tool versions and outputs | A verified 1440p export |

Visits reference places by stable IDs; clips reference visits. Array positions and display names do not establish identity. Revisiting creates another Visit. A place normally retains one flag, first raised on arrival, without adding another pole on subsequent visits.

Dates retain their known precision. Store `2026 Q1` when that is all that is known. Later exact dates can update a visit without forcing a different film rhythm. EXIF remains asset metadata and does not silently override the user's itinerary. English place names drive the presentation; the schema accepts an optional legacy display label for old inputs, but the renderer ignores it.

## Project input and compiled plans

Project files store editable intent. Render plans store exact cues, scene objects and dependencies. Version them separately.

```text
travel_start
  + travel_seconds → arrival
  + settle_seconds → photo_start
  + photo_seconds → photo_end
  + exit_seconds → photo_exit
  + gap_seconds → next travel_start
```

The historical V12 weather starts at `arrival - 0.35s` and follows the photo interval. Keep it as a migration reference. The new [weather composer](weather-composer.md) starts after arrival and flag placement: 2D lead → 3D change → sustained weather. Content consumes reveal signals. A photo ending no longer clears the weather automatically; the journey host controls departure.

`photo_asset_ids` identifies the selected photos. The v0.1 validator and migration baseline allow one photo per clip, although a visit can hold multiple candidates. Multi-photo playback needs an explicit PhotoClip subtrack with its own intervals.

The compiler resolves the global cue table, current visit, visited-place set, season, camera and weather state together. Fixed seeds and absolute time make random-access evaluation match sequential rendering.

Input seconds are decimal rational values. Frame rates use numerator/denominator pairs. Plans use zero-based frames and half-open intervals `[start, end)`; only Blender adapters convert to one-based frames. An event must not appear on a frame before its timestamp: use `ceil(time × fps)` for scheduling boundaries and sample continuous animation at frame time. A 44-second, 24 fps film occupies `[0, 1056)`.

## Module boundaries

The implemented source tree is:

```text
src/terra_cantata/
  geography/             # Public inputs, DEM, lakes, coordinates, LODs and route sampling
  scene/                 # Project-to-world timing and geography plan
  atmosphere/            # Shared four-endpoint seasonal state
  weather/               # Effects, directed transitions and arrival choreography
  presentation/          # Photos, captions, date wheels, layout and theme foundations
  adapters/blender/      # Native world construction, Cycles weather and presentation
  adapters/preview/      # 2D atmosphere and presentation previews
tools/                   # Preparation, sequential build/render, assembly and checks
presets/world/           # World style and verified geographic asset manifest
data/alps/               # Public vector and route snapshots
```

The following table describes the broader target architecture. `domain`, `media`, `director`, `pipeline` and `review` are not all separate packages yet: their implemented behavior is currently distributed across schema validation, `scene/plan.py`, photo metadata, weather sequencing and the tools. The [world-building guide](world-building.md) maps actual files to their responsibilities.

| Module | Responsibility | Input → output | Migration source |
| --- | --- | --- | --- |
| domain | Contracts, entities, references and precision | Project → validated project | Production configuration and travel timeline |
| media | Import, hashes, dimensions, proxies and provenance | File → asset and local binding | Album research and source records |
| director | Shots, semantic cues, seasons and invalidation | Project → RenderPlan | Production timing and camera logic |
| geography | Coordinates, elevation, lake shores, meshes and route sources | Geographic inputs → surfaces and paths | Terrain preparation and globe helpers |
| scene | Globe, terrain LOD, camera, routes and flags | Plan and surface data → Blender scene | V11 construction and V11.2 closing repair |
| atmosphere | Shared seasons, weather, wind and light | Season state and weather cues → parameters | V12 weather helpers |
| presentation | Photos, captions and timeline; shared layout and themes | Frame state, projections and assets → presentation layers | V12 overlay |
| pipeline | Jobs, caches, progress, recovery and artifact registration | Render request → verified artifacts | Render and assembly scripts |
| review | Frame integrity, decoding and motion review | Outputs → validation report | Video and scene review tools |

The domain and director use ordinary Python without `bpy`. Blender reads plans in a separate process. The editor calls application services rather than modifying Blender objects directly.

The local weather registry supports explicit registration, replacement and capability checks. Ten concrete 3D and 2D handlers are implemented; automatic discovery or installation of third-party plugins is not. See [weather rendering](weather-rendering.md).

The [presentation module](../src/terra_cantata/presentation/README.md) separates photos, captions and the visible travel timeline. Its date drums rotate only changed digits. The film timeline and the editor's clip timeline share events but have different responsibilities. Themes do not change travel facts.

## Proposed shared interfaces

The contracts for photo intake, weather evidence and pipeline jobs are fixed in [automation standards](standards.md); the interfaces below remain design sketches.

```python
compile_project(project, assets, preset) -> RenderPlan
surface.sample(lon, lat, terrain_state) -> SurfaceSample
camera.evaluate(frame_time, shot_plan) -> CameraState
season.evaluate(frame_time, season_track) -> SeasonState
weather.evaluate(frame_time, clip_cues, wind) -> WeatherState
plan_invalidation(previous_plan, next_plan) -> DirtyRanges
build_blender_scene(plan, asset_bindings) -> SceneManifest
render(job_snapshot, completed_manifest) -> WorkerEvents
validate(artifacts, validation_policy) -> ValidationReport
```

These are design interfaces, not a claim that every function is implemented.

SurfaceSample must provide real elevation, displayed position and normal. Routes, flags, shores and camera avoidance use the same sampler, LOD and regional blend to prevent intersections, floating objects and jumps. Geographic inputs use explicit longitude, latitude and metric heights. Geography owns the sphere radius, origin and display exaggeration.

The v0.1 region contract assumes a rectangular area that does not cross the antimeridian. Crossing regions need an extended bounds and tile model. Layout uses reference canvases, normalized anchors, safe areas and original aspect ratios; a different output size requires renewed layout validation.

New world objects carry stable properties including `tc.role`, `tc.place_id` and `tc.region_id`. The scene records its Earth radius and center. Weather uses those properties; legacy V9/V11 object names are a fallback only for explicitly selected historical scenes.

## Seasons, weather and photographs

A global SeasonState drives the globe texture, regional terrain palette, snow line and base light. Four seasonal parameter endpoints and interpolation are implemented; only winter to spring is visually checked. The current imagery blends January/May NASA atlases. Summer and autumn need separate reference frames and imagery checks; vegetation and water-specific season responses are future extensions.

Local WeatherState describes clouds, fog, precipitation and local light. The weather core separates sustained states, effect instances, directed recipes and renderers. Evaluate from explicit source/target states and absolute time, never by multiplying yesterday's light value into the next frame.

Every preset follows the [layered weather requirements](weather-design.md). Native terrain weather, space around the photograph and 2D treatment establish far, middle and near depth. A foreground curtain cannot replace terrain clouds. Captions, dates and static terrain do not count as weather layers. Final composition must verify visibility, not merely object presence.

Evidence and art direction remain separate. Como and Salzburg are user-confirmed overcast; Neuschwanstein has confirmed snowfall. Other treatments are design choices unless evidence says otherwise. Snow on the ground does not prove active snowfall. The future editor should distinguish weather evidence from visual treatment.

Shared wind drives flags, clouds, native snow and its foreground projection. A shared cue can coordinate weather and frame light. Photographs move as intact planes; the application does not invent depth inside buildings.

## Render layers and invalidation

Logical modules and independently compositable passes are separate decisions.

- World: globe, terrain, water, native flags, routes, volumes, precipitation and physical shadows.
- Presentation: photographs, captions, dates, labels, border light and foreground particles.
- Composition: explicit color spaces, alpha convention and encoding, preserving the validated AgX world and display-referred presentation.

Clouds can cast shadows and occlude terrain. Changing a physical cloud is not generally equivalent to replacing a transparent overlay. Independent caching is valid only where depth and color tests establish it. The current layered workflow documents uncomputed cross-pass shadows rather than claiming full physical relighting.

| Edit | Default invalidation |
| --- | --- |
| Replace a photo without changing composition | Its presentation interval, composition and checks |
| Change a caption | Its presentation interval and dependent outputs |
| Rename a place | All labels and captions displaying that place |
| Reduce foreground snow | The affected presentation interval |
| Resize clouds or change sunlight/native snow | Affected world weather and linked presentation |
| Change a flag | World frames from its arrival through the ending; labels if its size matters |
| Move a camera | World, projected labels and composition-dependent layout |
| Change duration or visit order | Recompute subsequent cues and dependencies |
| Change DEM, shorelines or seasons | Relevant world ranges and surface-dependent routes, flags and cameras |

Include entrances, exits, trail lifetimes and interpolation support in dirty ranges. Unknown dependencies invalidate conservatively. The first exporter re-encodes the full MP4 while caching expensive frames and scene data.

Cache keys include dependency digests, compiler/module versions, render environment, quality, color management, seed, frame state and asset hashes. A `.blend` digest records provenance but is not sufficient for semantic invalidation. Do not reuse frames across scenes without demonstrating equivalence.

## Application processes

```mermaid
flowchart TB
    UI[Browser editor] --> API[Local Python service]
    CLI[CLI] --> CORE[Domain and director]
    API --> CORE
    API --> DB[SQLite projects and jobs]
    CORE --> PLAN[Frozen revision and RenderPlan]
    PLAN --> QUEUE[Persistent sequential queue]
    QUEUE --> BW[Blender worker]
    BW --> FRAMES[Frames and scene manifests]
    FRAMES --> FF[FFmpeg composition]
    FF --> QA[Decode and visual checks]
    QA --> MP4[Versioned film]
    QUEUE --> EVENTS[Ordered progress events]
    EVENTS --> UI
```

The proposed UI uses React and TypeScript, the service Python and FastAPI, and job state SQLite. Files remain on the filesystem. Pin dependencies when implementing each layer. Generate shared types from the JSON Schema.

Heavy work belongs in a separate worker rather than an API background function. The local version needs one worker, not a distributed queue. See the [FastAPI guidance](https://fastapi.tiangolo.com/tutorial/background-tasks/#caveat).

Launch Blender with argument arrays and an explicit Python failure exit code. Workers should emit structured JSONL events and separate logs. Completion must require the process result, completion event, manifest and validation. See the [Blender CLI reference](https://docs.blender.org/manual/en/3.6/advanced/command_line/arguments.html).

The first service binds to loopback and resolves only registered asset IDs. A running job uses an immutable snapshot; editing a later revision does not mutate its inputs. Remote service deployment is outside this design stage.

## Jobs and recovery

Proposed states: `queued → preparing → building → rendering → encoding → validating → completed`. Any stage can fail with its stage, retry reason and log reference.

Pause during rendering after the current complete frame is saved. Resume as a new attempt using the same frozen inputs and verified manifest. Encoding/validation pauses take effect at a subtask boundary. Cancellation uses `cancelling → cancelled` and preserves complete caches.

A database transaction and instance lock claim the job. `max_blender_workers=1` limits Blender jobs, not the renderer's normal CPU/GPU parallelism. A lost process or heartbeat becomes `interrupted`; verify that the old process exited before resuming.

Write each frame to a temporary file, validate dimensions, decoding and checksum, then publish atomically. Treat complete caches as immutable. Publish video only after decoding, format and black-frame checks pass.

Progress should show stage, completed/reused frames and a range based on measured recent speed. Intentional dark openings or fades belong in shot policy; do not apply a bright winter-map threshold to every film.

## Editor and previews

The proposed editor has visits/assets on the left, a central preview, parameters on the right and a clip timeline below. The top-left date display is a film element, not the editor timeline.

Immediate previews cover ordering, photo composition and timing using simplified geometry or cached frames. A Three.js proxy may be added later; it should not duplicate the complete Cycles material system. Validate lighting with Blender stills or short renders.

Keep composition drafts, short effect previews and final exports in distinct quality caches. Render a selected interval plus required boundary frames; do not describe expensive effect previews as instant.

## Directory plan

```text
apps/editor/                         # Planned browser editor
src/terra_cantata/
  domain/                           # Models, contracts, references, precision
  media/                            # Assets and provenance
  geography/                        # Geographic data, surfaces, paths
  director/                         # Shot plans and invalidation
  atmosphere/                       # Season, weather and wind state
  presentation/
    photos/                         # Photo layout and motion
    captions/                       # English place captions
    timeline/                       # Date drums, arrivals, frame evaluation
    layout.py                       # Planned shared layout and avoidance
    themes.py                       # Shared theme boundaries
  adapters/blender/                 # Native presentation and weather
  adapters/ffmpeg/                  # Composition and video checks
  pipeline/                         # Planned queue, recovery and events
  api/                              # Planned local application API
  cli/                              # Shared use-case entry points
contracts/                          # Input contract
presets/                            # Visual and weather presets
examples/                           # Six-stop data and timing baseline
tools/                              # Current build and review commands
```

Planned use cases include project create/update, asset import, revision compilation, estimates, job submission, job/events inspection, pause/resume/cancel and artifact access. HTTP and CLI entry points should share these use cases. Preview video endpoints must support Range requests and versioned outputs.
