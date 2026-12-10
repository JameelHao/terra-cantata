"""Photographs → intake report (docs/standards.md section 2).

The run is deterministic for the same files, options, gazetteer and cached
recognition answers. When photos still need the agent's eyes, the report is
written as a draft and ``pending`` lists the recognition requests.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from terra_cantata.intake import recognition
from terra_cantata.intake.gazetteer import load as load_gazetteer
from terra_cantata.intake.photos import FORMATS, preview, read_photo
from terra_cantata.weather.history import UnresolvedCaptureTime, capture_time

SCHEMA_VERSION = "intake-report/1"
LANDMARK_CONFIDENCE = 0.85
VOTE_MINIMUM = 0.6
MATCH_KM = 25
MAX_RECOGNIZED = 3
COVERAGES = {"alps-v1": (4.7, 43.25, 17.0, 49.0)}
DEFAULT_OPTIONS = {
    "camera_timezone": None,
    "transit_gap_hours": 2,
    "locality_snap_km": 20,
    "min_long_side_px": 1600,
    "recognizer": "agent",
    "recognizer_consent": False,
    "coverage": "alps-v1",
}


def slug(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text if text and text[0].isalpha() else "place-" + text


def _issue(issues, code, severity, subject, message):
    issues.append({"code": code, "severity": severity, "subject": subject, "message": message})


def _captured(photo, options, gazetteer):
    raw = photo["exif_time"]["recorded_datetime"]
    if not raw:
        return None, None
    try:
        wall = datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None, None
    zone = None
    if photo["gps"]:
        near = gazetteer.nearest(photo["gps"]["longitude"], photo["gps"]["latitude"], 50)
        zone = near.timezone if near else None
    base = {"wall_time": wall.isoformat(), "instant": None, "timezone": zone}
    capture = dict(photo["exif_time"])
    try:
        if capture["offset_time_original"]:
            moment = capture_time(capture, destination_timezone=zone or "UTC")
            return {
                **base,
                "instant": moment["local"] if zone else _with_offset(wall, capture),
                "basis": "EXIF.OffsetTimeOriginal",
            }, None
        if options["camera_timezone"]:
            moment = capture_time(
                capture,
                camera_timezone=options["camera_timezone"],
                destination_timezone=options["camera_timezone"],
            )
            return {
                **base,
                "instant": moment["local"],
                "timezone": options["camera_timezone"],
                "basis": "provided_camera_timezone",
            }, None
        if zone:
            moment = capture_time(
                capture,
                camera_timezone=zone,
                destination_timezone=zone,
                camera_timezone_basis="gps_timezone",
            )
            return {**base, "instant": moment["local"], "basis": "gps_timezone"}, (
                "capture_time_unresolved",
                "warning",
                f"No EXIF offset; assumed the camera clock followed local time in {zone}.",
            )
    except UnresolvedCaptureTime as exc:
        return {**base, "basis": "wall_time_only"}, ("capture_time_ambiguous", "warning", str(exc))
    return {**base, "basis": "wall_time_only"}, (
        "capture_time_unresolved",
        "warning",
        "No EXIF offset, GPS or camera_timezone; only the camera's wall time is known.",
    )


def _with_offset(wall, capture):
    offset = datetime.strptime(capture["offset_time_original"], "%z").tzinfo
    return wall.replace(tzinfo=offset).isoformat()


def _local_date(photo, timezone):
    """The calendar date where the photo was taken: the known instant seen in the
    place's own zone, else the camera's wall date."""
    c = photo["captured"]
    if c["instant"] and timezone:
        return (
            datetime.fromisoformat(c["instant"]).astimezone(ZoneInfo(timezone)).date().isoformat()
        )
    return c["wall_time"][:10]


def _moment(photo):
    """Sortable time: the instant when known, otherwise the wall time as if UTC."""
    c = photo["captured"]
    if c["instant"]:
        return datetime.fromisoformat(c["instant"]).astimezone(UTC)
    return datetime.fromisoformat(c["wall_time"]).replace(tzinfo=UTC)


def _base_score(photo, options):
    long_side = max(photo["width"], photo["height"])
    return (2 if photo["orientation"] == "landscape" else 0) + (
        2 if long_side >= options["min_long_side_px"] else 0
    )


def _ranked(photos, options, landmark_ids=()):
    """Photos best first: score, then closeness to the median capture, then hash."""
    times = sorted(_moment(p) for p in photos)
    median = times[len(times) // 2]
    closest = min(photos, key=lambda p: (abs(_moment(p) - median), p["sha256"]))
    eligible = [p for p in photos if max(p["width"], p["height"]) >= options["min_long_side_px"]]

    def score(p):
        value = _base_score(p, options) + (1 if p is closest else 0)
        value += 3 if p["id"] in landmark_ids else 0
        return value

    pool = eligible or photos
    return sorted(pool, key=lambda p: (-score(p), abs(_moment(p) - median), p["sha256"]))


def _validated(entry, gazetteer):
    """Candidates matched to a gazetteer locality; inconsistent ones are dropped."""
    kept = []
    for c in entry["candidates"]:
        loc = gazetteer.match(c["locality"], c["longitude"], c["latitude"], MATCH_KM)
        if loc is None:
            loc = gazetteer.match(c["name"], c["longitude"], c["latitude"], MATCH_KM)
        if loc is None:
            continue
        kept.append(({**c, "locality": loc.name, "country": loc.country}, loc))
    return kept


def build(files, workspace, options=None, gazetteer=None):
    """Run intake. Returns ``(report, pending_requests, skipped_files, photo_paths)``."""
    options = {**DEFAULT_OPTIONS, **(options or {})}
    if options["recognizer"] == "agent" and not options["recognizer_consent"]:
        raise ValueError(
            "The agent recognizer shows the photos to the agent's hosted model; "
            "pass recognizer consent explicitly or choose recognizer none"
        )
    gazetteer = gazetteer or load_gazetteer()
    coverage = COVERAGES[options["coverage"]]
    issues, skipped, photos, paths, seen = [], [], [], {}, {}
    for path in sorted(Path(f) for f in files):
        if path.suffix.lower() not in FORMATS:
            skipped.append({"file": path.name, "code": "unsupported_format"})
            continue
        try:
            photo = read_photo(path)
        except Exception as exc:  # noqa: BLE001 - every unreadable file is reported
            skipped.append({"file": path.name, "code": "unreadable_file", "message": str(exc)})
            continue
        if photo["sha256"] in seen:
            skipped.append(
                {"file": path.name, "code": "duplicate_file", "of": seen[photo["sha256"]]}
            )
            continue
        seen[photo["sha256"]] = photo["id"]
        paths[photo["id"]] = path
        captured, problem = _captured(photo, options, gazetteer)
        photo["captured"] = captured
        photo["status"] = "resolved"
        if captured is None:
            photo["status"] = "excluded"
            _issue(
                issues, "missing_capture_time", "warning", photo["id"], "No capture time in EXIF."
            )
        elif problem:
            photo["status"] = "needs_review"
            _issue(issues, problem[0], problem[1], photo["id"], problem[2])
        if photo["gps"]:
            g = photo["gps"]
            if not (
                coverage[0] <= g["longitude"] <= coverage[2]
                and coverage[1] <= g["latitude"] <= coverage[3]
            ):
                photo["status"] = "excluded"
                _issue(
                    issues,
                    "outside_coverage",
                    "warning",
                    photo["id"],
                    "Taken outside the prepared Alps terrain.",
                )
        photos.append(photo)

    usable = sorted(
        (p for p in photos if p["status"] != "excluded"),
        key=lambda p: (p["captured"]["wall_time"], p["sha256"]),
    )
    # 2.3 segments: a new local day or a long gap starts a new one.
    groups = []
    for photo in usable:
        if groups:
            last = groups[-1][-1]
            new_day = photo["captured"]["wall_time"][:10] != last["captured"]["wall_time"][:10]
            gap = _moment(photo) - _moment(last) >= timedelta(hours=options["transit_gap_hours"])
        if not groups or new_day or gap:
            groups.append([])
        groups[-1].append(photo)

    cache = recognition.load_cache(workspace)
    places, segments, pending = {}, [], []
    locality_ids = {}

    def place_for(loc):
        if loc.geonameid not in locality_ids:
            pid = slug(loc.name)
            taken = {p["id"] for p in places.values()}
            n = 2
            base = pid
            while pid in taken:
                pid, n = f"{base}-{n}", n + 1
            locality_ids[loc.geonameid] = pid
            places[pid] = {
                "id": pid,
                "name": loc.name,
                "country": loc.country,
                "longitude": round(loc.longitude, 5),
                "latitude": round(loc.latitude, 5),
                "timezone": loc.timezone,
                "name_basis": "gazetteer_locality",
                "status": "resolved",
            }
        return locality_ids[loc.geonameid]

    recognized = {}
    for index, group in enumerate(groups, start=1):
        sid = f"segment-{index}"
        segment = {
            "id": sid,
            "start": _stamp(group[0]),
            "end": _stamp(group[-1]),
            "photo_ids": [p["id"] for p in group],
            "place_id": None,
            "place_basis": "none",
            "status": "needs_review",
        }
        located = [
            gazetteer.nearest(
                p["gps"]["longitude"], p["gps"]["latitude"], options["locality_snap_km"]
            )
            for p in group
            if p["gps"]
        ]
        located = [loc for loc in located if loc]
        if located:
            counts = Counter(loc.geonameid for loc in located)
            best = max(located, key=lambda loc: (counts[loc.geonameid], loc.population))
            segment.update(place_id=place_for(best), place_basis="gps_cluster", status="resolved")
        else:
            _issue(issues, "missing_gps", "info", sid, "No GPS; the place comes from recognition.")
            chosen = _ranked(group, options)[:MAX_RECOGNIZED]
            answered = [p for p in chosen if p["sha256"] in cache]
            for p in chosen:
                if p["sha256"] not in cache and options["recognizer"] == "agent":
                    pending.append((p, sid, ["place", "sky"]))
            results = []
            for p in answered:
                kept = _validated(cache[p["sha256"]], gazetteer)
                recognized[p["id"]] = (cache[p["sha256"]], [c for c, _ in kept])
                results.extend(kept)
            landmarks = [
                (c, loc)
                for c, loc in results
                if c["kind"] == "landmark" and c["confidence"] >= LANDMARK_CONFIDENCE
            ]
            if landmarks:
                c, loc = max(landmarks, key=lambda item: item[0]["confidence"])
                segment.update(
                    place_id=place_for(loc), place_basis="visual_landmark", status="resolved"
                )
            elif results:
                votes = defaultdict(float)
                by_id = {}
                for c, loc in results:
                    votes[loc.geonameid] += c["confidence"]
                    by_id[loc.geonameid] = loc
                ranking = sorted(votes.items(), key=lambda kv: -kv[1])
                top, score = ranking[0]
                runner = ranking[1][1] if len(ranking) > 1 else 0.0
                if score >= VOTE_MINIMUM and score >= 2 * runner:
                    segment.update(place_id=place_for(by_id[top]), place_basis="visual_vote")
                    _issue(
                        issues,
                        "recognition_low_confidence",
                        "warning",
                        sid,
                        f"{by_id[top].name} by visual vote ({score:.2f} against {runner:.2f}); please confirm.",
                    )
        segments.append(segment)

    # Neighbours: an unplaced segment between two same-day segments of one place.
    for i in range(1, len(segments) - 1):
        a, s, b = segments[i - 1], segments[i], segments[i + 1]
        if (
            s["place_id"] is None
            and a["place_id"]
            and a["place_id"] == b["place_id"]
            and (a["end"][:10] == b["start"][:10])
        ):
            s.update(place_id=a["place_id"], place_basis="segment_neighbour", status="needs_review")
    for s in segments:
        if s["place_id"] is None and not any(r[1] == s["id"] for r in pending):
            _issue(issues, "place_unresolved", "warning", s["id"], "No place could be assigned.")

    by_id = {p["id"]: p for p in photos}
    for s in segments:
        for pid in s["photo_ids"]:
            by_id[pid]["segment_id"] = s["id"]
            by_id[pid]["place_id"] = s["place_id"]
            if s["status"] == "needs_review" and by_id[pid]["status"] == "resolved":
                by_id[pid]["status"] = "needs_review"
    for p in photos:
        p.setdefault("segment_id", None)
        p.setdefault("place_id", None)
        entry = recognized.get(p["id"])
        p["recognition"] = (
            {
                "backend": entry[0]["backend"],
                "model": entry[0]["model"],
                "prompt_version": entry[0]["prompt_version"],
                "candidates": entry[1],
                "sky": entry[0]["sky"],
            }
            if entry
            else None
        )

    # 2.6 visits: maximal runs of consecutive placed segments with one place.
    visits, runs = [], []
    for s in segments:
        if s["place_id"] is None:
            runs.append(None)
            continue
        if runs and runs[-1] and runs[-1][0] == s["place_id"]:
            runs[-1][1].append(s)
        else:
            runs.append([s["place_id"], [s]])
    used_ids = Counter()
    for run in filter(None, runs):
        place_id, members = run
        ids = [pid for s in members for pid in s["photo_ids"]]
        group = [by_id[i] for i in ids]
        landmark_ids = {
            p["id"]
            for p in group
            if p["recognition"]
            and any(
                c["kind"] == "landmark"
                and c["confidence"] >= LANDMARK_CONFIDENCE
                and c["locality"] == places[place_id]["name"]
                for c in p["recognition"]["candidates"]
            )
        }
        representative = _ranked(group, options, landmark_ids)[0]
        date = _local_date(group[0], places[place_id].get("timezone"))
        vid = f"{place_id}-{date.replace('-', '')}"
        used_ids[vid] += 1
        if used_ids[vid] > 1:
            vid = f"{vid}-{used_ids[vid]}"
        status = "resolved" if all(s["status"] == "resolved" for s in members) else "needs_review"
        visits.append(
            {
                "id": vid,
                "place_id": place_id,
                "start": members[0]["start"],
                "end": members[-1]["end"],
                "date": date,
                "date_precision": "date",
                "photo_ids": ids,
                "representative_photo_id": representative["id"],
                "representative_basis": "intake_score_v1",
                "status": status,
            }
        )
        if (
            representative["sha256"] not in cache
            and options["recognizer"] == "agent"
            and not any(r[0] is representative for r in pending)
        ):
            pending.append((representative, representative["segment_id"], ["sky"]))

    if places:
        lons = [p["longitude"] for p in places.values()]
        lats = [p["latitude"] for p in places.values()]
        region = {
            "west": round(max(coverage[0], min(lons) - 0.25), 5),
            "south": round(max(coverage[1], min(lats) - 0.25), 5),
            "east": round(min(coverage[2], max(lons) + 0.25), 5),
            "north": round(min(coverage[3], max(lats) + 0.25), 5),
        }
    else:
        w, s, e, n = coverage
        region = {"west": w, "south": s, "east": e, "north": n}

    for p in photos:
        p.pop("exif_time", None)
    report = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "options": options,
        "photos": sorted(photos, key=lambda p: p["sha256"]),
        "segments": segments,
        "places": sorted(places.values(), key=lambda p: p["id"]),
        "visits": visits,
        "visit_order": [v["id"] for v in sorted(visits, key=lambda v: v["start"])],
        "region": region,
        "issues": sorted(issues, key=lambda i: (i["subject"], i["code"])),
    }
    requests = []
    previews = recognition.paths(workspace)["previews"]
    for photo, sid, tasks in pending:
        target = preview(paths[photo["id"]], previews / f"{photo['id']}.jpg")
        segment = next(s for s in segments if s["id"] == sid)
        nearby = sorted(
            {
                places[s["place_id"]]["name"]
                for s in segments
                if s["place_id"] and s["start"][:10] == segment["start"][:10]
            }
        )
        requests.append(
            {
                "photo_id": photo["id"],
                "preview": str(target),
                "tasks": tasks,
                "context": {
                    "region": "European Alps and their foothills",
                    "local_date": photo["captured"]["wall_time"][:10],
                    "local_time": photo["captured"]["wall_time"][11:16],
                    "places_identified_same_day": nearby,
                },
            }
        )
    return report, requests, skipped, paths


def _stamp(photo):
    c = photo["captured"]
    return c["instant"] or c["wall_time"]
