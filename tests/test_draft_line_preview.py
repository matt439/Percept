import unittest

from percept.draft_line_preview import CONDITIONS, PATHS, WRAPS, _comparison, _selection, _standard_tradeoff


def episode(reached):
    return dict(count_steps=[8] if reached else [], apply_steps=[15] if reached else [],
                looks_to_supported_count=7 if reached else None, fixed_sha256="same start",
                checks={"geometry": True}, preview_sha256="same rendered capture")


class PreviewDecisionTests(unittest.TestCase):
    def test_follow_line_selection_requires_count_and_apply_on_every_path(self):
        rows = {condition: episode(True) for condition in CONDITIONS}
        self.assertEqual("native", _selection(rows, True))
        rows["follow-line", "reference", "top-to-bottom", "native"]["apply_steps"] = []
        self.assertEqual("after-open", _selection(rows, True))
        rows["follow-line", "full", "coverage", "after-open"]["count_steps"] = []
        self.assertIsNone(_selection(rows, True))
        self.assertIsNone(_selection({condition: episode(True) for condition in CONDITIONS}, False))

    def test_reader_changes_compare_identical_capture_and_keep_missed_cost_unset(self):
        left, right = episode(False), episode(True)
        pair = _comparison(left, right, True, same_preview=True)
        self.assertEqual(1, pair["count_and_apply_change"])
        self.assertIsNone(pair["difference_in_looks_to_supported_count"])
        right["preview_sha256"] = "another capture"
        self.assertIsNone(_comparison(left, right, True, same_preview=True)["count_and_apply_change"])
        self.assertTrue(_comparison(left, right, True)["qualified"])

    def test_decision_names_standard_reader_regression_when_follow_line_candidate_qualifies(self):
        rows = {condition: episode(True) for condition in CONDITIONS}
        for profile, search in PATHS:
            rows["follow-line", profile, search, WRAPS[0]] = episode(False)
        rows["standard", "reference", "coverage", WRAPS[1]] = episode(False)
        self.assertEqual("after-open", _selection(rows, True))
        self.assertIn("lost reference coverage", _standard_tradeoff(rows))
