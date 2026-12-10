# Agent runbook: from a folder of photos to a finished film

This is the procedure a coding agent (Claude Code, Codex or similar) follows when a person asks for a Terra Cantata film from their photos. Run the steps in order; each one says what success looks like and what to do when it fails. Commands assume the repository root as working directory.

## Rules that always apply

- **Photos are private.** Never commit, upload, paste or publish photos, previews, `.local/` or `artifacts/`. Only code, public geography and documentation are committed.
- **Ask before showing photos to your model.** Recognition sends 1024-pixel previews to the model you run on. Get the photo owner's explicit agreement first; only then pass `--recognizer-consent`. Without it, use `--recognizer none` (GPS photos still work).
- **Ask before sending stop coordinates anywhere.** `--fetch-roads` sends them to the public OSRM server; the default draws direct lines and sends nothing.
- **Confirm before the long render.** Show the person the stops, dates and weather (step 3) and wait for their go-ahead; the render takes hours.
- **Report honestly.** If a check fails, say so with the error line. Never describe a film you have not verified (step 6).
- Reply in the person's language.

## 1. Preflight (one minute)

```sh
.venv/bin/python tools/check_setup.py || python3 tools/check_setup.py
```

It prints JSON: `ready`, and for every failing check a `fix` command. Run each fix, then run the check again until `ready` is `true`. Typical first-time fixes, in this order:

| Check | Fix |
| --- | --- |
| `package` | `python3 -m venv .venv && .venv/bin/python -m pip install -e '.[dev]'` |
| `git-lfs`, `lfs-data` | install Git LFS, `git lfs install`, `git lfs pull` |
| `fonts` | `.venv/bin/python tools/fetch_fonts.py` (open-licence fonts, checksum-verified) |
| `blender` | install Blender 5.2 LTS and put `blender` on `PATH` – ask the person before installing software |
| `ffmpeg` | install FFmpeg – ask first |

`geography` may fail on a fresh clone; step 4 builds it. Use `.venv/bin/python` for every tool below.

## 2. Intake: photos → places, visits and a project

Pick a short project name (lowercase, hyphens), then:

```sh
.venv/bin/python tools/intake_photos.py <photo folder> \
  --workspace .local/projects/<name> --recognizer-consent
```

Add `--camera-timezone Asia/Shanghai` (or the right IANA zone) if the person says the camera clock was not on local time. The command exits with:

- **0 – project ready.** It prints the visits, `defaults_applied` and `needs_review`. Go to step 3.
- **3 – needs recognition.** Open `.local/projects/<name>/intake/recognition/requests.json`. For **every** request, look at its `preview` image yourself and answer as [agent recognition](agent-recognition.md) specifies; write `answers.json` in the same folder; then run the same intake command again. Repeat until it exits 0 (a second round may ask for the sky of newly placed visits).
- **2 – error.** The message names the problem: missing consent, or an invalid answer (fix `answers.json` for the photo it names and rerun).

How to answer well:

- Look at the image; do not infer a place from the file name, date or context alone. If you cannot tell, give no candidate.
- `confidence ≥ 0.85` only for a landmark you are sure of (a named castle, church, bridge). Towns and landscapes usually deserve less.
- `sky` describes only what is visible: `sunny`, `partly_cloudy`, `overcast`, `rain`, `snow`, or `null`.
- Answers are cached by photo hash, so reruns never ask twice.

Files that could not be used are listed in `intake/skipped.json` (unsupported format, unreadable, duplicate). Photos outside the Alps terrain (longitude 4.7–17.0° E, latitude 43.25–49.0° N) are excluded with `outside_coverage`.

## 3. Review with the person (required)

Show a short table from the intake output: stop, date, weather and its basis. Point out:

- every item in `needs_review` (for example a place chosen by visual vote, or a capture time without a time zone);
- every line of `defaults_applied` (weather guessed because no confident sky reading, rain shown as overcast, timing).

Apply their corrections by editing `.local/projects/<name>/project.json`:

| Change | Where |
| --- | --- |
| Caption of a stop | `places[].name` |
| Weather | `sequence.clips[].weather.profile_id`: `winter-soft-sun` or `spring-clear-lake` (sunny), `spring-broken-cloud` (partly cloudy), `winter-overcast`, `winter-haze`, `snow-cold-air` (overcast), `winter-snowfall` (snow); set `basis` to `user_confirmed` and add a matching `visits[].weather_observations` entry with `basis: user_confirmed` |
| Known visibility | `sequence.clips[].weather.visibility_km` (0.1–100) |
| Leave a stop out | remove its clip, visit and `visit_order` entry |
| Pace | `sequence.clips[].timing` seconds |

Then validate: `.venv/bin/python -c "import json,sys; sys.path.insert(0,'src'); from terra_cantata.standards import validate_shape; validate_shape(json.load(open('.local/projects/<name>/project.json')), 'project'); print('valid')"`.

Wait for the person's go-ahead before step 5.

## 4. Geography for these places (2–10 minutes)

```sh
.venv/bin/python tools/prepare_world_data.py \
  --project .local/projects/<name>/project.json --rebuild --download
```

Success ends with a JSON line containing `"inputs": ".../.local/world/inputs/<name>.json"`, after `ROUTES [...]` (route sources per leg: `osrm_bundled`, `osrm` or `direct`). `--download` fetches only public DEM tiles, never sending places. Add `--fetch-roads` only with the person's consent (step "Rules").

| Message | Meaning and fix |
| --- | --- |
| `DEM tiles are missing ... add --download` | run again with `--download` |
| `Existing asset differs from pinned manifest` | the data root was rebuilt before: add `--rebuild` |
| `outside the prepared terrain coverage` | a stop lies outside the Alps terrain; remove it (step 3) |
| `Prepared geometry does not match` | rerun this step after editing places |
| `run git lfs pull` | LFS data missing: `git lfs pull` |

## 5. Render the film (hours)

Start it in the background and log to a file:

```sh
.venv/bin/python tools/build_weather_film.py \
  --project .local/projects/<name>/project.json > artifacts/<name>.log 2>&1
```

For a quick test cut (minutes instead of hours, e.g. to check stops, captions and weather before the real render) add `--resolution 960x540 --samples 8`. The project file is not changed; the test cut goes to `artifacts/<name>/test-960x540-s8/{world,film}` and its film is `terra-cantata-full-540p.mp4`. Without these flags the project's own size and the preset's samples are used.

Use `--dry-run` first if you want to see the commands. Stages and their progress lines in the log:

| Stage | Log lines | Rough time (Apple-silicon Mac, Metal) |
| --- | --- | --- |
| Build the world scene | `WORLD_ANIMATION n total`, `WORLD_SCENE_READY` | 2–5 min |
| Base terrain render | `WORLD_FRAME_READY frame total`, `WORLD_BASE_READY` | ~10 s per frame |
| Cloud sprites (first build only) | — | a few minutes |
| Dates and photo cards | `ALMANAC_PROGRESS`, `CARD_CACHE_VALID` | minutes |
| Weather passes | `WEATHER_PROGRESS done total`; also count files in `artifacts/<name>/world/cycles-*/` | 2–5 s per job |
| Assembly | `ASSEMBLY_PROGRESS journey n total`, `VIDEO_READY <path>` | ~5 min |
| Verification | writes `artifacts/<name>/film/verification-journey.json` | ~1 min |

A six-stop, one-minute film takes about four hours in total. Report progress from these lines when asked (frames done / total, rate, time left); counts that do not change between two reports usually mean the log updates in batches, so count frames on disk instead.

If the build fails, read the last `Traceback` in the log and fix the cause, then run the **same command again**: every stage keeps verified caches by content, so finished frames are reused. `--skip-prepare` resumes a frozen spec without re-preparing.

## 6. Verify before telling anyone it is done

1. `artifacts/<name>/film/verification-journey.json` exists and `"status": "passed"`.
2. The film is `artifacts/<name>/film/terra-cantata-full-1440p.mp4`; `ffprobe` shows the expected duration.
3. Look at it yourself: extract one frame per stop at the photo hold (each visit's `photo_full` time in `artifacts/<name>/film/spec.json`), for example `ffmpeg -ss <seconds> -i <film> -frames:v 1 -vf scale=960:-1 /tmp/stop.png`, and check captions, dates, clouds and haze match what the person approved. Do not upload these frames anywhere.
4. On macOS, play it for the person: `open -a "QuickTime Player" artifacts/<name>/film/terra-cantata-full-1440p.mp4`.

Then report: the film path, its length, the stops with dates and weather, anything still `needs_review`, and any check that did not pass.
