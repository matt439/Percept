import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.decklab_review_integrity import validate_trial
from percept.decklab_review_policy import run_review_policy
from percept.demo import Synthetic


class DiscoveryIntegrityTest(unittest.TestCase):
    def setUp(self):
        browser = Synthetic("near")
        self.scene = {"target": "Apply", "effect": "[data-applied]"}
        self.trial = {"condition": "reference", "viewport_width": browser.viewport.width, "policy_outcome": "pass"}
        self.result = run_review_policy(browser, [{"label": "Apply", "mode": "click"}], "reference")

    def verify(self):
        with TemporaryDirectory() as directory:
            saved = Path(directory) / "trace.json"
            saved.write_text(json.dumps(self.result), encoding="utf-8")
            validate_trial(saved, self.trial, self.scene)

    def test_check_projected_click_and_paid_looks(self):
        self.verify()
        self.result["metrics"]["looks"] += 1
        with self.assertRaisesRegex(ValueError, "look counts"):
            self.verify()

    def test_reject_milestone_from_different_control(self):
        self.result["policy"]["milestones"][0]["observed_text"] = "Undo"
        with self.assertRaisesRegex(ValueError, "claimed label"):
            self.verify()
