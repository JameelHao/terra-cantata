"""Freeze historical evidence before rendering; unresolved weather stays unresolved."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_WEATHER = "data/alps/weather/requests.json"
from terra_cantata.geography.assets import digest
from terra_cantata.media.resolve import asset_path, load_bindings
from terra_cantata.presentation.photos.metadata import photo_date
from terra_cantata.weather.history import (
    UnresolvedCaptureTime,
    archive_url,
    capture_time,
    model_sample,
    resolve_weather,
    station_hour_samples,
)


def read(path):
    return json.loads(Path(path).read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def canonical_url(url):
    parts = urlsplit(url)
    return parts.scheme, parts.netloc, parts.path, parse_qs(parts.query)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", type=Path, default=ROOT / "examples/alps-six-stops/project.json"
    )
    parser.add_argument(
        "--inputs", type=Path, default=ROOT / "examples/alps-six-stops/weather-inputs.json"
    )
    parser.add_argument(
        "--cache-manifest",
        type=Path,
        help="Cached responses; defaults to the research cache in artifacts/ when present, "
        "otherwise the public responses committed in data/alps/weather/",
    )
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/weather-history-v1")
    parser.add_argument(
        "--camera-timezone",
        help="Explicit IANA camera timezone; an inference must have a recorded basis",
    )
    parser.add_argument("--camera-timezone-basis", help="Provenance for a camera timezone override")
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Fetch missing model responses; default is verified offline cache only",
    )
    args = parser.parse_args()
    project, inputs = read(args.project), read(args.inputs)
    camera_zone = args.camera_timezone or inputs.get("camera_timezone")
    camera_basis = args.camera_timezone_basis or (
        "provided_camera_timezone"
        if args.camera_timezone
        else inputs.get("camera_timezone_basis", "provided_camera_timezone")
    )
    bindings = load_bindings(ROOT / ".local/asset-bindings.json")
    if args.cache_manifest is None:
        research = ROOT / "artifacts/historical-weather-research/requests.json"
        args.cache_manifest = research if research.exists() else ROOT / BUNDLED_WEATHER
    cache = read(args.cache_manifest)["requests"] if args.cache_manifest.exists() else []
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    local_cache = output / "cache-manifest.json"
    if local_cache.exists():
        cache += read(local_cache)["requests"]
    cache = list({r["url"]: r for r in cache}.values())
    records, requests = {}, []
    station_metadata = None
    metadata_source = next((r for r in cache if r.get("id") == "geosphere-metadata"), None)
    if metadata_source:
        metadata_path = Path(metadata_source["output"])
        if not metadata_path.is_absolute():
            metadata_path = ROOT / metadata_path
        if digest(metadata_path) != metadata_source["sha256"]:
            raise ValueError("Station metadata checksum mismatch")
        station_metadata = read(metadata_path)
        metadata_source = {**metadata_source, "output": str(metadata_path)}
    for place_id, confirmation in inputs["places"].items():
        place = next(p for p in project["places"] if p["id"] == place_id)
        visit = next(v for v in project["visits"] if v["place_id"] == place_id)
        clip = next(c for c in project["sequence"]["clips"] if c["visit_id"] == visit["id"])
        asset_id = clip["photo_asset_ids"][0]
        photo = asset_path(asset_id, project, bindings)
        expected = next(a["sha256"] for a in project["assets"] if a["id"] == asset_id)
        if digest(photo) != expected:
            raise ValueError("Photograph changed: " + asset_id)
        capture = photo_date(photo)
        instant, time_error = None, None
        try:
            instant = capture_time(
                capture,
                camera_timezone=camera_zone,
                camera_timezone_basis=camera_basis,
                destination_timezone=confirmation["destination_timezone"],
            )
        except UnresolvedCaptureTime as exc:
            time_error = str(exc)
        day = instant["local"][:10] if instant else capture["date"]
        response, evidence, request = None, [], None
        if day:
            url = archive_url(
                place["latitude"], place["longitude"], day, confirmation["destination_timezone"]
            )
            request = {
                "place_id": place_id,
                "url": url,
                "date": day,
                "date_basis": "destination_local_capture_date"
                if instant
                else "unresolved_camera_calendar_date",
                "output": str(output / "responses" / f"{place_id}-{day}-ifs.json"),
            }
            cached = next((r for r in cache if canonical_url(r["url"]) == canonical_url(url)), None)
            if cached:
                path = Path(cached["output"])
                if not path.is_absolute():
                    path = ROOT / path
                if digest(path) != cached["sha256"]:
                    raise ValueError("Historical response checksum mismatch: " + str(path))
                response = read(path)
                evidence.append({**cached, "output": str(path)})
            elif args.fetch:
                with urlopen(
                    Request(url, headers={"User-Agent": "Terra-Cantata/0.1 historical-weather"}),
                    timeout=30,
                ) as result:
                    raw = result.read()
                response = json.loads(raw)
                if response.get("error"):
                    raise ValueError("Historical weather request failed: " + str(response))
                path = Path(request["output"])
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                temp.write_bytes(raw)
                temp.replace(path)
                evidence.append(
                    {
                        "id": place_id,
                        "date": day,
                        "provider": "open-meteo",
                        "kind": "gridded_model_archive",
                        "url": url,
                        "output": str(path),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "fetched_at_utc": datetime.now(UTC).isoformat(),
                    }
                )
            request["cached"] = response is not None
            requests.append(request)
        sample = model_sample(response, instant) if response is not None and instant else None
        # Station series remain separately identified evidence. They are never
        # silently substituted for conditions at the photograph's location.
        station_samples = []
        for cached in cache:
            if (
                cached.get("provider") == "geosphere-austria"
                and cached.get("id") == place_id + "-stations"
            ):
                path = Path(cached["output"])
                if not path.is_absolute():
                    path = ROOT / path
                if digest(path) != cached["sha256"]:
                    raise ValueError("Station response checksum mismatch")
                evidence.append(
                    {**cached, "output": str(path), "automatic_condition_selection": False}
                )
                if instant and station_metadata:
                    station_samples.extend(
                        station_hour_samples(
                            read(path),
                            station_metadata,
                            instant,
                            place["latitude"],
                            place["longitude"],
                        )
                    )
        if station_samples:
            evidence.append(metadata_source)
        resolution = resolve_weather(confirmation, sample, time_error=time_error)
        if confirmation.get("basis") == "photo_and_nearby_station_inference":
            support = confirmation.get("station_support", {})
            supported = any(
                str(s["station_id"]) == str(support.get("station_id"))
                and s["distance_km"] <= support.get("maximum_distance_km", 20)
                and s["values"].get("so_h") is not None
                and s["values"]["so_h"] >= support.get("minimum_sunshine_hours", 0.5)
                and s["values"].get("so_h_flag") in (10, 11, 12, 20, 21, 22)
                for s in station_samples
            )
            if not supported:
                raise ValueError(
                    "The selected photo/station inference lacks its recorded sunshine evidence: "
                    + place_id
                )
        daylight = None
        if response and instant and response.get("daily", {}).get("sunrise"):
            rise, setting = response["daily"]["sunrise"][0], response["daily"]["sunset"][0]
            daylight = {
                "sunrise_utc": datetime.fromtimestamp(rise, UTC).isoformat(),
                "sunset_utc": datetime.fromtimestamp(setting, UTC).isoformat(),
                "inferred_capture_between_sunrise_and_sunset": rise <= instant["epoch"] <= setting,
            }
        records[place_id] = {
            **resolution,
            "place_id": place_id,
            "asset_id": asset_id,
            "photo_sha256": expected,
            "capture_record": capture,
            "capture_instant": instant,
            "requested_coordinates": [place["latitude"], place["longitude"]],
            "confirmation": confirmation,
            "source_records": evidence,
            "nearby_station_samples": station_samples,
            "daylight_check": daylight,
        }
    report = {
        "version": 1,
        "status": "resolved"
        if all(r["render_allowed"] for r in records.values())
        else "needs_review",
        "project": str(args.project.resolve()),
        "project_sha256": digest(args.project),
        "inputs": str(args.inputs.resolve()),
        "inputs_sha256": digest(args.inputs),
        "camera_timezone": camera_zone,
        "camera_timezone_basis": camera_basis,
        "camera_timezone_inference": inputs.get("camera_timezone_inference"),
        "places": records,
        "policy": "Explicitly documented photo-based time inferences are allowed. Preserve uncertainty, user observations and unmodified API evidence.",
    }
    write(output / "requests.json", {"requests": requests})
    cached_sources = {r["url"]: r for record in records.values() for r in record["source_records"]}
    write(local_cache, {"requests": list(cached_sources.values())})
    write(output / "evidence.json", report)
    print(
        json.dumps(
            {
                "report": str(output / "evidence.json"),
                "status": report["status"],
                "places": {
                    key: {
                        "condition": r["condition"],
                        "render_allowed": r["render_allowed"],
                        "hourly_weather_selected": r["historical_sample"] is not None,
                    }
                    for key, r in records.items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
