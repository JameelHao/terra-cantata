# Public Alps source snapshots

These are public geographic and weather inputs, not personal travel recordings or photographs. Every file is pinned by byte count and SHA-256 in [the asset manifest](../../presets/world/assets.v1.json). DEM tiles and NASA images are committed under `world/` with Git LFS; run `git lfs pull` after cloning. Generated meshes and season fields are not committed: `tools/prepare_world_data.py --rebuild` regenerates them (see [world building](../../docs/world-building.md)).

| Files | Source and attribution |
| --- | --- |
| `countries.geojson`, `lakes.geojson` | Natural Earth: 1:50m admin-0 countries and 1:10m lakes. [Public-domain data](https://www.naturalearthdata.com/about/terms-of-use/). |
| `panorama/osm-lakes-merged.json`, `panorama/nominatim-*.json` | Lake boundaries from OpenStreetMap and Nominatim snapshots. © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). |
| `production-v11/road-*.json`, `route-sources.json` | OSRM routes based on OpenStreetMap. © OpenStreetMap contributors, ODbL. The source metadata retains request URLs and endpoints. These illustrate road connections; they are not the traveller's GPS tracks. |
| `panorama/dem/manifest.json`, `production-v11/dem-z11/manifest.json` | Tile indexes for [Mapzen/AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/). Source and derived-data attribution follows that dataset. |
| NASA images referenced by the asset manifest | NASA Earth Observatory Blue Marble Next Generation, January and May 2004. The exact acquisition URLs and checksums are in the manifest. |
| `world/assets/**/*.png`, `world/assets/cinematic/*.jpg` | The DEM tiles and NASA images above, laid out like the local data root. |
| `gazetteer/localities-alps.tsv.gz` | Populated places (feature class P: PPL, PPLA–PPLA5, PPLC) inside the Alps coverage from the [GeoNames](https://www.geonames.org/) country dumps of AT, CH, DE, IT, FR, SI, LI, MC, HR, CZ, HU, SK, BA, SM and VA, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Alternate names are kept for places of 1000 inhabitants or more, Latin script only. Used offline to name places and to check recognized ones. |
| `weather/*-ifs.json` | Historical ECMWF IFS model data from [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| `weather/*-geosphere.json`, `weather/geosphere-hourly-metadata.json` | Station observations and metadata from [GeoSphere Austria](https://data.hub.geosphere.at/), CC BY 4.0. |

Normalization removes unused Chinese-language metadata and keeps the geometry used by the original scene. Road responses retain route coordinates and distance; unused waypoints and step responses are excluded. Geometry is not translated or simplified by this normalization. These source datasets retain their respective terms rather than inheriting a repository code license.

Folder names such as `production-v11` are stable geographic cache paths retained for verification. They do not import or execute an old project. The full preparation and scene-construction implementation lives in this repository; see [world building](../../docs/world-building.md).
