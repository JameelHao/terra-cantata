# Migration from Alps V12

## Current migration result

The complete globe and terrain construction chain now lives in this repository. Public DEM/atlas acquisition, lake preparation, six terrain LODs, four detailed patches, shared seasons, Cycles lights, camera, surface-following route tails and animated flags can be regenerated without opening an old `.blend` or importing old scripts. Weather, photo cards and date glyphs connect to that new scene. [World building](world-building.md) documents the modules and commands.

Validation includes 101 unit tests, the independent 44-second cue contract, raw geographic rebuilding, saved-scene texture persistence and four Cycles proof images. All 15 compared mesh/route archives match the former prepared arrays exactly; the seasonal-field archive differs by at most `1.1920928955078125e-07`, with identical normals. Native weather integration checks cover 18 times across six visits. A fresh complete MP4 and continuous-motion visual approval remain pending; historical film results are not presented as results of this migration.

Source-code migration is complete for this Alps world. Generalized worldwide input acquisition, arbitrary presentation sizes, the application API, persistent job queue and browser editor remain separate future work. The stages below retain those broader acceptance criteria.

## Baseline

The original implementation is at `~/movie/alps-3d`, accessed through local bindings rather than a required directory relationship. Its README describes early V7 work; `research/session-state.json` and `renders/production-v12/render-status.json` record the later state.

The delivered V12 baseline is 44 seconds, 2560 × 1440, 24 fps and 1056 frames. It includes complete photographs, winter-to-spring change, fading routes, arrival flags, small clouds and confirmed Neuschwanstein snowfall. All six flags remain at the end. Presentation styling is being redesigned separately.

| Artifact | SHA-256 |
| --- | --- |
| V12 MP4 | `dee758ba7eec1e4d05738ea7d7a8ee10b1b150a6e2a1b0fe734338147f1fb92a` |
| V12 world scene | `697bf069a894338326406614e21620fa9fcec2b8690ba85cc7e9124d69987fbe` |
| Corrected V12 overlay scene | `75442a5b2f571f65cb8ff6cb8a249de8aaebca45fa697bfe5fea9d5ecb3dcf55` |

Terrain exaggeration is 1.8 and regional DEM preparation uses zoom-11 source tiles. Routes are road-network illustrations projected onto the displayed surface, not recorded personal GPS tracks. V12 rendered 552 base frames and reused 504, supporting the value of segmented caching; those numbers must not become generic renderer constants.

## Coupling to remove

| Existing coupling | Target |
| --- | --- |
| Scene copying and V9/V11 object-name prefixes | SceneManifest and stable IDs, initially behind a controlled baseline adapter |
| Fixed six-stop order, 1056 frames and Germany at index 3 | Project, Visit and Clip references compiled from data |
| Duplicate weather and photo timestamps | Shared semantic cues and explicit envelopes |
| Array-ordered cloud profiles | Named WeatherProfiles with clip overrides |
| Weather modifying a legacy-named sun | Composed LightingState and object registry |
| Separate scripts configuring photos and weather | Shared RenderPlan, wind and events |
| Hard-coded 1440p framing | Reference canvas, anchors and output scaling |
| System font paths and a fixed Metal device | Explicit font assets and device discovery |
| Hash-isolated caches with hand-picked dirty frames | Semantic dependencies and conservative invalidation |
| Text missing during fades | Preserve alpha repairs and review entrance/exit frames in encoded video |
| Repairs, rendering and review state in version scripts | Jobs, attempts, verification and artifact registration |
| A legacy preview output directory | Application-owned artifacts and HTTP Range endpoints |

Extract in dependency order. Moving old scripts into folders alone does not establish modularity.

## Stages and acceptance

### 0. Contracts and presentation foundations

Architecture, module boundaries, schema, six-stop example, timing baseline, provenance and validation tools are established. Presentation now has photos, captions and timeline modules. Independent date drums, photo cards and the weather host have implementations; generalized services and UI remain planned.

The six-stop baseline must continue to compile to 44 seconds with valid references and unchanged weather evidence. Describe unimplemented UI and generalized render functions explicitly.

### 1. General data model and director

Implement ordinary-Python projects, asset indexes, cues, SeasonTrack and RenderPlan. CLI and editor should call the same use cases.

Acceptance covers one or six stops, revisits, quarter-only and exact dates, rational frame rates and different aspect ratios. Ordering, photo duration and seasonal transitions must be editable with explicit boundary rounding. No hard-coded six-stop or 1056-frame assumption belongs in the general compiler.

### 2. Blender adapters and visual alignment

Implemented for the Alps baseline: independent surface sampling, camera, flags, routes, seasons, water, lighting and weather adapters. The scene builder starts empty and does not replay historical V7→V9→V11→V12 patches. Geographic data can be copied from the old cache once, verified against pinned hashes, or rebuilt from public sources. Old `.blend` bindings are optional compatibility inputs for historical studies.

Review representative stills, a five-second German snow passage, lake-region cloud transitions, the six-flag ending, then the complete film. Keep native 1440p as the quality baseline and retain references before editing presets.

### 3. General render jobs

Implement persistent jobs, sequential workers, exit detection, recovery, layered caching, assembly and verification. Estimate affected ranges and cost before freezing an input revision.

Changing a photo should not rerender the world. Physical cloud changes affect weather and shadows. Flag changes can affect the ending. Duration changes recompute subsequent cues. Recovery must not mix incomplete PNGs, old scene frames or draft quality with final output. Completion requires decoding and integrity checks.

### 4. Local visual editor

Implement open/save, photo import, visit order, shot duration, season/weather controls, preview tiers and job status. Users should be able to replace a photo, resize clouds, add confirmed German snow and adjust a stop duration without editing scripts.

Jobs must survive browser refresh. Import, editing, preview and export should form a complete workflow. A seventh stop must not require engine changes. Import the full 19-stop itinerary only after verifying each stop's photos and weather.

## Visual requirements

1. Globe and regional terrain share season state; shorelines and terrain boundaries join continuously, and LODs do not overlap.
2. Flags appear only after arrival, remain in the ending and do not duplicate on revisits.
3. Routes follow displayed terrain with short fading trails, and their source type is explicit.
4. Photos preserve their aspect ratio; titles remain complete during entry, hold and exit.
5. Clouds, snow, photos and wind coordinate. Local weather clears before the final panorama; color and alpha composition remain consistent.
6. Keep the approved pale relief and Cycles lighting. A layout draft is not a final-quality substitute.
7. Decode the complete MP4, inspect actual motion and verify HTTP Range playback. Stills alone are insufficient.

Visual differences can use relative tolerances; different GPUs and drivers do not guarantee identical pixels. The current native baseline is Blender 5.2.2 with Metal. Validate additional environments with separate samples.

## Benefits and limits

Modularity reduces unrelated rerenders, coordinates shared state, supports recovery and improves repeatability. It does not make a Cycles volume frame intrinsically faster at unchanged quality. Optimize invalidation, preview tiers, geographic caches and measured render settings in that order.

Reliable implementation estimates require measured development and rendering of the general model and representative scenes; the architecture does not promise an unmeasured schedule.
