# Cloud sprites

`cloud-banks-v2/` holds the four isolated Cycles cloud banks used by the 2D cloud choreography, stored with Git LFS. They were rendered by `tools/render_cloud_bank_assets.py` and are this project's own assets; `bundle.json` pins each file by SHA-256.

`tools/build_weather_film.py` installs them into `artifacts/cloud-choreography-v2/sprites/` when that directory is empty, writing the same files and manifest as the renderer, so Blender does not need to render them again. Existing files are never replaced; if the committed copies are LFS pointers, the build renders the sprites as before.
