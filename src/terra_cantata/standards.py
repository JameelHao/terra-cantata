"""Validation of the automation standards (docs/standards.md).

Schemas cover shapes; these checks cover the rules a schema cannot express:
references, ordering, uniqueness and status consistency. Each check raises
``StandardViolation`` with every problem found, so a report lists them all.
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from terra_cantata.weather.history import wmo_condition

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
STAGES = ("intake", "weather", "direct", "world", "render", "assemble", "verify")
CONDITIONS = ("sunny", "partly_cloudy", "overcast", "rain", "snow")


class StandardViolation(ValueError):
    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def schema(name, contracts=CONTRACTS):
    value = json.loads((Path(contracts) / f"{name}.schema.json").read_text())
    Draft202012Validator.check_schema(value)
    return value


def validate_shape(document, name, contracts=CONTRACTS):
    validator = Draft202012Validator(schema(name, contracts), format_checker=FormatChecker())
    problems = [
        f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(document), key=lambda e: list(e.absolute_path))
    ]
    if problems:
        raise StandardViolation(problems)


def _unique(items, key, label, problems):
    seen = {}
    for item in items:
        if item[key] in seen:
            problems.append(f"Duplicate {label}: {item[key]}")
        seen[item[key]] = item
    return seen


LANDMARK_CONFIDENCE = 0.85
MAX_RECOGNIZED_PER_SEGMENT = 3


def _check_segments(report, photos, places, segments):
    """Segments (2.3), place sources (2.5) and visits as runs of segments (2.6)."""
    problems = []
    ordered = sorted(segments.values(), key=lambda s: s["start"])
    if [s["id"] for s in ordered] != [f"segment-{n}" for n in range(1, len(ordered) + 1)]:
        problems.append("segments must be numbered segment-1, segment-2, ... by start time")
    seen = {}
    for segment in ordered:
        sid, place, basis = segment["id"], segment["place_id"], segment["place_basis"]
        members = []
        for photo_id in segment["photo_ids"]:
            photo = photos.get(photo_id)
            if photo is None:
                problems.append(f"{sid}: unknown photo {photo_id}")
                continue
            if photo_id in seen:
                problems.append(f"{photo_id}: in {seen[photo_id]} and {sid}")
            seen[photo_id] = sid
            members.append(photo)
            if photo["segment_id"] != sid or photo["place_id"] != place:
                problems.append(f"{photo_id}: segment_id and place_id must match {sid}")
        if place is not None and place not in places:
            problems.append(f"{sid}: unknown place {place}")
        if (place is None) != (basis == "none"):
            problems.append(f"{sid}: place_basis must be none exactly when place_id is null")
        if basis in ("visual_vote", "segment_neighbour") and segment["status"] == "resolved":
            problems.append(f"{sid}: a {basis} placement needs review")
        if basis == "gps_cluster" and not any(p["gps"] for p in members):
            problems.append(f"{sid}: gps_cluster requires a photo with GPS")
        candidates = [
            c for p in members if p["recognition"] for c in p["recognition"]["candidates"]
        ]
        if basis == "visual_landmark" and not any(
            c["kind"] == "landmark"
            and c["confidence"] >= LANDMARK_CONFIDENCE
            and places.get(place, {}).get("name") == c["locality"]
            for c in candidates
        ):
            problems.append(f"{sid}: visual_landmark requires a landmark of {place} at >= 0.85")
        if basis in ("visual_landmark", "visual_vote") and not candidates:
            problems.append(f"{sid}: a visual placement requires recognition results")
        if sum(1 for p in members if p["recognition"]) > MAX_RECOGNIZED_PER_SEGMENT:
            problems.append(f"{sid}: at most {MAX_RECOGNIZED_PER_SEGMENT} photos are recognized")
        if segment["start"] > segment["end"]:
            problems.append(f"{sid}: start is after end")
    for photo in photos.values():
        if photo["status"] != "excluded" and photo["id"] not in seen:
            problems.append(f"{photo['id']}: usable photo belongs to no segment")
        if photo["status"] == "excluded" and photo["segment_id"] is not None:
            problems.append(f"{photo['id']}: excluded photo cannot be in a segment")

    runs = []
    for segment in ordered:
        if segment["place_id"] is None:
            continue
        if runs and runs[-1][0] == segment["place_id"] and runs[-1][2] == segment["id"]:
            runs[-1][1].extend(segment["photo_ids"])
        else:
            runs.append([segment["place_id"], list(segment["photo_ids"]), None])
        index = ordered.index(segment)
        runs[-1][2] = ordered[index + 1]["id"] if index + 1 < len(ordered) else None
    expected = sorted((place, tuple(ids)) for place, ids, _ in runs)
    actual = sorted((v["place_id"], tuple(v["photo_ids"])) for v in report["visits"])
    if expected != actual:
        problems.append("visits must be the maximal runs of consecutive segments with one place")
    return problems


def check_intake(report):
    """Rules of docs/standards.md section 2 beyond the schema."""
    validate_shape(report, "intake-report")
    problems = []
    photos = _unique(report["photos"], "id", "photo id", problems)
    _unique(report["photos"], "sha256", "photo sha256", problems)
    places = _unique(report["places"], "id", "place id", problems)
    visits = _unique(report["visits"], "id", "visit id", problems)
    segments = _unique(report["segments"], "id", "segment id", problems)
    consent = report["options"]["recognizer_consent"]

    for photo in photos.values():
        if photo["id"] != "photo-" + photo["sha256"][:12]:
            problems.append(f"{photo['id']}: id must be photo- + the first 12 digits of sha256")
        landscape = photo["width"] >= photo["height"]
        if (photo["orientation"] == "landscape") != landscape:
            problems.append(f"{photo['id']}: orientation contradicts its dimensions")
        if photo["place_id"] is not None and photo["place_id"] not in places:
            problems.append(f"{photo['id']}: unknown place {photo['place_id']}")
        recognition = photo["recognition"]
        if recognition and recognition["backend"] in ("cloud-vlm", "agent") and not consent:
            problems.append(f"{photo['id']}: sent to a hosted model without recognizer_consent")
        if recognition and report["options"]["recognizer"] == "none":
            problems.append(f"{photo['id']}: recognized although the recognizer is none")
        if recognition:
            confidences = [c["confidence"] for c in recognition["candidates"]]
            if confidences != sorted(confidences, reverse=True):
                problems.append(f"{photo['id']}: candidates must be ordered by confidence")
        captured = photo["captured"]
        if captured is None and photo["status"] != "excluded":
            problems.append(f"{photo['id']}: a photo without capture time must be excluded")
        if captured and (captured["basis"] == "wall_time_only") != (captured["instant"] is None):
            problems.append(f"{photo['id']}: instant must be null exactly for wall_time_only")

    problems += _check_segments(report, photos, places, segments)

    member_of = {}
    for visit in visits.values():
        if visit["place_id"] not in places:
            problems.append(f"{visit['id']}: unknown place {visit['place_id']}")
        for photo_id in visit["photo_ids"]:
            photo = photos.get(photo_id)
            if photo is None:
                problems.append(f"{visit['id']}: unknown photo {photo_id}")
                continue
            if photo_id in member_of:
                problems.append(f"{photo_id}: belongs to {member_of[photo_id]} and {visit['id']}")
            member_of[photo_id] = visit["id"]
            if photo["status"] == "excluded":
                problems.append(f"{visit['id']}: contains excluded photo {photo_id}")
            if photo["place_id"] != visit["place_id"]:
                problems.append(f"{visit['id']}: photo {photo_id} is placed elsewhere")
        representative = visit["representative_photo_id"]
        if representative is not None and representative not in visit["photo_ids"]:
            problems.append(f"{visit['id']}: representative photo is not one of its photos")
        if (representative is None) != (visit["representative_basis"] == "none"):
            problems.append(f"{visit['id']}: representative_basis must be none exactly when absent")
        if (visit["date"] is None) != (visit["date_precision"] == "unknown"):
            problems.append(
                f"{visit['id']}: date_precision must be unknown exactly when date is null"
            )
        if visit["date"]:
            expected = f"{visit['place_id']}-{visit['date'].replace('-', '')}"
            if visit["id"] not in (expected, *(f"{expected}-{n}" for n in range(2, 100))):
                problems.append(f"{visit['id']}: id must be {expected} (or a numbered repeat)")
        if visit["start"] > visit["end"]:
            problems.append(f"{visit['id']}: start is after end")

    for photo in photos.values():
        if photo["place_id"] and photo["status"] != "excluded" and photo["id"] not in member_of:
            problems.append(f"{photo['id']}: placed photo belongs to no visit")

    order = report["visit_order"]
    if set(order) != set(visits):
        problems.append("visit_order must list every visit exactly once")
    starts = [visits[v]["start"] for v in order if v in visits]
    if starts != sorted(starts):
        problems.append("visit_order must follow visit start times")

    region = report["region"]
    if not (region["west"] < region["east"] and region["south"] < region["north"]):
        problems.append("region must be a non-empty, non-wrapping rectangle")
    for place in places.values():
        if not (
            region["west"] <= place["longitude"] <= region["east"]
            and region["south"] <= place["latitude"] <= region["north"]
        ):
            problems.append(f"{place['id']}: outside the report region")

    subjects = set(photos) | set(places) | set(visits) | set(segments)
    for issue in report["issues"]:
        if issue["subject"] not in subjects:
            problems.append(f"Issue {issue['code']} refers to unknown {issue['subject']}")
    if problems:
        raise StandardViolation(problems)
    return {"photos": len(photos), "places": len(places), "visits": len(visits)}


PROVIDER_COMMERCIAL_USE = {"copernicus-era5": "allowed", "open-meteo-archive": "requires_plan"}


def era5_condition(cloud_cover, precipitation_mm, snowfall_water_mm):
    """Classification era5_cloud_precip_v1 (docs/standards.md 3.3)."""
    if snowfall_water_mm is not None and snowfall_water_mm >= 0.1:
        return "snow"
    if precipitation_mm is not None and precipitation_mm >= 0.2:
        return "rain"
    if cloud_cover is None:
        return None
    oktas = int(cloud_cover / 100 * 8 + 0.5)
    return "sunny" if oktas <= 2 else "partly_cloudy" if oktas <= 5 else "overcast"


def sample_condition(sample):
    if sample["classification"] == "era5_cloud_precip_v1":
        return era5_condition(
            sample["cloud_cover"], sample["precipitation_mm"], sample["snowfall_water_mm"]
        )
    return wmo_condition(sample["weather_code"])


def check_weather(evidence, intake, intake_bytes=None):
    """Rules of docs/standards.md section 3 beyond the schema."""
    validate_shape(evidence, "weather-evidence")
    problems = []
    if intake_bytes is not None:
        if evidence["intake_sha256"] != hashlib.sha256(intake_bytes).hexdigest():
            problems.append("intake_sha256 does not match the intake report")
    provider = evidence["provider"]
    if provider["commercial_use"] != PROVIDER_COMMERCIAL_USE[provider["id"]]:
        problems.append(
            f"provider {provider['id']}: commercial_use must be "
            f"{PROVIDER_COMMERCIAL_USE[provider['id']]}"
        )
    visits = {visit["id"]: visit for visit in intake["visits"]}
    places = {place["id"]: place for place in intake["places"]}
    records = _unique(evidence["visits"], "visit_id", "weather visit", problems)
    for visit_id, record in records.items():
        visit = visits.get(visit_id)
        if visit is None:
            problems.append(f"{visit_id}: not a visit of the intake report")
            continue
        if record["place_id"] != visit["place_id"]:
            problems.append(f"{visit_id}: place differs from the intake visit")
        if record["date"] != visit["date"]:
            problems.append(f"{visit_id}: date differs from the intake visit")
        place = places.get(visit["place_id"])
        if place and record["destination_timezone"] != place["timezone"]:
            problems.append(f"{visit_id}: destination_timezone differs from the place timezone")
        if record["photo_id"] is not None and record["photo_id"] not in visit["photo_ids"]:
            problems.append(f"{visit_id}: photo is not part of the visit")
        condition, basis = record["condition"], record["basis"]
        if (condition is None) != (basis is None):
            problems.append(f"{visit_id}: condition and basis must be both set or both null")
        if condition in record["excluded_conditions"]:
            problems.append(f"{visit_id}: condition is listed as excluded")
        sample = record["sample"]
        candidate = sample["candidate_condition"] if sample else None
        if basis == "historical_model_estimate" and condition != candidate:
            problems.append(f"{visit_id}: a model estimate must equal the sample's candidate")
        disagreement = bool(
            candidate
            and (
                candidate in record["excluded_conditions"] or (condition and candidate != condition)
            )
        )
        if record["evidence_disagreement"] != disagreement:
            problems.append(f"{visit_id}: evidence_disagreement must be {disagreement}")
        if record["render_allowed"] != (record["status"] == "resolved" and condition is not None):
            problems.append(f"{visit_id}: render_allowed requires a resolved condition")
        if sample:
            start = datetime.fromisoformat(sample["interval_start_utc"])
            end = datetime.fromisoformat(sample["interval_end_utc"])
            if not start < end:
                problems.append(f"{visit_id}: sample interval is empty")
            if sample["candidate_condition"] != sample_condition(sample):
                problems.append(
                    f"{visit_id}: candidate_condition must be {sample_condition(sample)} "
                    f"under {sample['classification']}"
                )
            if sample["classification"] == "era5_cloud_precip_v1" and sample["weather_code"]:
                problems.append(f"{visit_id}: ERA5 samples carry no weather code")
    for issue in evidence["issues"]:
        if issue["subject"] not in records:
            problems.append(f"Issue {issue['code']} refers to unknown {issue['subject']}")
        if issue["code"] == "evidence_disagreement" and not records.get(issue["subject"], {}).get(
            "evidence_disagreement"
        ):
            problems.append(f"{issue['subject']}: disagreement issue without disagreement")
    if problems:
        raise StandardViolation(problems)
    return {"visits": len(records)}


def _relative(path):
    parts = Path(path).parts
    return not Path(path).is_absolute() and ".." not in parts


def check_job(job):
    """Rules of docs/standards.md section 4.2 beyond the schema."""
    validate_shape(job, "render-job")
    problems = []
    if not _relative(job["workspace"]):
        problems.append("workspace must be a relative path without '..'")
    frames = job["frames"]
    if frames is not None:
        if frames["start"] >= frames["end"]:
            problems.append("frames must be a non-empty half-open range")
        if STAGES.index(job["until"]) < STAGES.index("render"):
            problems.append("frames only apply to jobs that reach the render stage")
    if problems:
        raise StandardViolation(problems)
    return {"stages": list(STAGES[: STAGES.index(job["until"]) + 1])}


def check_events(events, job):
    """Rules of docs/standards.md section 4.5 beyond the schema."""
    problems = []
    for event in events:
        try:
            validate_shape(event, "job-event")
        except StandardViolation as error:
            problems += [f"event {event.get('seq')}: {p}" for p in error.problems]
    if problems:
        raise StandardViolation(problems)
    allowed = set(check_job(job)["stages"])
    if [e["seq"] for e in events] != list(range(len(events))):
        problems.append("seq must count from 0 without gaps")
    times = [datetime.fromisoformat(e["time"].replace("Z", "+00:00")) for e in events]
    if times != sorted(times):
        problems.append("event times must not decrease")
    if events and events[0]["type"] != "job_started":
        problems.append("the first event must be job_started")
    finals = [i for i, e in enumerate(events) if e["type"] in ("job_completed", "job_failed")]
    if len(finals) > 1 or (finals and finals[0] != len(events) - 1):
        problems.append("job_completed or job_failed must be the single last event")
    last_stage = -1
    active = None
    for event in events:
        if event["job_id"] != job["id"]:
            problems.append(f"event {event['seq']}: belongs to another job")
        stage = event.get("stage")
        if stage is None:
            continue
        if stage not in allowed:
            problems.append(f"event {event['seq']}: stage {stage} is beyond until={job['until']}")
        index = STAGES.index(stage)
        if index < last_stage:
            problems.append(f"event {event['seq']}: stage {stage} runs out of order")
        last_stage = max(last_stage, index)
        kind = event["type"]
        if kind == "stage_started":
            active = stage
        elif kind in ("progress", "needs_review", "stage_completed", "stage_failed"):
            if active != stage:
                problems.append(f"event {event['seq']}: {kind} for {stage} without stage_started")
            if kind in ("stage_completed", "stage_failed"):
                active = None
        if kind == "progress" and event["done"] > event["total"]:
            problems.append(f"event {event['seq']}: progress done exceeds total")
        if "key" in event and "manifest" in event:
            expected = f"{stage}/{event['key'][:12]}/manifest.json"
            if event["manifest"] != expected:
                problems.append(f"event {event['seq']}: manifest must be {expected}")
    if problems:
        raise StandardViolation(problems)
    return {"events": len(events)}


def check_examples(directory):
    """Validate the conforming examples in examples/standards/."""
    directory = Path(directory)
    intake_bytes = (directory / "intake-report.json").read_bytes()
    intake = json.loads(intake_bytes)
    job = json.loads((directory / "render-job.json").read_text())
    events = [
        json.loads(line) for line in (directory / "job-events.jsonl").read_text().splitlines()
    ]
    summary = {
        "intake": check_intake(intake),
        "weather": check_weather(
            json.loads((directory / "weather-evidence.json").read_text()), intake, intake_bytes
        ),
        "job": check_job(job),
        "events": check_events(events, job),
    }
    return summary
