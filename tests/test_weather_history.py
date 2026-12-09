"""Preserve time inference provenance and correctly align historical evidence."""

import copy
from datetime import datetime
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
from terra_cantata.weather.history import (
    UnresolvedCaptureTime,
    archive_url,
    capture_time,
    model_sample,
    require_render_weather,
    resolve_weather,
    station_hour_samples,
    wmo_condition,
)


class HistoricalWeatherTests(unittest.TestCase):
    def test_missing_camera_timezone_never_uses_destination_timezone(self):
        with self.assertRaises(UnresolvedCaptureTime):
            capture_time(
                {"recorded_datetime": "2026:01:25 17:13:45"}, destination_timezone="Europe/Vienna"
            )

    def test_confirmed_timezone_handles_winter_summer_and_date_changes(self):
        for raw, local in [
            ("2026:01:25 17:13:45", "2026-01-25T10:13:45+01:00"),
            ("2026:07:25 17:13:45", "2026-07-25T11:13:45+02:00"),
            ("2025:12:08 02:00:00", "2025-12-07T19:00:00+01:00"),
        ]:
            actual = capture_time(
                {"recorded_datetime": raw},
                camera_timezone="Asia/Shanghai",
                destination_timezone="Europe/Vienna",
            )
            self.assertEqual(actual["local"], local)

    def test_explicit_offset_and_conflicts(self):
        capture = {"recorded_datetime": "2026:01:25 17:13:45", "offset_time_original": "+08:00"}
        self.assertEqual(
            capture_time(capture, destination_timezone="Europe/Vienna")["local"],
            "2026-01-25T10:13:45+01:00",
        )
        with self.assertRaisesRegex(UnresolvedCaptureTime, "conflicts"):
            capture_time(
                capture, camera_timezone="Europe/Vienna", destination_timezone="Europe/Vienna"
            )

    def test_inferred_camera_time_and_photo_weather_are_not_user_confirmations(self):
        instant = capture_time(
            {"recorded_datetime": "2026:01:25 17:13:45"},
            camera_timezone="Asia/Shanghai",
            camera_timezone_basis="inferred_from_photo_daylight",
            destination_timezone="Europe/Vienna",
        )
        self.assertEqual(instant["local"], "2026-01-25T10:13:45+01:00")
        self.assertEqual(instant["basis"], "inferred_from_photo_daylight")
        result = resolve_weather(
            {
                "condition": "sunny",
                "basis": "photo_and_nearby_station_inference",
                "excluded_conditions": ["overcast"],
            },
            {"candidate_condition": "overcast"},
        )
        self.assertEqual(result["basis"], "photo_and_nearby_station_inference")
        self.assertTrue(result["render_allowed"])
        self.assertTrue(result["evidence_disagreement"])

    def test_station_hour_uses_containing_interval_and_preserves_missing_values(self):
        instant = capture_time(
            {"recorded_datetime": "2026:01:25 17:13:45"},
            camera_timezone="Asia/Shanghai",
            destination_timezone="Europe/Vienna",
        )
        response = {
            "timestamps": ["2026-01-25T09:00+00:00", "2026-01-25T10:00+00:00"],
            "features": [
                {
                    "properties": {
                        "station": 9,
                        "parameters": {
                            "so_h": {"unit": "h", "data": [0.6, 1.0]},
                            "so_h_flag": {"unit": "code", "data": [10, 10]},
                            "rr": {"unit": "mm", "data": [0, None]},
                        },
                    }
                }
            ],
        }
        metadata = {
            "stations": [
                {"id": 9, "name": "Bad Goisern", "lat": 47.62194, "lon": 13.64472, "altitude": 538}
            ]
        }
        result = station_hour_samples(response, metadata, instant, 47.562, 13.646)[0]
        self.assertEqual(result["values"]["so_h"], 1.0)
        self.assertIsNone(result["values"]["rr"])
        self.assertAlmostEqual(result["distance_km"], 6.666, places=2)
        self.assertEqual(result["interval_start_utc"], "2026-01-25T09:00:00+00:00")
        self.assertEqual(
            station_hour_samples(
                response, metadata, {**instant, "epoch": instant["epoch"] + 3600}, 47.562, 13.646
            ),
            [],
        )
        bad = copy.deepcopy(response)
        bad["features"][0]["properties"]["parameters"]["rr"]["data"] = [None]
        with self.assertRaisesRegex(ValueError, "lengths"):
            station_hour_samples(bad, metadata, instant, 47.562, 13.646)

    def test_ambiguous_or_nonexistent_camera_wall_time_is_not_guessed(self):
        for raw in ("2026:03:29 02:30:00", "2026:10:25 02:30:00"):
            with self.assertRaises(UnresolvedCaptureTime):
                capture_time(
                    {"recorded_datetime": raw},
                    camera_timezone="Europe/Vienna",
                    destination_timezone="Europe/Vienna",
                )

    def test_request_pins_model_timezone_and_epoch_timestamps(self):
        query = parse_qs(urlsplit(archive_url(47.562, 13.646, "2026-01-25", "Europe/Vienna")).query)
        self.assertEqual(query["models"], ["ecmwf_ifs"])
        self.assertEqual(query["timeformat"], ["unixtime"])
        self.assertEqual(query["timezone"], ["Europe/Vienna"])
        with self.assertRaises(ValueError):
            archive_url(100, 13, "2026-01-25", "Europe/Vienna")

    def test_hourly_totals_use_the_containing_interval_and_null_remains_null(self):
        instant = capture_time(
            {"recorded_datetime": "2026:01:25 17:13:45"},
            camera_timezone="Asia/Shanghai",
            destination_timezone="Europe/Vienna",
        )
        t = int(datetime.fromisoformat("2026-01-25T09:00:00+00:00").timestamp())
        data = {
            "hourly_units": {"time": "unixtime", "sunshine_duration": "s"},
            "hourly": {
                "time": [t, t + 3600],
                "weather_code": [3, 2],
                "sunshine_duration": [36 * 60, 60 * 60],
                "rain": [None, 0],
                "cloud_cover": [93, 60],
            },
        }
        sample = model_sample(data, instant)
        self.assertEqual(sample["instantaneous"]["weather_code"], 3)
        self.assertEqual(sample["preceding_hour_totals_or_means"]["sunshine_duration"], 3600)
        self.assertIsNone(sample["instantaneous"]["temperature_2m"])
        last = {**instant, "epoch": t + 3700}
        self.assertFalse(model_sample(data, last)["interval_complete"])
        bad = copy.deepcopy(data)
        bad["hourly"]["rain"] = [0]
        with self.assertRaisesRegex(ValueError, "lengths"):
            model_sample(bad, instant)

    def test_negative_confirmation_does_not_invent_sunny_weather(self):
        result = resolve_weather(
            {"excluded_conditions": ["overcast"]}, {"candidate_condition": "overcast"}
        )
        self.assertIsNone(result["condition"])
        self.assertFalse(result["render_allowed"])
        self.assertTrue(result["evidence_disagreement"])
        with self.assertRaisesRegex(ValueError, "hallstatt"):
            require_render_weather({"places": {"hallstatt": result}}, ["hallstatt"])

    def test_user_confirmation_survives_model_disagreement_without_rewriting_evidence(self):
        sample = {"candidate_condition": "overcast", "instantaneous": {"cloud_cover": 93}}
        result = resolve_weather({"condition": "sunny"}, sample)
        self.assertEqual(result["condition"], "sunny")
        self.assertEqual(result["historical_sample"]["instantaneous"]["cloud_cover"], 93)
        self.assertTrue(result["evidence_disagreement"])
        self.assertTrue(result["render_allowed"])

    def test_compatible_model_estimate_is_automatic_but_cannot_bypass_an_exclusion(self):
        sample = {"candidate_condition": "partly_cloudy"}
        self.assertTrue(resolve_weather({}, sample)["render_allowed"])
        self.assertEqual(resolve_weather({}, sample)["basis"], "historical_model_estimate")
        self.assertFalse(
            resolve_weather({"accept_model_estimate": False}, sample)["render_allowed"]
        )
        self.assertFalse(
            resolve_weather(
                {"accept_model_estimate": True, "excluded_conditions": ["partly_cloudy"]}, sample
            )["render_allowed"]
        )

    def test_missing_or_unsupported_codes_never_default_to_clear_or_snow(self):
        for code in (None, 45, 48, 56, 57, 95, 99, 999, True, "3"):
            self.assertIsNone(wmo_condition(code))
        self.assertEqual(wmo_condition(71), "snow")
        self.assertEqual(wmo_condition(3), "overcast")


if __name__ == "__main__":
    unittest.main()
