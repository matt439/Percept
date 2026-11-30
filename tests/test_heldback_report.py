from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.heldback_report import _check_plan, _decision, _endpoint, _search_links, _stability_summary
from percept.suite_adapters import get_adapter


class HeldBackReportTest(unittest.TestCase):
    def test_selection_can_be_verified_even_when_the_whole_task_misses(self):
        row = dict(policy_valid=True, verified_success=False,
                   milestones=[dict(label="Marwyn selected", verified=True, steps=[8])])
        self.assertTrue(_endpoint(row, "Marwyn selected"))
        row["milestones"][0]["steps"] = []
        with self.assertRaisesRegex(ValueError, "citation"):
            _endpoint(row, "Marwyn selected")

    def test_pre_apply_miss_limits_placement_advice_after_an_endpoint_disagreement(self):
        pair = dict(comparable=True, baseline=dict(treatment_reached=True), candidate_run=dict(treatment_reached=False))
        self.assertIn("ended before", _decision(pair, [True, False], ["Native Undo", "Raised Undo"]))
        pair["candidate_run"]["treatment_reached"] = True
        self.assertIn("Keep Native Undo", _decision(pair, [True, False], ["Native Undo", "Raised Undo"]))
        pair["comparable"] = False
        self.assertIn("inconclusive", _decision(pair, [True, False], ["Native Undo", "Raised Undo"]))

    def test_repeating_a_miss_and_matching_a_prediction_have_independent_denominators(self):
        def row(success):
            return dict(policy_valid=True, milestones=[dict(label="Original editor restored",
                        verified=success, steps=[2] if success else [])])
        pairs = [dict(task="marwyn", scan_strategy="coverage", case=case, prediction=[True, False],
                      comparable=True, baseline=row(was), candidate_run=row(False),
                      baseline_label="Native Undo", candidate_label="Raised Undo")
                 for case, was in [("baseline", False), ("distractor", False), ("fixation", True)]]
        text = _stability_summary(pairs)
        self.assertIn("1 of 2 held-back pairs reproduced", text)
        self.assertIn("1 of 2 qualified held-back pairs matched", text)
        self.assertIn('href="#pair-1"', text)
        self.assertIn('href="#pair-3"', text)
        self.assertNotIn('href="#pair-2"', text)
        pairs[0]["comparable"] = False
        text = _stability_summary(pairs)
        self.assertIn("Baseline comparison unavailable for 2 of 2", text)
        self.assertIn("1 of 2 qualified held-back pairs matched", text)
        self.assertNotIn("held-back pairs reproduced", text)
        pairs[1]["comparable"] = False
        self.assertIn("1 of 1 qualified held-back pairs matched", _stability_summary(pairs))

    def test_prediction_substitution_and_duplicate_conditions_cannot_pass_freeze(self):
        adapter = get_adapter()
        plans, pairs = [], []
        for name, case, strategy in product(("raised-undo", "commander-entry"),
                                            ("baseline", "fixation", "paraphrase", "distractor"),
                                            ("coverage", "top-to-bottom", "cue-following")):
            scenario = adapter.scenarios[name]
            plans.append(dict(task=scenario.task.id, scenario=name, case=case, strategy=strategy,
                              layouts=["native", scenario.candidate], prediction=[True, False],
                              endpoint="Marwyn selected" if name == "commander-entry" else "Original editor restored",
                              prompt="Read the count and undo", fixation=dict(x=196.5, y=426)))
            pairs.append(dict(task=scenario.task.id, scenario=name, case=case, scan_strategy=strategy,
                              candidate=scenario.candidate, profile="reference", rendering="default",
                              prediction=[True, False]))
        _check_plan(plans, pairs, adapter)
        with self.assertRaisesRegex(ValueError, "omits"):
            _check_plan(plans[:-1], pairs[:-1], adapter)
        altered = deepcopy(pairs)
        altered[2]["prediction"][0] = False
        with self.assertRaisesRegex(ValueError, "prediction"):
            _check_plan(plans, altered, adapter)
        with self.assertRaisesRegex(ValueError, "frozen plan"):
            _check_plan([*plans[:-1], plans[0]], [*pairs[:-1], pairs[0]], adapter)

    def test_fallback_cites_an_admitted_look_under_the_declared_search(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = root / "episode" / "evidence"
            evidence.mkdir(parents=True)
            fixation = dict(x=8, y=8)
            decisions = [dict(step=1, reason="follow visible control cue"),
                         dict(step=2, reason="sweep after unproductive cue")]
            trace = dict(search=dict(strategy="cue-following", initial_fixation=fixation, prompt="restore",
                                     decisions=decisions))
            (evidence / "policy-trace.json").write_text(json.dumps(trace))
            (evidence / "summary.json").write_text(json.dumps(dict(search_condition=dict(
                case="baseline", distractor_qualified=True))))
            plan = dict(prompt="restore", strategy="cue-following", fixation=fixation, case="baseline")
            row = dict(directory="episode", policy_valid=True, fixture_qualified=True, prompt="restore", fixation=fixation,
                       search_decisions=decisions)
            steps = [dict(action=dict(type="look"), receipt=dict(status="applied"),
                          view=dict(fixation_css_px=fixation)) for _ in range(2)]
            self.assertIn("Sweep after unproductive cue · 2", _search_links(root, "evidence", row, plan, steps, str))
            steps[-1]["receipt"]["status"] = "stale"
            with self.assertRaisesRegex(ValueError, "admitted look"):
                _search_links(root, "evidence", row, plan, steps, str)


if __name__ == "__main__":
    unittest.main()
