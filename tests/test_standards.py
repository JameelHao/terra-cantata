import copy
import hashlib
import json
import re
import unittest
from pathlib import Path

from terra_cantata.standards import (
    CONDITIONS,
    STAGES,
    StandardViolation,
    check_events,
    check_examples,
    check_intake,
    check_job,
    check_weather,
    era5_condition,
    schema,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples/standards"


def load(name):
    return json.loads((EXAMPLES / name).read_text())


class StandardExamplesTest(unittest.TestCase):
    def setUp(self):
        self.intake = load("intake-report.json")
        self.weather = load("weather-evidence.json")
        self.job = load("render-job.json")
        self.events = [
            json.loads(line) for line in (EXAMPLES / "job-events.jsonl").read_text().splitlines()
        ]

    def violation(self, check, *args):
        with self.assertRaises(StandardViolation) as caught:
            check(*args)
        return " | ".join(caught.exception.problems)

    def test_examples_conform(self):
        summary = check_examples(EXAMPLES)
        self.assertEqual(summary["intake"], {"photos": 5, "places": 2, "visits": 2})
        self.assertEqual(summary["events"], {"events": 13})

    def test_vocabularies_agree_across_contracts_and_code(self):
        weather_conditions = schema("weather-evidence")["$defs"]["condition"]["enum"]
        library = json.loads((ROOT / "presets/weather-library.v1.json").read_text())
        self.assertEqual(tuple(weather_conditions), CONDITIONS)
        self.assertEqual(set(CONDITIONS), set(library["states"]))
        self.assertEqual(tuple(schema("render-job")["properties"]["until"]["enum"]), STAGES)
        self.assertEqual(tuple(schema("job-event")["properties"]["stage"]["enum"]), STAGES)

    def test_issue_codes_match_the_standard_document(self):
        text = (ROOT / "docs/standards.md").read_text()

        def documented(heading):
            section = text.split(heading, 1)[1].split("\n#", 1)[0]
            return set(re.findall(r"`([a-z_]+)`", section))

        self.assertEqual(
            documented("### 2.7 Intake issue codes"),
            set(schema("intake-report")["$defs"]["issue"]["properties"]["code"]["enum"]),
        )
        self.assertEqual(
            documented("### 3.6 Weather issue codes"),
            set(schema("weather-evidence")["$defs"]["issue"]["properties"]["code"]["enum"]),
        )
        self.assertEqual(
            documented("### 4.6 Error codes"),
            set(schema("job-event")["properties"]["error"]["properties"]["code"]["enum"]),
        )

    def test_examples_hold_no_personal_photo_data(self):
        for photo in self.intake["photos"]:
            synthetic = {
                hashlib.sha256(f"synthetic-photo-{i}".encode()).hexdigest() for i in range(1, 6)
            }
            self.assertIn(photo["sha256"], synthetic)
        for path in EXAMPLES.iterdir():
            self.assertNotIn("/Users/", path.read_text(), path.name)

    def test_intake_rejects_broken_references(self):
        report = copy.deepcopy(self.intake)
        report["visits"][1]["representative_photo_id"] = report["visits"][0]["photo_ids"][0]
        report["segments"][2]["photo_ids"].append(report["photos"][0]["id"])
        problems = self.violation(check_intake, report)
        self.assertIn("representative photo is not one of its photos", problems)
        self.assertIn("in segment-1 and segment-3", problems)

    def test_intake_rejects_inconsistent_photo_records(self):
        report = copy.deepcopy(self.intake)
        report["photos"][0]["orientation"] = "portrait"
        report["photos"][1]["id"] = "photo-000000000000"
        report["photos"][2]["recognition"]["candidates"].reverse()
        problems = self.violation(check_intake, report)
        self.assertIn("orientation contradicts", problems)
        self.assertIn("id must be photo-", problems)
        self.assertIn("ordered by confidence", problems)

    def test_place_sources_need_their_evidence(self):
        report = copy.deepcopy(self.intake)
        report["segments"][1]["status"] = "resolved"  # a visual vote must stay under review
        report["photos"][0]["recognition"]["candidates"][0]["confidence"] = 0.7
        report["photos"][4]["gps"] = None
        problems = self.violation(check_intake, report)
        self.assertIn("segment-2: a visual_vote placement needs review", problems)
        self.assertIn("segment-1: visual_landmark requires a landmark of innsbruck", problems)
        self.assertIn("segment-3: gps_cluster requires a photo with GPS", problems)

    def test_hosted_recognition_requires_consent(self):
        report = copy.deepcopy(self.intake)
        report["photos"][0]["recognition"]["backend"] = "cloud-vlm"
        self.assertIn("without recognizer_consent", self.violation(check_intake, report))
        report["options"]["recognizer_consent"] = True
        check_intake(report)

    def test_visits_are_maximal_runs_of_segments(self):
        report = copy.deepcopy(self.intake)
        # Splitting Bolzano's two consecutive days into two visits is not allowed.
        bolzano = report["visits"][1]
        second = dict(
            bolzano,
            id="bolzano-20251005",
            date="2025-10-05",
            start="2025-10-05T10:30:00+02:00",
            photo_ids=bolzano["photo_ids"][2:],
            representative_photo_id=bolzano["photo_ids"][2],
        )
        bolzano.update(
            photo_ids=bolzano["photo_ids"][:2],
            end="2025-10-04T15:00:00+02:00",
            representative_photo_id=bolzano["photo_ids"][0],
        )
        report["visits"].append(second)
        report["visit_order"].append(second["id"])
        self.assertIn("maximal runs", self.violation(check_intake, report))

    def test_intake_rejects_unordered_visits_and_bad_ids(self):
        report = copy.deepcopy(self.intake)
        report["visit_order"].reverse()
        problems = self.violation(check_intake, report)
        self.assertIn("visit_order must follow visit start times", problems)
        report = copy.deepcopy(self.intake)
        report["visits"][0]["id"] = "innsbruck-first"
        report["visit_order"][0] = "innsbruck-first"
        self.assertIn("id must be innsbruck-20251004", self.violation(check_intake, report))
        report = copy.deepcopy(self.intake)
        report["segments"][0]["id"] = "segment-9"
        self.assertIn("numbered segment-1", self.violation(check_intake, report))

    def test_intake_rejects_places_outside_region(self):
        report = copy.deepcopy(self.intake)
        report["region"]["north"] = 47.0
        self.assertIn("innsbruck: outside the report region", self.violation(check_intake, report))

    def test_weather_rejects_unsupported_condition_by_schema(self):
        evidence = copy.deepcopy(self.weather)
        evidence["visits"][0]["condition"] = "fog"
        self.assertIn("condition", self.violation(check_weather, evidence, self.intake))

    def test_weather_enforces_resolution_rules(self):
        evidence = copy.deepcopy(self.weather)
        evidence["visits"][0]["condition"] = "sunny"  # model estimate must equal its candidate
        evidence["visits"][1]["evidence_disagreement"] = False
        evidence["visits"][1]["status"] = "needs_review"  # render_allowed is still true
        problems = self.violation(check_weather, evidence, self.intake)
        self.assertIn("must equal the sample's candidate", problems)
        self.assertIn("evidence_disagreement must be True", problems)
        self.assertIn("render_allowed requires a resolved condition", problems)
        self.assertIn("disagreement issue without disagreement", problems)

    def test_weather_is_bound_to_its_intake_report(self):
        evidence = copy.deepcopy(self.weather)
        self.assertIn(
            "intake_sha256 does not match",
            self.violation(check_weather, evidence, self.intake, b"other bytes"),
        )
        evidence["visits"][0]["date"] = "2025-10-05"
        self.assertIn("date differs", self.violation(check_weather, evidence, self.intake))

    def test_weather_candidate_follows_its_classification(self):
        evidence = copy.deepcopy(self.weather)
        evidence["visits"][0]["sample"]["cloud_cover"] = 10.0  # 1 okta: sunny, not overcast
        evidence["visits"][1]["sample"]["weather_code"] = 3
        problems = self.violation(check_weather, evidence, self.intake)
        self.assertIn("candidate_condition must be sunny under era5_cloud_precip_v1", problems)
        self.assertIn("ERA5 samples carry no weather code", problems)

    def test_era5_classification_thresholds(self):
        self.assertEqual(era5_condition(25.0, 0.0, 0.0), "sunny")  # 2 oktas
        self.assertEqual(era5_condition(31.25, 0.0, 0.0), "partly_cloudy")  # 2.5 rounds up
        self.assertEqual(era5_condition(68.75, 0.0, 0.0), "overcast")  # 5.5 rounds up
        self.assertEqual(era5_condition(100.0, 0.19, None), "overcast")
        self.assertEqual(era5_condition(0.0, 0.2, None), "rain")
        self.assertEqual(era5_condition(0.0, 0.5, 0.1), "snow")
        self.assertIsNone(era5_condition(None, 0.0, 0.0))

    def test_only_free_commercial_providers_claim_commercial_use(self):
        evidence = copy.deepcopy(self.weather)
        evidence["provider"]["id"] = "open-meteo-archive"
        self.assertIn(
            "commercial_use must be requires_plan",
            self.violation(check_weather, evidence, self.intake),
        )

    def test_job_paths_and_frames(self):
        job = copy.deepcopy(self.job)
        job["workspace"] = "../elsewhere"
        job["frames"] = {"start": 10, "end": 10}
        problems = self.violation(check_job, job)
        self.assertIn("workspace must be a relative path", problems)
        self.assertIn("non-empty half-open range", problems)
        job = copy.deepcopy(self.job)
        job["until"] = "direct"
        job["frames"] = {"start": 0, "end": 24}
        self.assertIn("frames only apply", self.violation(check_job, job))
        job = copy.deepcopy(self.job)
        job["inputs"]["editorial"] = "/Users/someone/overrides.json"
        self.assertIn("editorial", self.violation(check_job, job))

    def test_events_follow_the_stage_lifecycle(self):
        events = copy.deepcopy(self.events)
        events[4], events[5] = events[5], events[4]
        for seq, event in enumerate(events):
            event["seq"] = seq
        problems = self.violation(check_events, events, self.job)
        self.assertIn("runs out of order", problems)

        events = copy.deepcopy(self.events)
        events[2]["done"] = 9
        events[4]["manifest"] = "intake/latest/manifest.json"
        problems = self.violation(check_events, events, self.job)
        self.assertIn("done exceeds total", problems)
        self.assertIn("manifest must be intake/", problems)

    def test_events_respect_until_and_required_fields(self):
        job = copy.deepcopy(self.job)
        job["until"] = "direct"
        self.assertIn("beyond until=direct", self.violation(check_events, self.events, job))
        events = copy.deepcopy(self.events)
        del events[-2]["error"]
        self.assertIn("error", self.violation(check_events, events, self.job))


if __name__ == "__main__":
    unittest.main()
