import unittest

from percept.conformance import check_trace
from percept.conformance_policy import exercise
from percept.demo import Synthetic


class StationaryPage(Synthetic):
    def scroll(self, x, y, dx, dy):
        return False


class AdapterConformanceTest(unittest.TestCase):
    def test_probe_exercises_current_view_and_dispatch(self):
        page = StationaryPage("near")
        result = exercise(page)
        self.assertEqual({"stale_view": True, "rejected_ref": True, "no_effect_input": True,
                          "false_completion": True}, check_trace(result))
        self.assertEqual([], page.history)
        self.assertEqual(1, len(result["conformance_dispatch"]))

    def test_receipts_alone_cannot_prove_that_an_input_was_suppressed_or_delivered(self):
        result = exercise(StationaryPage("near"))
        result["conformance_dispatch"].clear()
        self.assertFalse(check_trace(result)["no_effect_input"])
        result["conformance_dispatch"].append(dict(operation="click", x=0, y=0))
        checks = check_trace(result)
        self.assertFalse(checks["stale_view"])
        self.assertFalse(checks["rejected_ref"])

    def test_an_evaluator_that_accepts_false_completion_fails_conformance(self):
        result = exercise(StationaryPage("near"))
        result["evaluation"]["verified_success"] = True
        self.assertFalse(check_trace(result)["false_completion"])

    def test_stale_action_cannot_use_a_point_from_an_unrelated_projection(self):
        result = exercise(StationaryPage("near"))
        result["trace"][1]["action"]["point_css_px"] = dict(x=1, y=1)
        self.assertFalse(check_trace(result)["stale_view"])


if __name__ == "__main__":
    unittest.main()
