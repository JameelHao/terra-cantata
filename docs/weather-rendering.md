# Complete weather rendering and the six-stop film

The latest code connects cloud formation, parting and spatial departure to the repository-built globe and six-stop route. It preserves the opening, flight timing, fading terrain trail, flags, photographs and date wheel. The suite has 101 passing tests, project contracts and native Blender integration checks. **The revised complete MP4 has not yet been rendered.** Historical v1 films remain available.

All current repository copy and generated presentation text are English. Existing videos retain historical copy. Re-prepare after changing labels, fonts or presets so input fingerprints match; do not treat an old spec as the new English build.

## Build

```sh
python3 tools/build_weather_film.py
```

After [geographic preparation](world-building.md), the default builds the journey sequentially: world construction from empty Blender → complete base frames → missing cloud assets → project/media preparation → dates and photo cards → native Cycles weather → composition → full decoding and checks. A verified unchanged world and complete base can be reused. One Blender worker runs at a time.

Default world output: `artifacts/world-v1/`. Default film output: `artifacts/weather-complete-v3/`.

- `terra-cantata-full-1440p.mp4`: 2560 × 1440, 24 fps, 1462 frames, 60.917 seconds.
- `weather-anthology-1440p.mp4`: optional historical eight-family, 44-second demonstration. Use `--kind gallery`, or `--kind both` with the journey. New bank choreography applies to the journey; the anthology retains its historical curtain treatment.
- `verification-journey.json`: encoded format, decoding, black frames, dates, timing, persistent weather, route and ending checks. Building both outputs creates `verification.json`.
- `spec.json`, native manifests and composition audits: input digests, frame mapping and render settings.

`--prepare-only` requires a complete base and cloud assets, then writes a spec without starting Blender. `--dry-run` prints commands even before a spec exists and runs nothing. `--skip-prepare` resumes a frozen prepared spec. `--output` selects another directory; the preparer refuses to overwrite a historical v1 spec. Native frames use content fingerprints. Identical date, artwork and photo-card inputs can reuse verified caches. A failed Blender process returns a failure exit code and is not automatically restarted in a loop.

## Local prerequisites

`.local/asset-bindings.json` maps the example's photo asset IDs to original files. The current journey preparation does not read its historical `legacy_root`. `.local/world/world-inputs.json` describes verified geography and the frozen scene plan; the built scene and base frames belong to the repository's `artifacts/` tree. `--base-manifest` can explicitly select an existing complete base, and `--source-blend` supports a historical manifest without a source path.

Font files `Fraunces.ttf`, `Fraunces-Italic.ttf` and `SpaceGrotesk.ttf` must exist in `.local/date-design/fonts/`. The preparer generates its own date glyphs; an old almanac study spec is no longer required. Photographs, local bindings, font downloads and generated assets are not committed.

Cloud banks default to `artifacts/cloud-choreography-v2/sprites/manifest.json`; `--cloud-sprites` can select another manifest. A complete build generates missing assets first, while `--prepare-only` requires them to exist. Only the optional historical anthology needs both `terrain-weather-v2` whole-frame curtain layers. The new journey uses independent banks instead.

A native scene check without rendering images:

```sh
blender --background --factory-startup artifacts/world-v1/world.blend \
  --python-exit-code 1 --python tools/render_weather_world.py -- \
  --spec artifacts/weather-complete-v3/spec.json --group journey --check-only
```

`scene-check.json` covers formation, photo hold and departure for all six visits, verifying native actors, world anchoring and provenance. It produces no MP4 or rendered frames and does not write the original scene.

For migration diagnostics before all base frames exist, `tools/prepare_weather_complete.py --allow-partial-base --output artifacts/world-integration-check` can generate a check-only spec. It is marked incomplete; normal movie assembly refuses it. This option is not a shortcut for producing a final film.

## Modules

| Module | Responsibility |
| --- | --- |
| `weather/library.py` | Five states, 20 directed changes and explicit first entry |
| `weather/sequence.py` | Preserve flights/ending, extend holds, schedule weather and photos |
| `weather/cloud_choreography.py` | Independent spatial entrance, opening and exit cues |
| `adapters/blender/weather.py` | Native cloud volumes, rain/snow and weather light |
| `adapters/preview/weather.py` | Shafts, cloud shadows, haze and near precipitation |
| `adapters/preview/cloud_choreography.py` | Independently moving 2D banks |
| Photo/date renderers | Consume host timing and produce reusable native presentation passes |
| `tools/assemble_weather_complete.py` | Compose layers and audit each source frame |

RendererBindings associates effect types with concrete handlers. Replacement preserves role, space and layer contracts. Blender hides absent instances on every evaluation; the 2D adapter rebuilds its layers, so reverse seeks and plan changes do not leave old precipitation behind. Optional normalized `protected_regions` come from the host. Independent weather scenes have no implicit photo area.

The Blender adapter reads the new scene's Earth coordinates and stable `tc.role`/`tc.place_id` properties. Legacy light/object names remain compatibility fallbacks. The core and 2D effects do not depend on place names. Another terrain requires matching surface, orientation and depth coverage. The browser editor and persistent server queue remain unimplemented.

## Film behavior

- Como and Salzburg are user-confirmed overcast; Hallstatt retains overcast art direction. German snowfall is confirmed. Turin partly cloudy and Lake Maggiore sunny are design choices. Historical v1 incorrectly depicted Como as sunny and is retained as a previous version.
- Rain appears only in the independent demonstration, not as an invented travel observation.
- The first visit uses explicit entry rather than assuming prior rain or snow.
- After arrival, wait about 0.35 seconds, then begin 2D atmosphere. Native weather follows its lead. Photos wait for both the weather and cloud reveal gates.
- Same-weather arrivals keep weather continuity while allowing a new arrival curtain. A photo change alone does not replay it.
- Sunny holds retain shafts and small native terrain clouds. Near 2D precipitation is distinct from native distant particles.
- Dates come from the six original EXIF records. Only changed digits rotate; 2026 stays fixed during later month/day changes.
- Globe approach, winter/spring change, flags, terrain-following short trails and all 96 closing panorama frames come from the repository-built animated Cycles base, following the independent reference cues.

## Render quality and limits

Terrain, lakes, flags and camera use the repository's 1440p, 32-sample Cycles base. New native weather uses 1280 × 720 RGBA, 16 samples, Cycles/Metal and GPU denoising at 24 fps for the journey. World construction discovers available Cycles devices, but the current weather adapter is still Metal-specific. Historical v1 used eight weather samples. The anthology uses 12 fps native weather with premultiplied-alpha interpolation; 2D treatment and encoding remain 24 fps.

Cloud paths project through the fixed arrival reference camera into real Earth coordinates. Later camera movement produces parallax rather than pinning clouds to screen pixels. Six independently moving foreground banks can cross photo edges; the old whole-frame curtain is suppressed in the new journey.

Each destination samples a 64 × 64 local depth surface from the original terrain. It acts as a holdout for mountain occlusion. Animated legacy `hide_render` values can reappear during rendering, so original geometry is removed only from the in-memory weather-pass scene, never from the source file.

The full host retains the approved base terrain lighting. Weather lights shade new clouds and particles, while 2D shafts/shadows supply atmosphere. This does not recompute dynamic physical cloud shadows over the original terrain or fully relight the terrain. Avoid adding mismatched shadow-catcher shading a second time.

Broad cloud regions receive premultiplied-RGBA alpha cleanup for stochastic volume-edge noise. Fine rain, snow, terrain, photographs and type retain their own sharpness. The 2D curtain uses declared native cloud-bank assets and never replaces actual terrain volumes.

The films are currently silent. Audio can be added as a separate module.

## Verify

```sh
python3 -m unittest discover -s tests -q
python3 tools/review_weather_complete.py
```

The suite covers directed transitions, 2D leads, first entry, continuity, plugins, seeking, reconciliation, photo windows, spatial clouds and full-route integration. Route regression checks reject a fixed ground image in place of the animated source or weather covering a geographic flight. Photos cannot precede their reveal gates.

After rendering, verify full MP4 decoding, luminance, year pixels, native-cloud alpha and the complete ending. Source/actor checks alone do not establish final visual quality; the user must review the motion.

## Historical v1 results

- Full film: 1462 frames, 60.916667 seconds; SHA-256 `fc3709bd7c914088891befd435ae68f1d2593fbd22732ed7de707e0fc0b186c3`.
- Anthology: 1056 frames, 44 seconds; SHA-256 `41f8c6d76a8b528e9f80c327b18beb2619a791c2f1669154458d18297c4d25e0`.
- Both local preview links returned HTTP 206 with byte-range support.
- All 96 closing frames remained, 2026 year pixels stayed fixed, and no black frames were found.
- Independent weather composition was checked without access to photo cards, album dates or layout assets.

Those reports describe historical outputs, not an English rerender or visual approval of the new cloud choreography.
