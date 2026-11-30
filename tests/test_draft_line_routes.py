import unittest

from percept.draft_line_routes import _decision, _decision_findings, _gate, _same_search, cases
from percept.draft_wrap import PATHS, WRAPS


def preview():
    pairs = []
    for profile, search in PATHS:
        runs = [dict(profile=profile, search=search, wrap=wrap, count_steps=[2], apply_steps=[3])
                for wrap in WRAPS]
        pairs.append(dict(reader="follow-line", runs=runs))
    return dict(scene_qualification=True, policy_checks_passed=True, selected_wrap="native", pairs=pairs)


class DraftLineRoutesTests(unittest.TestCase):
    def test_gate_requires_supported_count_and_apply_on_every_selected_path(self):
        data = preview()
        self.assertEqual(_gate(data)[0], "native")
        data["pairs"][0]["runs"][0]["count_steps"] = []
        with self.assertRaisesRegex(ValueError, "disagrees"):
            _gate(data)
        data["selected_wrap"] = "after-open"
        self.assertEqual(_gate(data)[0], "after-open")
        data["pairs"][2]["runs"][1]["apply_steps"] = []
        data["selected_wrap"] = None
        self.assertIsNone(_gate(data)[0])
        data["policy_checks_passed"] = False
        with self.assertRaisesRegex(ValueError, "qualified"):
            _gate(data)

    def test_only_apply_receipt_may_change_before_new_editor_is_observed(self):
        row = {"milestones": [{}, {"steps": [2]}]}
        before = [dict(view=0, action="look", receipt="read"), dict(view=1, action="click", receipt="single")]
        after = [before[0].copy(), dict(view=1, action="click", receipt="dual")]
        self.assertTrue(_same_search(row, before, row, after))
        after[0]["receipt"] = "rejected"
        self.assertFalse(_same_search(row, before, row, after))
        no_apply = {"milestones": [{}, {"steps": []}]}
        self.assertFalse(_same_search(no_apply, before, no_apply, after[:1]))

    def test_omission_and_full_controls_must_witness_recovery_to_choose(self):
        pairs = []
        for case in cases():
            row = dict(verified_success=True, milestones=[{"verified": True}], treatment_reached=True,
                       routes={"native": {"activation_step": 2}})
            pairs.append(dict(profile=case.profile, scan_strategy=case.strategy, control=case.control,
                              comparable=case.control != "broken", control_expectation_met=bool(case.control),
                              outcome="unchanged", baseline=dict(row), candidate_run=dict(row)))
        pairs[1]["baseline"]["verified_success"] = False
        self.assertEqual(_decision(pairs)[0], "tie")  # The witnessed restoration still stands.
        pairs[1]["baseline"]["routes"] = {"native": {"activation_step": None}}
        pairs[1]["outcome"] = "gained"
        self.assertEqual(_decision(pairs)[0], "add")
        pairs[-1]["candidate_run"]["verified_success"] = False
        self.assertEqual(_decision(pairs)[0], "inconclusive")
        pairs[-1]["candidate_run"]["verified_success"] = True
        pairs[-3]["candidate_run"]["verified_success"] = False
        self.assertEqual(_decision(pairs)[0], "inconclusive")

    def test_unmet_leads_with_both_terminal_misses_even_when_another_path_gained(self):
        traces, pairs = {}, []
        for profile, activation in (("reference", 3), ("narrow", None)):
            pair = dict(profile=profile, scan_strategy="top-to-bottom", control=None)
            for side, click in (("baseline", None), ("candidate_run", activation)):
                name = profile + "-" + side
                traces[name] = [None] * 4
                pair[side] = dict(directory=name, layout=side, treatment_reached=True,
                                  routes={"native": {"activation_step": click}})
            pairs.append(pair)
        findings = _decision_findings(pairs, traces, "unmet", "Both designs missed.")
        self.assertEqual([(f["trace"][0], f["step"]) for f in findings], [
            ("narrow-baseline", 4), ("narrow-candidate_run", 4),
            ("reference-baseline", 4), ("reference-candidate_run", 3)])
        self.assertEqual(findings[0]["outcome"], "Both designs missed.")


if __name__ == "__main__":
    unittest.main()
