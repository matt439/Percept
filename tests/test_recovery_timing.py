import unittest

from percept.recovery_timing import summarize
from percept.recovery_timing_plan import APP_SCHEDULES, EXPIRY_MS, SCHEDULES, VARIANTS


def reports():
    records = {}
    for name, schedules in (("timing-scene", SCHEDULES), ("timing-app", APP_SCHEDULES)):
        trials = []
        for schedule in schedules:
            for variant in VARIANTS:
                read = variant == "persistent" or SCHEDULES[schedule]["look_ms"] < EXPIRY_MS
                recovered = variant == "persistent" or SCHEDULES[schedule]["pointer_ms"] < EXPIRY_MS
                trials.append(dict(schedule=schedule, variant=variant, verified_recovery=recovered,
                                   first_read_step=2 if read else None, looks_to_first_read=1 if read else None))
        records[name] = dict(browser_version="one", scene_qualification=True, policy_checks_passed=True, trials=trials)
    return records


class TimingDecisionTests(unittest.TestCase):
    def test_verified_gain_and_missing_first_read(self):
        result = summarize(reports(), True)
        self.assertIn("Keep Restore", result["decision"])
        self.assertIsNone(result["pairs"]["timing-app"]["delayed"]["looks_difference_persistent_minus_timed"])
        self.assertEqual(result["pairs"]["timing-scene"]["click-at"]["looks_difference_persistent_minus_timed"], 0)
        self.assertFalse(result["pairs"]["timing-scene"]["click-at"]["timed_recovered"])

    def test_qualification_and_policy_evidence_remain_separate(self):
        rows = reports()
        rows["timing-scene"]["scene_qualification"] = False
        result = summarize(rows, True)
        self.assertFalse(result["scene_qualification"])
        self.assertTrue(result["policy_checks_passed"])
        self.assertIn("Inconclusive", result["decision"])
        rows["timing-scene"]["scene_qualification"] = True
        rows["timing-app"]["policy_checks_passed"] = False
        result = summarize(rows, True)
        self.assertTrue(result["scene_qualification"])
        self.assertFalse(result["policy_checks_passed"])
        self.assertIn("Inconclusive", result["decision"])

    def test_missing_pair_and_duplicate_pair_are_rejected(self):
        rows = reports()
        last = rows["timing-app"]["trials"].pop()
        with self.assertRaisesRegex(ValueError, "Missing"):
            summarize(rows, True)
        rows["timing-app"]["trials"].extend([last, last])
        with self.assertRaisesRegex(ValueError, "duplicated"):
            summarize(rows, True)

    def test_app_needs_a_matched_and_qualified_scene(self):
        rows = reports()
        self.assertIn("Inconclusive", summarize(rows, False)["decision"])
        rows["timing-app"]["browser_version"] = "two"
        self.assertIn("Inconclusive", summarize(rows, True)["decision"])
        del rows["timing-app"]
        self.assertIn("Inconclusive", summarize(rows, True)["decision"])

    def test_early_recovery_lost_or_both_treatments_miss(self):
        rows = reports()
        trials = rows["timing-app"]["trials"]
        trials[1]["verified_recovery"] = False
        self.assertNotIn("Keep Restore", summarize(rows, True)["decision"])
        trials[3]["verified_recovery"] = False
        self.assertIn("no gain", summarize(rows, True)["decision"])
