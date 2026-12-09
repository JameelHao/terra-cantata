# Photo dates and typography: design studies

**Direction A, The Traveller's Almanac, is selected.** Its independent date-rotation study is documented in [MOTION.md](MOTION.md). The three directions below preserve the design comparison. The previous mechanical quarter panel passed behavior tests but was rejected visually; technical validation is not design approval.

The static studies combine six original photographs, their capture dates and cached Blender terrain in 18 images at 2560 × 1440. A local page compares the results. The current source and newly generated studies use English copy and Latin typography; old images and videos are historical outputs.

## Directions

| Direction | Typography and composition | Tradeoff |
| --- | --- | --- |
| A — The Traveller's Almanac | Fraunces dates and italic place names, Space Grotesk metadata, ivory photo borders; compact year/month and a large day | A travel-journal character with clear dates. Travel shots need the compact form. |
| B — Swiss Field Index | A complete date in Space Grotesk, fine rules, vermilion marker and crisp photographs | The clearest informational treatment. |
| C — A Photographic Journal | Bodoni Moda contrast and italics, warm type and a darker map | Emphasizes photographs and places, but must be compared against the preferred pale terrain. |

Photos retain their original aspect ratios. Long names shrink to a declared maximum width. Neuschwanstein and the portrait Turin photograph are explicit layout cases. The pale wash in A and dark treatment in C are temporary composition treatments, not new Blender lighting.

## Date evidence

| Photograph | Camera date | Recorded time |
| --- | --- | --- |
| Como | 2025-12-07 | 23:02:33 |
| Salzburg | 2026-01-24 | 21:40:58 |
| Hallstatt | 2026-01-25 | 17:13:45 |
| Neuschwanstein | 2026-02-01 | 20:39:06 |
| Turin | 2026-05-16 | 22:21:12 |
| Lake Maggiore | 2026-05-17 | 18:15:26 |

All dates come from `EXIF.DateTimeOriginal` and match the user-confirmed quarters. Generation verifies the originals against project SHA-256 records. [photo-dates.json](photo-dates.json) records the evidence. None of the six files has `OffsetTimeOriginal`; use the recorded calendar date without inferring a timezone or substituting download/file modification time.

One photo does not establish the start and end dates of a whole visit. Quarter-level visits and the V12 timing baseline stay separate. Future media records should expose traceable capture dates and allow camera-date corrections. Missing dates fall back to confirmed precision rather than invented days.

## Motion constraints

- Year, month and day have independent fixed digit slots. Unchanged digits and separators stay still.
- `2026.01.24 → 2026.01.25` changes only the last day digit. Year boundaries change only the digits whose values differ.
- Use independent combination-lock motion without a heavy mechanical casing or glass border. The native sample settles within 0.8 seconds so tilt and curved movement remain visible.
- Long gaps jump directly between the actual dates instead of counting through invented intermediate dates.
- Keep a compact upper-left date during travel; expand the place and photo treatment after arrival.
- Exact date state and EXIF reading are separate modules, with deterministic random-access evaluation.

## References and fonts

- [Cereal City Guides](https://www.studiofaculty.com/work/cereal-city-guides/): photo proportions, spacing and consistent information placement; no proprietary artwork or fonts were copied.
- [Cereal Magazine](https://www.studiofaculty.com/work/cereal-magazine/): type hierarchy and photo-led composition.
- [Editorial New](https://pangrampangram.com/products/editorial-new): a serif/italic reference only; not downloaded or used.
- [Fraunces](https://fraunces.undercase.xyz/): direction A, optical size 72, weight 400, softness 25, wonky 1.
- [Space Grotesk](https://github.com/floriankarsten/space-grotesk): direction B and supporting information.
- [Bodoni Moda](https://github.com/google/fonts/tree/main/ofl/bodonimoda): direction C, weight 400 and optical size 48.

[font-sources.json](font-sources.json) records downloads, licenses and hashes. Font files, photographs, references and generated images stay in local ignored directories.

## Generate and review

Requirements: Pillow (installed by `pip install -e .`), `.local/asset-bindings.json`, cached V12 base frames, and the five declared font files in `.local/date-design/fonts/`.

```sh
python3 tools/design_date_studies.py
```

Open `artifacts/date-design-v3/date-design-v3.html` with its adjacent 18 JPG files. Select A/B/C, switch photographs, compare all three or enlarge a study. Keys 1/2/3 select a direction; arrows change the place.

Local preview: <http://localhost:3002/api/projects/alps-loop/preview/assets/date-design-v3.html>. This uses an existing file server without changing the Blender production framework.

Historical validation checked all six photo hashes/dates, all 18 canvas dimensions and text bounds, plus representative landscape, portrait and long-name layouts. Browser scripts and resources were checked; headless Chrome exited during startup, so automated interactive browser acceptance was not claimed.
