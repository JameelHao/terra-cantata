# Automation standards v1

Status: **standard; intake is implemented by `tools/intake_photos.py` (capture-time inference from daylight, rule 4, and near-duplicate detection are not yet), weather and pipeline jobs are not yet.** This document fixes the contracts for the three steps that turn a folder of photographs into a film without hand-written specs:

1. **Intake** – photographs → places, visits and representative photos.
2. **Weather** – visits → historical weather evidence and a render condition.
3. **Pipeline** – a job → staged, cached, verifiable artifacts.

The local command and a future web service implement the same contracts. Schemas live in `contracts/`, synthetic conforming examples in `examples/standards/`, and `tools/check_contracts.py` validates both, including the cross-reference rules below. Existing tools keep working; they migrate onto these contracts as each step is implemented.

## 1. Shared rules

### 1.1 Facts, editorial choices and provenance

A project has two layers:

| Layer | Contains | Produced by |
| --- | --- | --- |
| Facts | Photos, capture instants, coordinates, places, visits, weather evidence | Intake, Weather |
| Editorial | Visit selection and order, clip timing, style, weather treatment | Pipeline `direct` stage defaults, then the user |

Every derived fact records **how it was obtained** in a `basis` field. A user decision always replaces an automatic one and is never overwritten by a later automatic run; automatic values may be recomputed freely.

### 1.2 Status

Every record that can be uncertain carries `status`:

| Status | Meaning | Effect |
| --- | --- | --- |
| `resolved` | Usable as is | — |
| `needs_review` | Usable for a draft, needs a person to confirm | Blocks the final render profile, not drafts |
| `excluded` | Deliberately left out, with a reason | Ignored downstream |

Problems are reported as `issues: [{code, severity, subject, message}]`. `severity` is `info`, `warning` (needs review) or `error` (stage cannot finish). Issue codes are stable identifiers listed in each section; messages are free text.

### 1.3 Vocabulary

- **Weather condition** (one vocabulary everywhere): `sunny`, `partly_cloudy`, `overcast`, `rain`, `snow`. These are the states of `presets/weather-library.v1.json` and of `weather/history.py`. The older observation values of project schema v0.1 map as `clear → sunny`, `rainfall → rain`, `snowfall → snow`; `fog` has no render state and stays an observation note.
- **IDs**: lowercase slugs `^[a-z][a-z0-9-]*$`, stable across runs. Photos are identified by `sha256` of the file bytes; their `id` is `photo-` + the first 12 hex digits.
- **Time**: instants are ISO 8601 with offset; zones are IANA names (`Europe/Vienna`). Dates without a time use `YYYY-MM-DD`. Durations are decimal seconds.
- **Coordinates**: WGS 84 decimal degrees, `longitude` then `latitude` in arrays, metres for elevation.

### 1.4 Determinism and privacy

- The same inputs, options and code produce byte-identical JSON: lists are sorted by a defined key, numbers are rounded as specified, and no output contains the run time except in `generated_at`, which is excluded from cache keys.
- Reports reference photos by `id` and `sha256`, never by absolute path. Local paths live only in asset bindings (`.local/`), which are never uploaded or committed.
- Photos leave the machine only for an `agent` or `cloud-vlm` recognizer the user has consented to (section 2.4); all weather lookups send no image.
- Precise coordinates of photos are kept only in the intake report. Downstream artifacts use place coordinates. A service deletes uploaded originals according to its retention policy; reports remain valid because they hold hashes.

## 2. Intake standard

Contract: [`contracts/intake-report.schema.json`](../contracts/intake-report.schema.json). Example: [`examples/standards/intake-report.json`](../examples/standards/intake-report.json).

### 2.1 Input

A set of image files (JPEG, HEIC, PNG; others are excluded with `unsupported_format`), optional album metadata (for example the gallery country of an exported album) and options:

| Option | Default | Meaning |
| --- | --- | --- |
| `camera_timezone` | none | IANA zone the camera clock was set to, when known |
| `transit_gap_hours` | 2 | A gap at least this long between consecutive photos may be a journey to another place |
| `locality_snap_km` | 20 | Photos outside any locality (summits, lakes, viewpoints) snap to the nearest locality within this distance |
| `min_long_side_px` | 1600 | Smaller photos cannot be representative |
| `recognizer` | `agent` | Place recognizer backend (section 2.4); `none` disables visual recognition |
| `coverage` | `alps-v1` | Terrain coverage the places must fall inside |

These defaults follow the observed travel pattern: one or two places a day, with journeys of two to four hours between them (for example Salzburg at noon and Munich from 16:30 on the same day), while one stop may spread over ten kilometres of viewpoints (Chamonix and the Aiguille du Midi).

### 2.2 Per-photo extraction

For each file: `sha256`, byte size, pixel `width`/`height` after EXIF orientation, `orientation` (`landscape` when width ≥ height), and the EXIF fields `DateTimeOriginal` (36867), `OffsetTimeOriginal` (36881), `GPSLatitude`/`GPSLongitude` with their reference tags, `GPSAltitude`, `Make`, `Model`. Exported albums often strip GPS; intake must work without it.

**Capture instant** – the first rule that applies sets `captured.basis`:

1. `EXIF.OffsetTimeOriginal` – wall time + offset.
2. `gps_timezone` – the zone at the photo's own GPS position, when no offset exists. Valid only if the camera clock followed local time, so it is `needs_review` unless it agrees with rule 3 or 4.
3. `provided_camera_timezone` – the `camera_timezone` option.
4. `daylight_inferred_offset` – one constant clock offset per camera (`Make` + `Model`), inferred once the places are known: the whole-hour offset that puts the largest share of that camera's photos between local sunrise and sunset at their places (ties: the smaller absolute offset). It requires at least 10 photos and a share of at least 90 %, and is always `needs_review` with issue `camera_offset_inferred` – one question per camera ("was the camera clock on China Standard Time?"). Typical case: a camera left on UTC+8 records Alpine daylight between 16:00 and 02:00.
5. Otherwise `captured` holds only the wall time and `basis: "wall_time_only"`; the photo is `needs_review` with issue `capture_time_unresolved`.

Daylight-saving gaps and folds are errors per photo (`capture_time_ambiguous`), never guessed. Rules 1 and 3 are `weather.history.capture_time`, which intake reuses. Photos without any capture time are `excluded` (`missing_capture_time`); byte-identical files are reported once, later copies `excluded` (`duplicate_file`).

### 2.3 Segments

Order photos by local capture time (wall time when unresolved), ties by `sha256`. A new **segment** starts at a new local day or after a gap of at least `transit_gap_hours`. A segment is the unit of place assignment: it normally covers one place, and its photos vote together (2.5).

### 2.4 Place recognizer

A recognizer proposes where a photograph was taken from its content. It is a pluggable backend with one interface:

```python
recognize(image_bytes, context) -> list[Candidate]
# context: local capture time, album country, the segment's other resolved places, trip region
# Candidate: name, locality, country, longitude, latitude, confidence (0–1),
#            kind ("landmark" | "townscape" | "landscape"), evidence (one sentence)
```

| Backend | Runs | Cost | Photos leave the machine |
| --- | --- | --- | --- |
| `agent` (default) | The coding agent driving the repository (Claude Code, Codex) looks at previews and writes answers; see [agent recognition](agent-recognition.md) | Included in the agent | Yes – previews reach the agent's hosted model, so it needs `recognizer_consent` |
| `local-vlm` | An open-weight vision-language model on the user's machine or the service's own GPU (not implemented) | Free | No |
| `cloud-vlm` | A hosted vision model (for example Claude) | Paid per image | Yes – only with the user's explicit consent, recorded as `options.recognizer_consent` |
| `none` | – | – | – |

Rules:

- Each result is cached by `(photo sha256, backend, model id, prompt version)` and stored in the report as `recognition`, so a rerun is deterministic and free.
- Recognize at most 3 photos per segment, choosing landmark-like photos first (the highest-scored representative candidates, 2.6); the other photos follow the segment vote.
- Candidates are reverse-matched to a gazetteer locality (GeoNames populated places in the coverage, `data/alps/gazetteer/`); a candidate whose coordinates are more than 25 km from its named locality is discarded as inconsistent.
- The model's free text never becomes a fact by itself: `evidence` is kept for review only.

### 2.5 Places

Each segment receives one place, from the first source that applies (`place_basis`):

1. `gps_cluster` – the segment's GPS photos: the gazetteer locality containing the most of them; photos outside any locality snap to the nearest one within `locality_snap_km`.
2. `visual_landmark` – a recognized `landmark` candidate with confidence ≥ 0.85.
3. `visual_vote` – the locality with the highest summed confidence over the segment's candidates, if its sum is ≥ 0.6 and at least twice the runner-up. `needs_review`.
4. `segment_neighbour` – a segment without its own result between two segments of the same place on the same day takes that place. `needs_review`.
5. `user_assigned` – set by the user; always wins on rerun.

Otherwise the segment has no place (`place_unresolved`). Album metadata only constrains: a candidate outside the album's country is discarded. Places are localities: two segments with the same gazetteer locality are the same place, and a landmark belongs to the locality that contains it or lies within `locality_snap_km` (Neuschwanstein and Hohenschwangau → Schwangau; the Aiguille du Midi → Chamonix). The place `id` is the slug of the English locality name, with `-2`, `-3` on collisions; its coordinates are the locality's, rounded to 5 decimals.

### 2.6 Visits and representative photo

A **visit** is a maximal run of consecutive segments with the same place; consecutive days at one place form one visit (two days in Chamonix), and returning after another place starts a new visit (Vienna, Graz, then Vienna again). A visit stores `start`/`end` (first and last capture), `date` (local date of the first capture), `date_precision`, `photo_ids` (capture order) and `representative_photo_id`. Visit IDs are `<place-id>-<YYYYMMDD>`, with `-2` for a second visit starting the same day. `visit_order` lists visits by `start`.

The representative photo is the highest score among the visit's usable photos, ties by `sha256`:

| Criterion | Score |
| --- | --- |
| Recognized as `landmark` of the visit's place | +3 |
| Landscape orientation | +2 |
| Long side ≥ `min_long_side_px` | +2 (otherwise ineligible if any eligible photo exists) |
| Capture time closest to the visit's median capture time | +1 |
| Not a near duplicate of a higher-scored photo (perceptual hash distance > 6) | required |

`representative_basis` is `intake_score_v1` or `user_selected`.

### 2.7 Intake issue codes

`unsupported_format`, `unreadable_file`, `duplicate_file`, `missing_capture_time`, `capture_time_unresolved`, `capture_time_ambiguous`, `camera_offset_inferred`, `missing_gps`, `recognition_low_confidence`, `place_unresolved`, `outside_coverage`, `no_eligible_representative`.

### 2.8 Output


The intake report contains `photos`, `segments`, `places`, `visits`, `visit_order`, `region` (the bounding box of all places, expanded by 0.25°, inside the coverage) and `issues`. It is the facts layer of a project. Project schema v0.2 will import it unchanged and adds `when.basis: "photo_exif"` (v0.1 only allows `user_confirmed`) and the unified weather vocabulary.

## 3. Weather standard

Contract: [`contracts/weather-evidence.schema.json`](../contracts/weather-evidence.schema.json). Example: [`examples/standards/weather-evidence.json`](../examples/standards/weather-evidence.json).

### 3.1 Request

One request per visit: the place coordinates, the visit `date`, and the place's IANA zone (`destination_timezone`, from an offline timezone lookup of the place). The canonical request URL (sorted query) is hashed; the response is stored content-addressed and recorded with `request_sha256` and `response_sha256`, so evidence can be re-derived offline. Committed public responses live in `data/<region>/weather/`.

Providers are listed in `provider.id`; all are free:

| Provider | Data | Licence | Use |
| --- | --- | --- | --- |
| `copernicus-era5` (default) | ERA5 hourly single levels from the Copernicus Climate Data Store (free account and API key) | Copernicus licence: free, commercial use allowed with attribution | Local and service |
| `open-meteo-archive` | Open-Meteo's historical archive (ERA5 and ECMWF IFS hourly data), no key | Free tier non-commercial only | Local development and the committed Alps responses |

The licence is stored in `provider.license` and `provider.commercial_use`; a service refuses providers whose `commercial_use` is not `allowed`. ERA5 has a grid of about 31 km and is published with a delay of about five days: visits newer than that get `outside_archive_range` and stay `needs_review` until a rerun.

### 3.2 Sample selection

- When the representative photo's capture instant is resolved: the reanalysis hour containing that instant (`selection: "capture_hour"`), exactly as `weather.history.model_sample`.
- Otherwise: the daytime summary (`selection: "daytime_mode"`), the most frequent condition among the local hours 10:00–16:00, ties broken in the order `snow`, `rain`, `overcast`, `partly_cloudy`, `sunny`. It is `needs_review` (`capture_time_unresolved`).

### 3.3 Classification

Each sample records the rule it used in `classification`:

- `era5_cloud_precip_v1` (ERA5 variables): `snow` when `snowfall_water_mm` ≥ 0.1; otherwise `rain` when `precipitation_mm` ≥ 0.2; otherwise by total cloud cover in oktas (`cloud_cover / 100 × 8`, rounded half up): 0–2 → `sunny`, 3–5 → `partly_cloudy`, 6–8 → `overcast`.
- `wmo_code_v1` (providers that report WMO weather codes): `0, 1 → sunny`, `2 → partly_cloudy`, `3 → overcast`, `51–55, 61–65, 80–82 → rain`, `71–77, 85–86 → snow` (`weather.history.wmo_condition`). Snowfall reported as snow depth is not converted: `snowfall_water_mm` stays null. Other codes (fog, hail, thunderstorm) give no candidate (`unsupported_weather_code`) and need review.

### 3.4 Resolution order

The first available source decides `condition`, in this order, and its `basis` is recorded:

1. `user_confirmed` – the user stated it.
2. `photo_inference` – a person judged it from the photograph.
3. `photo_model_inference` – the place recognizer's backend (section 2.4, same consent rules) judged the visible sky of the representative photo, with confidence ≥ 0.8. The photo shows the actual sky at that spot, which the 31 km reanalysis grid cannot.
4. `historical_model_estimate` – the classified sample.

`excluded_conditions` (for example "not sunny") are honoured by all sources. When a lower source disagrees with a higher one, `evidence_disagreement: true` and an issue `evidence_disagreement` (warning) are recorded; the higher source still wins. Without any source the visit is `needs_review` and `render_allowed: false`. This is `weather.history.resolve_weather`.

### 3.5 Render treatment

The condition selects the weather-library state of the same name. Art direction (`profile_id`, cloud overrides) is editorial and lives in the project's clips with `basis: creative_override`, never in the evidence. The final render profile requires `render_allowed: true` for every visit in the sequence; drafts may render `needs_review` visits with their candidate condition.

### 3.6 Weather issue codes

`request_failed`, `outside_archive_range`, `incomplete_hours`, `unsupported_weather_code`, `capture_time_unresolved`, `evidence_disagreement`, `no_weather_evidence`.

## 4. Pipeline standard

Contracts: [`contracts/render-job.schema.json`](../contracts/render-job.schema.json) and [`contracts/job-event.schema.json`](../contracts/job-event.schema.json). Examples: [`examples/standards/render-job.json`](../examples/standards/render-job.json), [`examples/standards/job-events.jsonl`](../examples/standards/job-events.jsonl).

### 4.1 Stages

| Stage | Input | Output | Needs Blender |
| --- | --- | --- | --- |
| `intake` | Photo set, intake options | Intake report | No (the `local-vlm` recognizer uses the GPU) |
| `weather` | Intake report | Weather evidence | No |
| `direct` | Facts, editorial overrides, style | Project v0.2 and compiled render plan | No |
| `world` | Region, coverage data | Saved world scene | Yes |
| `render` | Plan, world scene, frame range | Native frames and frame manifest | Yes |
| `assemble` | Frames, photos, fonts | Video | No (FFmpeg) |
| `verify` | Video, plan | Verification report | No |

`direct` replaces hand-written specs: it selects all resolved visits in `visit_order`, applies the style's default timing and seasons, and records every default it applied, so the editor can show and override it.

### 4.2 Job

A job names the inputs, the stages to run (`until`), the render `profile` (`draft` or `final`), and an optional frame range. Paths are workspace-relative. A job never reads or writes outside its `workspace` and the read-only asset `library`; a stage that would write elsewhere fails with `write_outside_workspace`.

### 4.3 Cache keys and artifact layout

```text
<workspace>/
  job.json
  events.jsonl
  <stage>/<key12>/manifest.json   # one directory per distinct input
  <stage>/latest.json             # {"key": "<key>", "manifest": "<stage>/<key12>/manifest.json"}
```

`key = sha256(stage, stage contract version, canonical JSON of the stage inputs including upstream artifact keys, digests of the code files the stage uses)`. A stage whose key already has a `complete` manifest is skipped (`stage_skipped`). Partial files use a `.partial` suffix and are renamed on completion, so an interrupted job resumes. Every manifest records `status`, `key`, `inputs`, `outputs` (relative path, `sha256`, bytes) and `tool_versions`.

### 4.4 Frame ranges and parallel rendering

Frames are zero-based, intervals half-open `[start, end)`. Because the plan evaluates every frame from absolute time, `render` may run as several jobs over disjoint ranges of one key; their frame manifests are merged by frame number. Rendering is not bit-reproducible across runs on GPUs: verification compares against plan facts and integrity checks, not earlier pixels.

### 4.5 Events

Each line of `events.jsonl` is one event: `job_started`, `stage_started`, `progress` (`done`, `total`), `stage_skipped`, `stage_completed`, `needs_review` (with issues), `stage_failed` (with `error.code`), `job_completed`, `job_failed`. `seq` increases by one from 0. The local command prints them; a service streams them to the client.

### 4.6 Error codes

`invalid_job`, `missing_input`, `write_outside_workspace`, `needs_review_blocks_final`, `outside_coverage`, `blender_unavailable`, `blender_failed`, `ffmpeg_failed`, `verification_failed`, `cancelled`.

### 4.7 Programmatic interface

```python
plan(job) -> list[StagePlan]            # dry run: keys, skipped/needed, no side effects
run(job, on_event=None) -> JobResult    # executes stages up to job.until
```

The command line maps one-to-one: `terra make PHOTOS --workspace DIR [--until STAGE] [--profile draft|final] [--frames START:END] [--dry-run]`.

## 5. Versioning

Each contract has its own `schema_version`. Additive optional fields keep the version; any change to required fields, meaning or vocabulary increments it, and the pipeline includes contract versions in cache keys. Examples in `examples/standards/` are synthetic and must stay free of personal data.
