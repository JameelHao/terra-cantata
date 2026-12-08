# Cloud formation, parting and departure

Both the 2D curtain and native 3D terrain clouds need authored formation, gathering, parting and spatial exits. Opacity changes alone are insufficient. Como and Salzburg are user-confirmed overcast: revealing content retains low terrain clouds and does not introduce sunny light shafts.

The motion study has two eight-second fixed-camera segments. Como gathers a bank; Salzburg parts staggered layers. Near clouds sweep with the wind on departure while native clouds leave through real space. The study uses real photos and the selected date treatment, but does not replace the complete route.

## Implementation

| Part | Implementation |
| --- | --- |
| Shared motion | Immutable `CloudChoreography` in `weather/cloud_choreography.py`; independent of photos and Blender, deterministic under seeking |
| 2D banks | Six independently moving far/middle/near banks with stagger, curves, size, rotation and focus; position drives entry and exit |
| Terrain clouds | `WorldWeatherRenderer.apply(..., cloud_motion=cue)` moves four native volume groups while changing altitude, scale and noise evolution |
| Depth | Project motion using the arrival reference camera into elevated Earth coordinates. Later camera motion produces parallax instead of dragging clouds along the screen. Retain terrain holdout occlusion. |
| Study lighting | Two cached terrain stills were freshly rendered with broad low-intensity sunlight and diffuse overcast environment light |
| Photos | Reveal after the curtain starts opening; near clouds can cross photo edges while native clouds remain in the map |

The native study is 24 fps, 1280 × 720, 16 samples with Cycles/Metal. Ground and final composition are 2560 × 1440. Four separate Cycles cloud-bank assets use 48 samples and premultiplied-alpha edge cleanup.

The study terrain and clouds share overcast direction, and terrain occludes clouds. The layered approach does not compute new dynamic cloud shadows on the original terrain. It is not a complete shared-lighting solve for the full film.

## Run the independent study

```sh
python3 tools/build_cloud_motion_study.py
```

Use one Blender task at a time with `--factory-startup`. Assets and native frames retain SHA-256 manifests and input provenance. Valid caches are reused. Blender exits normally at the end of a stage; it is not restarted for each frame.

Output: `artifacts/cloud-choreography-v2/cloud-motion-como-salzburg-16s-1440p.mp4`.

## Historical study verification

Seven motion tests cover the 2D lead, spatial and shape changes, native clouds persisting after the curtain clears, spatial exit, non-opacity-led motion, distinct directions, deterministic seeking and invalid timing rejection.

The historical study completed 384 native frames and a 16-second MP4. At that point 78 tests and project contracts passed. Full decoding, frame count, no black frames, overcast without beams, measured native movement, persistence and exit were verified. Encoded frames were inspected; `verification.json` records the checks. Technical validation does not replace the user's visual review.

Historical SHA-256: `eb50a9eff19d037f6b90b54c57114f321b41f3fb78cc2153ed3e27369d183818`. [Local playback](http://localhost:3002/api/projects/alps-loop/preview/assets/cloud-motion-como-salzburg-16s-1440p.mp4). This fixed-camera study cannot substitute for a film containing geographic travel.

## Complete-route integration

`compile_journey(..., cloud_choreography=True)` attaches a cloud presentation cue to arrival without fabricating weather changes. Como gathers clouds, Salzburg parts them, Hallstatt gathers, Neuschwanstein gathers into snow, and Turin/Lake Maggiore part the banks.

The compositor reads the original animated world frame for every output frame. Flights, speed and route trails remain intact. About 0.35 seconds after arrival, 2D clouds lead; native 3D formation follows. Photos wait for both weather and curtain gates. Spatial exits finish before the next flight. All 96 closing panorama frames and visited flags remain. Unchanged date and photo passes can be reused after hash verification.

Seven integration regressions brought the suite to 85 tests. Native Blender setup was checked at 18 states across six stops, including cloud presence, snow and reference-camera anchoring, without rendering images or writing the original `.blend`. Full integration code is complete; the new MP4 and visual acceptance remain pending.

Current source uses English captions. Prepare again after a language or preset change so the spec and cache fingerprints match, then render:

```sh
python3 tools/build_weather_film.py --prepare-only
python3 tools/build_weather_film.py --skip-prepare
```
