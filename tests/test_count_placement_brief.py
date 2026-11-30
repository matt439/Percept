import unittest

from percept.count_placement_brief import _decision
from percept.undo_placement_brief import PATHS


def episode(recovered, looks_left, applied=True):
    return dict(count_citations=[{"step": 1}], label_evidence=dict(draft_changed=applied),
                policy_passed=recovered, recovered=recovered, looks_remaining_at_apply=looks_left)


def comparison():
    rows = []
    for profile, search in PATHS:
        recovered = profile == "full" or (profile == "reference" and search == "coverage")
        left = {"full": 40, "reference": 26, "narrow": 0}[profile]
        rows.append({
            "profile": profile, "search": search,
            "current": episode(recovered, left),
            "beside-actions": episode(recovered or profile == "narrow", 20 if profile == "narrow" else left),
        })
    return rows


class CountPlacementBriefTests(unittest.TestCase):
    def test_more_looks_after_apply_count_as_a_gain_only_if_native_undo_recovers(self):
        pairs = comparison()
        self.assertEqual("use-beside-actions", _decision(pairs)[0])
        for row in pairs:
            if row["profile"] == "narrow":
                row["beside-actions"] = episode(False, 20)
        self.assertEqual("keep-current", _decision(pairs)[0])

    def test_gained_narrow_recovery_cannot_hide_a_lost_reference_path(self):
        pairs = comparison()
        outward = next(p for p in pairs if (p["profile"], p["search"]) == ("reference", "coverage"))
        outward["beside-actions"] = episode(False, 26)
        self.assertEqual("trade-off", _decision(pairs)[0])

    def test_native_restoration_is_verifiable_when_the_policy_does_not_report_completion(self):
        pairs = comparison()
        for row in pairs:
            if row["profile"] == "narrow":
                row["beside-actions"]["policy_passed"] = False
        self.assertEqual("use-beside-actions", _decision(pairs)[0])

    def test_a_verified_count_can_be_lost_on_a_path_that_previously_stopped_before_apply(self):
        pairs = comparison()
        narrow = next(row for row in pairs if row["profile"] == "narrow")
        narrow["current"] = episode(False, None, applied=False)
        narrow["beside-actions"] = episode(False, None, applied=False)
        narrow["beside-actions"]["count_citations"] = []
        self.assertEqual("trade-off", _decision(pairs)[0])

    def test_missing_baseline_count_or_full_recovery_makes_comparison_inconclusive(self):
        for profile, field, missing in (("reference", "count_citations", []), ("full", "recovered", False)):
            with self.subTest(profile=profile, field=field):
                pairs = comparison()
                arm = next(p["current"] for p in pairs if p["profile"] == profile)
                arm[field] = missing
                self.assertEqual("inconclusive", _decision(pairs)[0])
