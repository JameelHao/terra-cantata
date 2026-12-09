# Asset library

The asset library makes photographs, geography and fonts reusable across checkouts, projects and machines. Every file is stored once by its SHA-256 digest, outside any repository. The project files and manifests in this repository already pin each asset by digest, so a checkout can find what it needs without machine-specific paths.

```text
~/.terra-cantata/library/
  catalog.json                                   # names, sizes and labels such as rights
  objects/7e/7e2159…4b7d/como-winter.jpg         # original file name is kept
```

Set `TERRA_CANTATA_LIBRARY` to keep the library elsewhere, such as on an external drive or in a synchronised folder. Objects are read-only and never overwritten; adding the same bytes twice is a no-op.

## What it holds

| Assets | Manifest | Rights |
| --- | --- | --- |
| Personal photographs | `examples/alps-six-stops/project.json` (`assets[]`) | Private: do not share the library publicly |
| Geography sources and prepared geometry (807 files, about 565 MB) | `presets/world/assets.v1.json` | Public sources; keep the attribution listed in the manifest. The sources are also committed (`data/alps/world/`), and derived files are rebuilt with `--rebuild` |
| Presentation fonts | `design/date-design-v3/font-sources.json` | SIL OFL 1.1 |

Rendered frames and videos are outputs, not assets; they stay in `artifacts/`. System fonts bound in `.local/presentation-fonts.json` are not added.

## Fill the library from an existing setup

```sh
python tools/asset_library.py add-project --bindings .local/asset-bindings.json
python tools/asset_library.py add-manifest --manifest presets/world/assets.v1.json \
  --from .local/world --rights public
python tools/asset_library.py add-manifest --manifest design/date-design-v3/font-sources.json \
  --from .local/date-design/fonts --rights OFL-1.1
python tools/asset_library.py verify
```

Every file is checked against its pinned digest before it is stored. A missing file is reported and the command exits with an error.

## Use it from a fresh checkout

With the library available, no `.local/asset-bindings.json` is needed:

```sh
python tools/asset_library.py status --project examples/alps-six-stops/project.json \
  --manifest presets/world/assets.v1.json --manifest design/date-design-v3/font-sources.json
python tools/prepare_world_data.py --library
python tools/asset_library.py materialize --manifest design/date-design-v3/font-sources.json \
  --to .local/date-design/fonts
```

`prepare_world_data.py --library` takes verified files from the library before trying a download. `materialize` hard-links files into place, or copies them across devices.

## How tools find photographs

`prepare_weather_complete.py` and `prepare_weather_history.py` resolve photographs through `terra_cantata.media.resolve.asset_path`:

1. A binding in `.local/asset-bindings.json` whose file exists is used first, so existing setups behave exactly as before.
2. Otherwise the library supplies the file with the registered digest.
3. The tool then verifies the digest, as it always has.

The older design studies (`design_date_studies.py`, `prepare_almanac_motion.py`, `assemble_cloud_passage.py`, `prepare_arrival_review.py`, `prepare_layered_review.py`, `review_terrain_weather.py`) still read bindings directly, because they also need the legacy V12 renders through `legacy_root`.

## Verification

The library was filled from a working setup and used by a fresh clone with no `.local` directory. All six photographs resolved with matching digests and original file names. The 807 geography files produced a `world-inputs.json` identical except for its `data_root`. The fonts matched byte for byte. World proof renders matched the original pixel for pixel, apart from Cycles' run-to-run noise on one frame (ten pixels differing by one level, as between two runs of the same code).
