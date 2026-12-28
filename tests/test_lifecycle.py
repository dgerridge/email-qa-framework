import json
import tempfile
import unittest
from pathlib import Path

from email_qa_framework.adapters import FakeLifecycleAdapter, FileAdapter
from email_qa_framework.lifecycle import LifecycleService
from email_qa_framework.report import render_lifecycle_report
from email_qa_framework.store import SQLiteRunStore
from email_qa_framework.validation import SchemaValidationError, validate


ROOT = Path(__file__).parents[1]
CONFIG = json.loads((ROOT / "config/example-company.json").read_text())
CAMPAIGN = json.loads((ROOT / "examples/data/synthetic-campaign-ready.json").read_text())
SCENARIOS = ROOT / "examples/lifecycle"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.store = SQLiteRunStore(Path(self.tempdir.name) / "runs.sqlite3")
        self.service = LifecycleService(self.store)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_normal_lifecycle_is_durable_and_idempotent(self):
        run = self.service.start(CAMPAIGN, CONFIG)
        self.assertIn("verdict-review_required", render_lifecycle_report(run))
        adapter = FakeLifecycleAdapter(SCENARIOS / "normal-send.json")

        run = self.service.observe(run["run_id"], "approval", adapter, CONFIG)
        run = self.service.observe(run["run_id"], "audience", adapter, CONFIG)
        run = self.service.observe(run["run_id"], "deployment", adapter, CONFIG)
        run = self.service.observe(run["run_id"], "post_deployment", adapter, CONFIG)
        repeated = self.service.observe(run["run_id"], "post_deployment", adapter, CONFIG)

        self.assertEqual(repeated["campaign_state"], "completed")
        self.assertEqual(repeated["stage"], "post_deployment")
        self.assertEqual(repeated["qa_verdict"], "passed")
        self.assertEqual(len(repeated["observations"]), 5)
        self.assertIsNone(repeated["transitions"][0]["from_stage"])
        html = render_lifecycle_report(repeated)
        self.assertIn("Observation timeline", html)
        for label, value in (
            ("Sent", "99,500"),
            ("Delivered", "98,920"),
            ("Hard Bounces", "80"),
            ("Unique Clicks", "7,400"),
            ("Unsubscribes", "120"),
        ):
            self.assertIn(label, html)
            self.assertIn(value, html)
        self.assertIn("verdict-passed", html)
        validate(repeated, "qa_run")

    def test_rejected_approval_blocks_run(self):
        run = self.service.start(CAMPAIGN, CONFIG)
        adapter = FakeLifecycleAdapter(SCENARIOS / "normal-send.json")
        adapter.scenario["approval"] = {
            **adapter.scenario["approval"],
            "decision": "rejected",
            "note": "Offer terms require correction.",
        }

        run = self.service.observe(run["run_id"], "approval", adapter, CONFIG)

        self.assertEqual(run["qa_verdict"], "blocked")
        self.assertIn("verdict-blocked", render_lifecycle_report(run))

    def test_audience_anomaly_blocks_run(self):
        run = self.service.start(CAMPAIGN, CONFIG)
        adapter = FakeLifecycleAdapter(SCENARIOS / "unexpected-audience-growth.json")
        run = self.service.observe(run["run_id"], "audience", adapter, CONFIG)

        failed = {item["rule_id"] for item in run["findings"] if item["status"] == "fail"}
        self.assertEqual(run["qa_verdict"], "blocked")
        self.assertIn("audience.expected_volume", failed)
        self.assertIn("audience.required_suppressions", failed)

    def test_deployment_anomaly_blocks_run(self):
        run = self.service.start(CAMPAIGN, CONFIG)
        adapter = FakeLifecycleAdapter(SCENARIOS / "abnormal-deployment-volume.json")
        run = self.service.observe(run["run_id"], "audience", adapter, CONFIG)
        run = self.service.observe(run["run_id"], "deployment", adapter, CONFIG)

        volume = [item for item in run["findings"] if item["rule_id"] == "deployment.send_volume"]
        self.assertEqual(run["qa_verdict"], "blocked")
        self.assertEqual(volume[-1]["status"], "fail")

    def test_invalid_snapshot_is_rejected(self):
        with self.assertRaises(SchemaValidationError):
            validate({"schema_version": "0.2"}, "audience_snapshot")

    def test_missing_adapter_capability_is_recorded_as_unavailable(self):
        run = self.service.start(CAMPAIGN, CONFIG)
        adapter = FileAdapter(ROOT / "examples/data/synthetic-campaign-ready.json")
        run = self.service.observe(run["run_id"], "audience", adapter, CONFIG)

        latest = run["findings"][-1]
        self.assertEqual(latest["status"], "unavailable")
        self.assertEqual(latest["stage"], "audience")


if __name__ == "__main__":
    unittest.main()
