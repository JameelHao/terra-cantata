# Building the globe, terrain and journey

The repository now builds the complete Alps world from an empty Blender scene. It owns the geographic preparation, globe, nested terrain, lakes, seasonal materials, lighting, camera, fading routes and animated flags. No historical `.blend`, old Python checkout or sequence of scene patches is required.

The current asset set covers the six-stop Alps example. The scene compiler accepts editorial timing changes; new coordinates, route order or regions require matching source data and regenerated geography. This is an implemented Alps pipeline, not a worldwide terrain downloader or a finished visual editor.

## Modules

All paths below are relative to `src/terra_cantata/`.

| Module | Responsibility |
| --- | --- |
| `geography/assets.py` | Sequential, checksum-verified acquisition of public inputs and optional cache import |
| `geography/cache.py` | Reject geography or road sources belonging to different coordinates or stop order |
| `geography/panorama.py` | DEM mosaic, lake shores, island holes, lake beds and water triangulation |
| `geography/globe.py` | Earth coordinates and the regional globe surface |
| `geography/relief.py` | Six nested relief levels, seasonal fields and shared normals |
| `geography/focus.py` | Four fine DEM patches, exact parent seams and surface-following routes |
| `geography/surface.py` | Shared globe coordinates, triangle sampling, exaggeration and LOD evaluation |
| `scene/plan.py` | Compile places, clip cues, season anchors and focus membership from project data |
| `atmosphere/seasons.py` | A single seasonal state for globe, terrain, snowline and base light |
| `adapters/blender/world.py` | Build and animate the base scene; arrival and persistent-flag rules |
| `adapters/blender/world_terrain.py` | Globe mesh, nested LODs and local refinement |
| `adapters/blender/world_materials.py` | Shared pale relief, geographic edge blending and packed float textures |
| `adapters/blender/world_water.py` | Curved lake surfaces with actual shoreline geometry |
| `adapters/blender/world_camera.py` | Earth opening, regional approach, travel, arrival holds and ending |
| `adapters/blender/world_routes.py` | Terrain-following moving trails with age and length limits |
| `adapters/blender/world_flags.py` | Procedural triangular pennants, poles and cloth wind shapes |
| `adapters/blender/world_lighting.py` | Whole-globe Cycles lighting and device selection |

`presets/world/alps-world.v1.json` controls focus regions, exaggeration, camera, trail lifetime, flag size and render quality. `examples/alps-six-stops/project.json` controls the itinerary and timing. Public sources and optional prepared caches are recorded in `presets/world/assets.v1.json` with byte counts and SHA-256 digests.

## Prepare geographic inputs

Install the preparation dependencies in a local environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-geography.txt -r requirements-design.txt
```

On a fresh clone, acquire public source images and tiles, then rebuild every derived geographic asset:

```sh
.venv/bin/python tools/prepare_world_data.py --download --rebuild
```

The pinned sources comprise 779 files, about 117 MB, including small repository snapshots. With derived data the reference cache has 807 files, about 565 MB. Allow additional space for Blender scenes and rendered frames. Network changes or unexpected bytes fail checksum validation; a changed local asset is not silently overwritten.

For the existing local project, import the already available verified cache once:

```sh
.venv/bin/python tools/prepare_world_data.py --import-from /path/to/alps-3d
```

To test source-to-geometry rebuilding without downloading those same public files again:

```sh
.venv/bin/python tools/prepare_world_data.py \
  --data-root .local/world-rebuilt \
  --import-from /path/to/alps-3d --rebuild
```

The import copies assets into the repository's ignored local cache; subsequent builds do not read the source checkout. `--rebuild` verifies source files and regenerates derived files. Use a separate data root when comparing imported and rebuilt caches: generated metadata and floating-point preparation can differ from the historical pinned cache.

Preparation writes `.local/world/world-inputs.json`, containing the frozen scene plan and digests of its local assets. To change shot duration, re-prepare with the edited `--project`; geographic identity excludes timing, season and lighting edits. Moving locations, changing focus geometry or changing route order requires `--rebuild` plus matching road/DEM inputs. Route snapshots are illustrations from the road network, not personal recorded GPS tracks. See [source attribution](../data/alps/README.md).

## Build and inspect a saved scene

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python tools/build_world.py -- \
  --inputs .local/world/world-inputs.json \
  --output artifacts/world-v1 --proof
```

The builder verifies asset digests, constructs all geometry, bakes the camera and shared seasonal state, and checks LOD and flag boundaries. It saves `world.blend`, reopens that exact file and verifies the packed floating-point geographic textures before rendering proofs. This round trip catches a failure where an in-memory preview looks correct but a later render loses its generated normals.

Outputs:

- `world.blend`: the packed, animated source scene.
- `scene-manifest.json`: scene/input/code digests, settings, device and native checks.
- `world-timeline.json`: evaluated camera, season and focus state by frame.
- `proof-*.png` and `proofs.json`: four optional 640 × 360, eight-sample checks for the opening, lake stop, mid-route and ending.

For the supplied example the base is 44 seconds, 24 fps, 1056 frames, 2560 × 1440 and 32 Cycles samples. `--proof` does not reduce the settings saved in the scene. `--device CPU` is available; AUTO selects an available Cycles backend. Blender 5.2.2 LTS with Metal is the environment tested here.

## Render the base and connect the film

Inspect one native-quality frame first:

```sh
blender --background --factory-startup artifacts/world-v1/world.blend \
  --python-exit-code 1 --python tools/render_world_base.py -- \
  --manifest artifacts/world-v1/scene-manifest.json --frames 529
```

Omit `--frames` to render the complete base. The renderer checks scene identity, PNG dimensions and cached hashes, publishes frames atomically and records progress in `base-render-status.json`. A partial render stays marked `partial`; it cannot be assembled into a completed film. Persistent Cycles scene data is disabled to retain the earlier LOD/black-frame repair.

With local photo/font bindings prepared, the main entry point runs the remaining pipeline with one Blender process at a time:

```sh
python3 tools/build_weather_film.py --dry-run
python3 tools/build_weather_film.py
```

It builds the repository world when missing or stale, renders the base, prepares cloud assets and photo/date content, renders native weather and composes the film. The default output is `artifacts/weather-complete-v3/`. `--world-inputs` and `--world-output` select alternate caches/builds. A prepared complete base can be supplied with `--base-manifest`; `--source-blend` is an explicit historical compatibility option. See [weather rendering](weather-rendering.md).

## Preserved behavior and current limits

- Distant Earth uses the geographic texture. Exactly one regional LOD is visible; fine patches replace their parent faces and begin on the same triangles. This avoids coincident terrain surfaces during the approach.
- Globe and terrain use one seasonal clock, palette and geographic boundary feather. Four seasonal parameter endpoints exist; only winter-to-spring imagery has been visually checked. The current NASA atlas pair is January/May, not four independently sourced seasonal atlases.
- Route tails fade over 0.85 seconds and are also limited to 0.85 world units. Their projected geometry retains road bends and tracks local refinement.
- A flag appears on first arrival, animates with wind and remains visited. During the final panorama pennants turn toward the camera and scale to a nominal 54-pixel width at 2560 pixels.
- Weather discovers `tc.place_id`, `tc.role` and Earth-coordinate metadata in the new scene. Historical name lookups remain a compatibility fallback.
- The saved-scene proofs, native 1440p route check and weather scene checks validate the migrated implementation. They do not constitute a new complete movie or user approval of continuous motion. The new v3 MP4 has not been rendered.
- Presentation and encoded-film checks still target the six-stop, 24 fps, 1440p treatment. Arbitrary aspect ratios, worldwide input preparation, a persistent service queue and an editing UI remain future work.
