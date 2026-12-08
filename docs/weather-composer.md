# Composable weather and directed transitions

The independent core, ten Blender/Cycles and 2D handlers, first-entry behavior, six-stop host and rendering pipeline are implemented. The historical 61-second film and 44-second anthology are complete. New [cloud choreography](cloud-choreography.md) is connected to the complete route in code; Como and Salzburg are overcast. The integration passed 85 tests and native scene setup checks. The revised complete film still needs rendering. See [rendering and limitations](weather-rendering.md).

The weather system takes previous weather, target weather, trigger time and a seed. It returns per-frame effect parameters and presentation signals without reading photos, EXIF, location lists, captions or album layouts. The same core can serve a travel film, map, photograph presentation or independent scene.

## Concepts

| Concept | Responsibility | Example |
| --- | --- | --- |
| EffectType | Visual capability, version, role, parameters, space, layer and required renderer capabilities | Light shafts, cloud shadows, volumes, native rain, near snow |
| Component | An instance with a stable ID, strength, parameters and seed | Ridge and valley cloud instances of one type |
| State | Sustained effect combination | Sunny = native small clouds, sunlight, 2D shafts and light haze |
| Recipe | Directed order, effect tracks, pulses and content timing | Sunny→rain gathers clouds before rain; rain→sunny clears rain before opening light |
| RendererBindings | Bind declared types to concrete implementations | Replace a shaft style without rewriting a transition |

```mermaid
flowchart LR
    A[Source and target weather] --> R[Directed recipe]
    E[Effect instances and registry] --> R
    R --> P[Deterministic frame plan]
    P --> W[Blender adapter]
    P --> C[2D adapter]
    P --> S[Content and settled signals]
    S --> H[Photos, titles or another host]
```

## Composition and replacement

- An effect type may have multiple instances. Adding `ridge.clouds` does not restart `terrain.clouds`.
- Register a type and use `replacements` to change an instance's implementation. Replacement must preserve role, space and layer and support the existing parameters.
- `disabled` can remove optional instances such as auxiliary haze. Required roles and the 2D/3D state contract still apply.
- Photos are optional signal consumers. `content_ready` permits new content to enter; `weather_settled` indicates the sustained state. The core does not edit images.
- Modular effects are not necessarily independently renderable transparent layers. Volume lighting, terrain occlusion and shadows need appropriate shared 3D solving; 2D layers follow declared composition order.

`content_ready` does not automatically hide existing host content. On plan changes, adapters reconcile instance IDs and hide absent objects. RendererBindings handles type binding and dispatch; adapters create and retire scene instances.

## Sustained states

| State | Native 3D | 2D |
| --- | --- | --- |
| Sunny | Few drifting terrain clouds and directional light | Two or three persistent soft shafts with gentle modulation |
| Partly cloudy | Sparse groups and local occlusion | Shafts and shadows move through cloud gaps |
| Overcast | Low clouds and diffuse light with readable ridges | Soft haze and slow cloud shadows |
| Rain | Low clouds and terrain-depth-aware rain | A few near streaks and humid atmosphere |
| Snow | Fine native flakes and cool clouds | Sparse larger soft flakes and cool atmosphere |

A sustained state has no automatic expiration. Weather lasts until a new weather instruction or an explicit host departure. A photo change does not replay a transition. Ground snow and snow lines remain the season module's responsibility.

## Directed recipes

Five states have 20 directed changes plus `continue` for unchanged weather. The target determines settled coverage, light and precipitation; the recipe determines how it develops. Durations below describe the change, followed by an indefinite hold.

| Recipe | Directions | 2D lead | Subsequent 3D action | Duration |
| --- | --- | --- | --- | --- |
| `break_clouds` | Overcast/partly cloudy→sunny; overcast→partly cloudy | Part the curtain and reveal shafts | Open cloud groups and restore target light | 2.2 s |
| `gather_clouds` | Sunny→partly cloudy/overcast; partly cloudy→overcast | Sweep shadows over and narrow existing shafts | Gather clouds over ridges and soften light | 1.8 s |
| `rain_entry` | Sunny/partly cloudy/overcast→rain | Dimming where applicable, cool haze and moving shadows | Lower/thicken clouds, distant rain then near streaks | 2.6 s |
| `snow_entry` | Sunny/partly cloudy/overcast→snow | Cool haze and a few near flakes | Build mountain snow and separate depth layers | 2.8 s |
| `rain_exit` | Rain→sunny/partly cloudy/overcast | Thin foreground rain | Stop distant rain, then open gaps appropriate to the target | 2.4 s |
| `snow_exit` | Snow→sunny/partly cloudy/overcast | Wind carries near snow away | Stop distant snow, then retreat haze and restore target light | 2.6 s |
| `rain_to_snow` | Rain→snow | Retreat rain through cool haze and introduce sparse flakes | Brief native rain/snow overlap before snow takes over | 2.6 s |
| `snow_to_rain` | Snow→rain | Reduce near flakes and add faster streaks | Lower clouds and exchange precipitation at independent speeds | 2.5 s |

Reverse changes have independent recipes. Rain→overcast does not create sunny shafts. Overcast→rain does not invent sunlight just to turn it off. Rain and snow use separate instances and lifetimes.

Sunny→rain, relative to trigger time:

1. 0–0.8 s: shadows cross existing light and cool haze moves with the wind; old native weather remains.
2. 0.8–1.45 s: native clouds lower and thicken, with softer weather lighting.
3. 1.2–2.6 s: distant rain develops before near streaks; the content signal opens at 1.8 s.
4. After 2.6 s: sustain rain until another command.

## Core invariants

- Every directed change declares a 2D lead before new native parameters change. Existing weather can remain during the lead.
- Every state includes both 2D and 3D. Sunny requires `sunbeams` and `terrain_clouds`.
- Time uses absolute rational intervals. Instance IDs determine stable seeds, and arbitrary seeks reproduce the same state.
- Tracks end exactly at target parameters. Unchanged weather preserves effect time rather than restarting particles or light.
- Zero-strength samples are dispatched so adapters can hide old effects. Missing handlers or capabilities fail before partial rendering.
- Compilation freezes types, versions, parameters and windows into a fingerprint. Replacements invalidate caches.

Strength is an effect contribution or emission parameter, not a whole-scene opacity multiplier. Adapters map it to scene scale and physical controls. Current particles reconstruct positions from absolute time with tapered boundaries and strength-controlled size. Rain and snow retain independent pools.

## Files and API

| File | Responsibility |
| --- | --- |
| `weather/composition.py` | Types, components, tracks, evaluation and renderer bindings |
| `weather/library.py` | State/recipe loading, replacement, disabling and compilation |
| `weather/cloud_choreography.py` | Independent arrival bank formation, parting and exits |
| `weather/sequence.py` | Arrival-host scheduling while preserving original animated travel |
| `presets/weather-library.v1.json` | Ten effects, five states, eight families and 20 routes |
| `tools/compile_weather.py` | Plan export without photographs or Blender |
| `tests/test_weather_composition.py` | Timing, persistence, plugins, capabilities and seeking |
| `tests/test_full_cloud_integration.py` | Full-route preservation, gates, native scheduling and build groups |

```python
from terra_cantata.weather.library import WeatherLibrary

library = WeatherLibrary(specification)
plan = library.compile("sunny", "rain", at=12, seed=2026)
frame = plan.evaluate(13.4)
# effects includes zero-strength samples for reconciliation.
# active_effects includes current contributions only.
# Hosts consume content_ready and weather_settled.
```

Replace a shaft implementation:

```python
from dataclasses import replace

custom = replace(library.registry.get("screen.sunbeams"),
                 id="studio.soft_sunbeams", version="2")
library.registry.register(custom)
plan = library.compile("overcast", "sunny",
                       replacements={"light.beams": custom.id})
# Bind the new type to a concrete renderer as well.
```

```sh
python3 tools/compile_weather.py --source sunny --target rain --at 12 --out artifacts/weather-library-v1/sunny-to-rain.json
python3 tools/compile_weather.py --source overcast --target sunny --out artifacts/weather-library-v1/clouds-to-sun.json
python3 tools/compile_weather.py --source sunny --target snow --out artifacts/weather-library-v1/sunny-to-snow.json
python3 -m unittest discover -s tests -p 'test_weather_composition.py' -q
```

## Host boundaries

The director owns travel, arrival, flags and trigger time. Weather does not change locations, control the map camera or rewrite observations. Precipitation recipes express capabilities; each visit still needs appropriate evidence. `compile_entry(target)` handles an unknown previous state explicitly, and `compile_journey()` connects visits.

The complete host separates arrival-cloud presentation from sustained weather. Same-weather arrivals can reveal content without inventing a weather change. Adapters share camera, wind, light, terrain depth and optional content masks. The original V12 weather intervals remain a migration reference, not the new arrival schedule.

The six-stop weather host extends the original 44-second baseline to about 61 seconds while preserving flights and the ending. Photo cards consume reveal signals. The album-free anthology exercises eight recipe families. Component editing in a browser remains future UI work.
