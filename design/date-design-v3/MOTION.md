# The Traveller's Almanac: date rotation

Direction A was selected with a request for rotating dates. The historical native sample is **8 seconds, 2560 × 1440, 24 fps**. Current presentation source uses Fraunces and Space Grotesk; regenerate the sample to replace historical mixed-language copy.

Three cached terrain stills provide composition backgrounds with crossfades. Date motion comes from a real Blender scene. This is a focused date/photo study, not a replacement for geographic travel.

## Sequence

| Time | Content |
| --- | --- |
| 0–2.2 s | Salzburg, 2026.01.24 |
| 2.2–3.0 s | Last day digit 4→5; switch to Hallstatt |
| 3.0–5.2 s | Hallstatt, 2026.01.25 |
| 5.2–6.0 s | Month digit 1→2 and day 25→01; switch to Neuschwanstein |
| 6.0–8.0 s | Neuschwanstein, 2026.02.01 |

Eight independent digit slots separate year, month and day. Old glyphs roll upward along an arc while new glyphs enter from below, tilting, compressing and receding near the mask edges. Each transition lasts 0.8 seconds with 0.025-second stagger between changing digits. Fixed slot widths prevent a narrow 1 from moving its neighbors.

The motion borrows independent combination-lock drums without adding a mechanical housing. Large time gaps turn directly to the target digits rather than showing intermediate dates.

## Implementation

- `presentation/photos/metadata.py` reads original EXIF and preserves unknown timezone state.
- `presentation/timeline/date_wheel.py` evaluates exact dates independently of Blender; the study compiler rejects imprecise dates.
- `tools/prepare_almanac_motion.py` verifies photo hashes and generates date-free plates and high-resolution digit glyphs.
- `tools/render_almanac_motion.py` rotates transparent glyph planes around independent cylinder axes, bakes all 192 frames and reuses 41 distinct date states.
- `tools/assemble_almanac_motion.py` composes the backgrounds, dates and photo crossfades, checks stationary digit pixels and exports MP4.

The three-date study has its own timing. The complete six-stop host now consumes the same date module using actual journey arrivals; study timestamps must never be mistaken for travel timestamps.

## Run

```sh
python3 tools/prepare_almanac_motion.py
blender -b --factory-startup -P tools/render_almanac_motion.py -- --spec artifacts/almanac-motion-v1/spec.json
```

Read `manifest` from `artifacts/almanac-motion-v1/latest.json`, then run:

```sh
python3 tools/assemble_almanac_motion.py --manifest <manifest-path> --output artifacts/almanac-motion-v1/alps-almanac-date-roll-8s-1440p.mp4
```

Historical local playback: <http://localhost:3002/api/projects/alps-loop/preview/assets/alps-almanac-date-roll-8s-1440p.mp4>.

## Historical verification

- 27 behavior/pixel tests passed, including eight exact-date checks.
- Every year crop in the native date pass was pixel-identical.
- During 24→25, month and day-tens crops stayed identical; the final day digit had 19 distinct poses.
- All 192 encoded frames decoded successfully with no black interval; encoded motion samples were inspected.
- Originals, quarter-level visits, V12 terrain and the existing production film were unchanged.

Historical video SHA-256: `6ea9927a68ba688e71082674315387ca01d280f933494e88569dcf468cee0783`.
