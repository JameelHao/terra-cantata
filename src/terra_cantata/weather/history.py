"""Historical weather evidence, kept separate from animation and album layout.

Provider values remain estimates/observations with their original provenance.
Unknown capture time, missing data and user exclusions never become defaults.
"""

from datetime import datetime, timezone
from math import asin, cos, isfinite, radians, sin, sqrt
from urllib.parse import urlencode
from zoneinfo import ZoneInfo


OPEN_METEO_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_FIELDS = (
    "temperature_2m",
    "weather_code",
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "precipitation",
    "rain",
    "snowfall",
    "sunshine_duration",
    "direct_radiation",
    "wind_speed_10m",
    "wind_direction_10m",
    "is_day",
)
CONDITIONS = {"sunny", "partly_cloudy", "overcast", "rain", "snow"}


class UnresolvedCaptureTime(ValueError):
    pass


def capture_time(
    capture,
    *,
    camera_timezone=None,
    destination_timezone,
    camera_timezone_basis="provided_camera_timezone",
):
    """Normalize EXIF using an explicit assumption and retain its provenance."""
    raw = capture.get("recorded_datetime")
    if not raw:
        raise UnresolvedCaptureTime("The photograph has no capture timestamp")
    try:
        wall = datetime.strptime(raw.strip("\x00 "), "%Y:%m:%d %H:%M:%S")
    except (TypeError, ValueError) as exc:
        raise UnresolvedCaptureTime("Invalid EXIF capture timestamp") from exc
    offset = capture.get("offset_time_original")
    if offset:
        try:
            fixed = datetime.strptime(str(offset).strip("\x00 "), "%z").tzinfo
        except ValueError as exc:
            raise UnresolvedCaptureTime("Invalid EXIF timezone offset") from exc
        moment = wall.replace(tzinfo=fixed)
        if (
            camera_timezone
            and moment.astimezone(ZoneInfo(camera_timezone)).replace(tzinfo=None) != wall
        ):
            raise UnresolvedCaptureTime("Camera timezone conflicts with the EXIF offset")
        basis = "EXIF.OffsetTimeOriginal"
    elif camera_timezone:
        zone = ZoneInfo(camera_timezone)
        candidates = {}
        for fold in (0, 1):
            aware = wall.replace(tzinfo=zone, fold=fold)
            utc = aware.astimezone(timezone.utc)
            if utc.astimezone(zone).replace(tzinfo=None) == wall:
                candidates[utc] = aware
        if len(candidates) != 1:
            raise UnresolvedCaptureTime(
                "Ambiguous or nonexistent daylight-saving capture time; provide an explicit offset"
            )
        moment = next(iter(candidates.values()))
        basis = camera_timezone_basis
    else:
        raise UnresolvedCaptureTime(
            "Camera timezone is unknown; hourly weather selection is disabled"
        )
    local = moment.astimezone(ZoneInfo(destination_timezone))
    return {
        "utc": moment.astimezone(timezone.utc).isoformat(),
        "local": local.isoformat(),
        "epoch": int(moment.timestamp()),
        "destination_timezone": destination_timezone,
        "basis": basis,
    }


def station_hour_samples(response, metadata, instant, latitude, longitude):
    """GeoSphere hour-ending observations near a photo, never on-site weather."""
    stamps = [datetime.fromisoformat(t) for t in response["timestamps"]]
    if any(t.utcoffset() is None for t in stamps):
        raise ValueError("Station timestamps require explicit offsets")
    epochs = [int(t.timestamp()) for t in stamps]
    if any(b - a != 3600 for a, b in zip(epochs, epochs[1:])):
        raise ValueError("Station observations have missing or unordered hours")
    # Choose the containing interval, not the preceding completed hour.
    end = (instant["epoch"] // 3600 + 1) * 3600
    if end not in epochs:
        return []
    index = epochs.index(end)
    rows = []
    for feature in response["features"]:
        station_id = feature["properties"]["station"]
        station = next(s for s in metadata["stations"] if str(s["id"]) == str(station_id))
        parameters = feature["properties"]["parameters"]
        if any(len(p["data"]) != len(epochs) for p in parameters.values()):
            raise ValueError("Station array lengths differ")
        a, b = radians(latitude), radians(station["lat"])
        chord = (
            sin((a - b) / 2) ** 2
            + cos(a) * cos(b) * sin(radians(longitude - station["lon"]) / 2) ** 2
        )
        distance = 6371 * 2 * asin(sqrt(min(1, chord)))
        values = {name: p["data"][index] for name, p in parameters.items()}
        if any(
            v is not None and (not isinstance(v, (int, float)) or not isfinite(v))
            for v in values.values()
        ):
            raise ValueError("Invalid station observation")
        rows.append(
            {
                "provider": "geosphere-austria",
                "kind": "nearby_station_observation",
                "station_id": station_id,
                "station_name": station["name"],
                "latitude": station["lat"],
                "longitude": station["lon"],
                "elevation_m": station["altitude"],
                "distance_km": round(distance, 3),
                "interval_start_utc": datetime.fromtimestamp(end - 3600, timezone.utc).isoformat(),
                "interval_end_utc": datetime.fromtimestamp(end, timezone.utc).isoformat(),
                "values": values,
                "units": {name: p["unit"] for name, p in parameters.items()},
                "limitation": "A nearby station supports the interpretation; it does not measure cloud cover at the photograph.",
            }
        )
    return sorted(rows, key=lambda r: r["distance_km"])


def archive_url(latitude, longitude, date, destination_timezone):
    if not all(isfinite(v) for v in (latitude, longitude)) or not (
        -90 <= latitude <= 90 and -180 <= longitude <= 180
    ):
        raise ValueError("Invalid weather coordinates")
    datetime.strptime(date, "%Y-%m-%d")
    ZoneInfo(destination_timezone)
    return (
        OPEN_METEO_ENDPOINT
        + "?"
        + urlencode(
            {
                "latitude": latitude,
                "longitude": longitude,
                "start_date": date,
                "end_date": date,
                "timezone": destination_timezone,
                "timeformat": "unixtime",
                "models": "ecmwf_ifs",
                "hourly": ",".join(HOURLY_FIELDS),
                "daily": "sunrise,sunset,sunshine_duration,precipitation_sum,snowfall_sum",
            }
        )
    )


def wmo_condition(code):
    """Unsupported codes remain unknown; fog and hail are not generic clouds."""
    if code is None or isinstance(code, bool) or not isinstance(code, (int, float)):
        return None
    if code in (0, 1):
        return "sunny"
    if code == 2:
        return "partly_cloudy"
    if code == 3:
        return "overcast"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    return None


def model_sample(response, instant):
    """Select an instant sample and its containing hour without mixing semantics."""
    if response.get("error"):
        raise ValueError("Historical weather API error: " + str(response.get("reason")))
    hourly = response.get("hourly", {})
    times = hourly.get("time", [])
    if response.get("hourly_units", {}).get("time") != "unixtime" or not times:
        raise ValueError("Historical weather requires epoch timestamps")
    if any(b - a != 3600 for a, b in zip(times, times[1:])):
        raise ValueError("Historical weather has missing or unordered hours")
    if any(len(values) != len(times) for values in hourly.values()):
        raise ValueError("Historical weather array lengths differ")
    epoch = instant["epoch"]
    if not times[0] <= epoch < times[-1] + 3600:
        raise ValueError("Capture time is outside the cached weather day")
    index = max(i for i, stamp in enumerate(times) if stamp <= epoch)
    following = index + 1 if index + 1 < len(times) else None

    def value(name, i):
        raw = hourly.get(name, [None] * len(times))[i] if i is not None else None
        if raw is not None and (not isinstance(raw, (int, float)) or not isfinite(raw)):
            raise ValueError("Invalid weather value for " + name)
        return raw

    instantaneous = {
        name: value(name, index)
        for name in (
            "temperature_2m",
            "weather_code",
            "cloud_cover",
            "cloud_cover_low",
            "cloud_cover_mid",
            "cloud_cover_high",
            "wind_speed_10m",
            "wind_direction_10m",
            "is_day",
        )
    }
    interval = {
        name: value(name, following)
        for name in ("precipitation", "rain", "snowfall", "sunshine_duration", "direct_radiation")
    }
    return {
        "kind": "gridded_model_archive",
        "provider": "open-meteo",
        "model": "ecmwf_ifs",
        "grid_latitude": response.get("latitude"),
        "grid_longitude": response.get("longitude"),
        "elevation_m": response.get("elevation"),
        "capture": instant,
        "instant_sample_utc": datetime.fromtimestamp(times[index], timezone.utc).isoformat(),
        "interval_start_utc": datetime.fromtimestamp(times[index], timezone.utc).isoformat(),
        "interval_end_utc": datetime.fromtimestamp(times[index] + 3600, timezone.utc).isoformat(),
        "interval_complete": following is not None,
        "instantaneous": instantaneous,
        "preceding_hour_totals_or_means": interval,
        "units": response["hourly_units"],
        "candidate_condition": wmo_condition(instantaneous["weather_code"]),
    }


def resolve_weather(confirmation, sample=None, *, time_error=None):
    """Keep reviewed photo inferences distinct from user-confirmed conditions."""
    selected = confirmation.get("condition")
    excluded = set(confirmation.get("excluded_conditions", []))
    if selected is not None and selected not in CONDITIONS:
        raise ValueError("Unsupported confirmed weather condition")
    if excluded - CONDITIONS or selected in excluded:
        raise ValueError("Conflicting weather confirmation")
    candidate = sample.get("candidate_condition") if sample else None
    disagreement = bool(candidate and (candidate in excluded or selected and candidate != selected))
    reasons = [time_error] if time_error else []
    if disagreement:
        reasons.append(
            "Historical model conflicts with the selected photographic interpretation or user observation"
        )
    if selected:
        status, basis = "resolved", confirmation.get("basis", "user_confirmed")
        if basis not in ("user_confirmed", "photo_inference", "photo_and_nearby_station_inference"):
            raise ValueError("Selected weather requires a recognized evidence basis")
    elif (
        candidate and candidate not in excluded and confirmation.get("accept_model_estimate", True)
    ):
        selected, status, basis = candidate, "resolved", "historical_model_estimate"
    else:
        status, basis = "needs_review", None
        reasons.append("No confirmed weather condition or compatible historical estimate")
    return {
        "status": status,
        "condition": selected,
        "basis": basis,
        "excluded_conditions": sorted(excluded),
        "candidate_condition": candidate,
        "evidence_disagreement": disagreement,
        "reasons": reasons,
        "historical_sample": sample,
        "render_allowed": status == "resolved",
    }


def require_render_weather(report, place_ids):
    records = report["places"]
    unresolved = [
        key
        for key in place_ids
        if not records.get(key, {}).get("render_allowed")
        or records[key].get("condition") not in CONDITIONS
        or records[key].get("condition") in records[key].get("excluded_conditions", [])
    ]
    if unresolved:
        raise ValueError("Weather needs evidence for: " + ", ".join(unresolved))
    return {key: records[key]["condition"] for key in place_ids}
