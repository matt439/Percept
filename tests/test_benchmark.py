import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept import (acquisition_benchmark, contrast_benchmark, cover_benchmark, navigation_benchmark,
                     overlay_benchmark, reading_benchmark, search_benchmark)
from percept.benchmark import run_suite


class BenchmarkIntegrationTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.out = self.folder / "evidence"
        self.opened = []
        self.unqualified = None
        self.frozen = {"percept/core.py": "before"}
        self.hashes = self.start_patch("percept.benchmark.input_hashes", return_value=self.frozen)
        self.start_patch("percept.benchmark.playwright_dependency", return_value=(Path("."), "pinned"))
        self.start_patch("percept.benchmark.subprocess.check_output", return_value="v22")
        self.report = self.start_patch("percept.benchmark_report.write_report")
        for module in (acquisition_benchmark, cover_benchmark, navigation_benchmark, reading_benchmark,
                       search_benchmark, contrast_benchmark, overlay_benchmark):
            mock = patch.object(module, "run_benchmark", side_effect=self.run_component)
            mock.start()
            self.addCleanup(mock.stop)

    def start_patch(self, name, **kwargs):
        mock = patch(name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def run_component(self, decklab, browser, out, *, held_back=False):
        manifest = json.loads((out.parent / "frozen-inputs.json").read_text(encoding="utf-8"))
        self.assertEqual(self.frozen, manifest["inputs_sha256"])
        self.assertEqual(json.loads(json.dumps(cover_benchmark.COVER_SETTINGS)), manifest["held_back_settings"])
        self.assertEqual(json.loads(json.dumps(overlay_benchmark.OVERLAY_SETTINGS)), manifest["overlay_settings"])
        self.opened.append((out.name, held_back))
        return dict(scene_qualification=out.name != self.unqualified, policy_checks_passed=True, browser_version="test")

    def run_local(self, **kwargs):
        return run_suite(self.folder / "checkout", None, self.out, **kwargs)

    def test_freezes_before_any_trial_and_opens_held_back_last(self):
        summary = self.run_local()
        self.assertTrue(summary["benchmark_verified"])
        self.assertEqual(self.opened, [("reading", False), ("cover", False), ("acquisition", False),
                                      ("navigation", False), ("search", False), ("contrast", False),
                                      ("overlay", False), ("held-back-cover", True), ("held-back-overlay", True)])
        self.assertEqual(summary, self.report.call_args.kwargs["suite"])
        with self.assertRaisesRegex(ValueError, "new evidence directory"):
            self.run_local()

    def test_failed_control_closes_held_back(self):
        self.unqualified = "navigation"
        summary = self.run_local()
        self.assertFalse(summary["benchmark_verified"])
        self.assertNotIn(("held-back-cover", True), self.opened)
        self.assertNotIn(("held-back-overlay", True), self.opened)
        self.assertIn("controls failed", summary["held_back_status"])

    def test_drift_before_held_back_blocks_it_and_drift_after_invalidates_it(self):
        changed = {"percept/core.py": "after"}
        for stage, hashes, cover, overlay in (
                ("before", [self.frozen, changed], False, False),
                ("between", [self.frozen, self.frozen, changed], True, False),
                ("after", [self.frozen, self.frozen, self.frozen, changed], True, True)):
            with self.subTest(stage=stage):
                self.out = self.folder / stage
                self.opened.clear()
                self.hashes.side_effect = hashes
                summary = self.run_local()
                self.assertFalse(summary["stable_inputs"])
                self.assertFalse(summary["benchmark_verified"])
                self.assertEqual(cover, ("held-back-cover", True) in self.opened)
                self.assertEqual(overlay, ("held-back-overlay", True) in self.opened)

    def test_development_run_remains_incomplete(self):
        summary = self.run_local(development_only=True)
        self.assertFalse(summary["benchmark_verified"])
        self.assertNotIn(("held-back-cover", True), self.opened)
        self.assertTrue(all(row["policy_checks_passed"] for row in summary["components"].values()))
