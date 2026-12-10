# Automation standards v1

Status: **standard, not yet implemented.** This document fixes the contracts for the three steps that turn a folder of photographs into a film without hand-written specs:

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
- Precise coordinates of photos are kept only in the intake report. Downstream artifacts use place coordinates. A service deletes uploaded originals according to its retention policy; reports remain valid because they hold hashes.

## 2. Intake standard

Contract: [`contracts/intake-report.schema.json`](../contracts/intake-report.schema.json). Example: [`examples/standards/intake-report.json`](../examples/standards/intake-report.json).

### 2.1 Input

A set of image files (JPEG, HEIC, PNG; others are excluded with `unsupported_format`) and options:

| Option | Default | Meaning |
| --- | --- | --- |
| `camera_timezone` | none | IANA zone the camera clock was set to, when EXIF has no offset |
| `place_radius_km` | 15 | Photos closer than this to a place centroid belong to that place |
| `visit_gap_hours` | 72 | A longer gap between photos at one place starts a new visit |
| `min_long_side_px` | 1600 | Smaller photos cannot be representative |
| `coverage` | `alps-v1` | Terrain coverage the places must fall inside |

### 2.2 Per-photo extraction

For each file: `sha256`, byte size, pixel `width`/`height` after EXIF orientation, `orientation` (`landscape` when width ≥ height), and the EXIF fields `DateTimeOriginal` (36867), `OffsetTimeOriginal` (36881), `GPSLatitude`/`GPSLongitude` with their reference tags, `GPSAltitude`, `Make`, `Model`.

**Capture instant** – the first rule that applies sets `captured.basis`:

1. `EXIF.OffsetTimeOriginal` – wall time + offset.
2. `gps_timezone` – the zone at the photo's own GPS position (offline timezone lookup), when no offset exists. Valid only if the camera clock followed local time; it is therefore `needs_review` unless every photo of the trip agrees with option 3.
3. `provided_camera_timezone` – the `camera_timezone` option.
4. Otherwise `captured` holds only the wall time and `basis: "wall_time_only"`; the photo is `needs_review` with issue `capture_time_unresolved`. Its local date is still usable for grouping.

Daylight-saving gaps and folds are errors per photo (`capture_time_ambiguous`), never guessed. This is the behaviour of `weather.history.capture_time`, which intake reuses.

**Position** – `gps.basis` is `EXIF.GPS`. A photo without GPS keeps `gps: null` and issue `missing_gps`; it may join a visit only by time (it lies between two photos of the same place within `visit_gap_hours`), with `place_basis: "time_neighbour"` and status `needs_review`.

Photos without any capture time are `excluded` (`missing_capture_time`). Byte-identical files are reported once; later copies are `excluded` (`duplicate_file`).

### 2.3 Places

1. Order located photos by capture instant (UTC; wall time when unresolved), ties by `sha256`.
2. Assign each to the nearest existing place centroid within `place_radius_km` (haversine). Otherwise it opens a new place. Centroids are the running mean of member coordinates.
3. Name each place from an offline gazetteer (GeoNames `cities15000`): the most populous populated place within `place_radius_km` of the centroid; otherwise the nearest one within 50 km with `name_basis: "nearest_gazetteer_place"`; otherwise `"lat,lon"` with `needs_review`.
4. `id` is the slug of the English name; a collision appends `-2`, `-3` in order of first visit.
5. Places outside the selected coverage get issue `outside_coverage` (severity `error` for rendering, intake still completes).

Coordinates are rounded to 5 decimals (about 1 m).

### 2.4 Visits

A visit is a maximal run of a place's photos, in capture order, without a gap longer than `visit_gap_hours`. Returning later creates another visit of the same place. A visit stores `start`/`end` (first and last capture), `date` (local date of the first capture in the place's timezone), `date_precision` (`date`, or `unknown` when no photo has a date), `photo_ids` (capture order) and `representative_photo_id`. Visit IDs are `<place-id>-<YYYYMMDD>`, with `-2` for a second visit on one day. `visit_order` lists visits by `start`.

### 2.5 Representative photo

Among the visit's photos with status `resolved` or `needs_review`, choose the highest score, ties by `sha256`:

| Criterion | Score |
| --- | --- |
| Landscape orientation | +2 |
| Long side ≥ `min_long_side_px` | +2 (otherwise ineligible if any eligible photo exists) |
| Capture time closest to the visit's median capture time | +1 |
| Not a near duplicate of a higher-scored photo (perceptual hash distance > 6) | required |

The reason is recorded as `representative_basis: "intake_score_v1"` or `"user_selected"`.

### 2.6 Intake issue codes

`unsupported_format`, `unreadable_file`, `duplicate_file`, `missing_capture_time`, `capture_time_unresolved`, `capture_time_ambiguous`, `missing_gps`, `place_name_unresolved`, `outside_coverage`, `no_eligible_representative`.

### 2.7 Output

The intake report contains `photos`, `places`, `visits`, `visit_order`, `region` (the bounding box of all places, expanded by 0.25°, inside the coverage) and `issues`. It is the facts layer of a project. Project schema v0.2 will import it unchanged and adds `when.basis: "photo_exif"` (v0.1 only allows `user_confirmed`) and the unified weather vocabulary.

## 3. Weather standard

Contract: [`contracts/weather-evidence.schema.json`](../contracts/weather-evidence.schema.json). Example: [`examples/standards/weather-evidence.json`](../examples/standards/weather-evidence.json).

### 3.1 Request

One request per visit: the place coordinates, the visit `date`, and the place's IANA zone (`destination_timezone`, from an offline timezone lookup of the place). The canonical request URL (sorted query) is hashed; the response is stored content-addressed and recorded with `request_sha256` and `response_sha256`, so evidence can be re-derived offline. Committed public responses live in `data/<region>/weather/`.

Providers are listed in `provider.id`. `open-meteo-archive` is the default; its free tier is non-commercial, so a service must use a commercial plan or another provider with the same response contract. The licence is stored in `provider.license`.

### 3.2 Sample selection

- When the representative photo's capture instant is resolved: the model hour containing that instant (`selection: "capture_hour"`), exactly as `weather.history.model_sample`.
- Otherwise: the daytime summary (`selection: "daytime_mode"`), the most frequent condition among the local hours 10:00–16:00, ties broken in the order `snow`, `rain`, `overcast`, `partly_cloudy`, `sunny`. It is `needs_review` (`capture_time_unresolved`).

### 3.3 Classification

WMO weather codes map as `0, 1 → sunny`, `2 → partly_cloudy`, `3 → overcast`, `51–55, 61–65, 80–82 → rain`, `71–77, 85–86 → snow` (`weather.history.wmo_condition`). Other codes (fog, hail, thunderstorm) give no candidate (`unsupported_weather_code`) and need review.

### 3.4 Resolution order

The first available source decides `condition`, in this order, and its `basis` is recorded:

1. `user_confirmed` – the user stated it.
2. `photo_inference` – a reviewer judged it from the photograph.
3. `historical_model_estimate` – the classified sample.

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
| `intake` | Photo set, intake options | Intake report | No |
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
