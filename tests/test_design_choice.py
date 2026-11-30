from copy import deepcopy
import unittest

from percept.design_choice import decide
from percept.suite_adapters import get_adapter
from percept.suite_matrix import _digest, _role_versions


OUTWARD = "default/reference/coverage"
TOP = "default/reference/top-to-bottom"


def comparison(layout, ordinal, strategy, native_recovers, candidate_recovers):
    rows = []
    for side, design, recovers in (("baseline", "native", native_recovers),
                                    ("candidate", layout, candidate_recovers)):
        read = 2 if recovers else None
        rows.append(dict(scenario="raised-undo" if layout == "raised-undo" else "undo-recovery",
                         task="marwyn", side=side, ordinal=ordinal, layout=design,
                         profile="reference", rendering="default", scan_strategy=strategy,
                         fixture_qualified=True, comparable=True, verified_success=recovers,
                         history_inputs={"application_source": "tree", "toolchain": {"browser": "1"}},
                         first_read_looks=0 if recovers else None, first_read_step=read,
                         milestones=[dict(label=label, verified=step is not None, steps=[step] if step else [])
                                     for label, step in (("Temporary draft applied", 1), ("Undo read after Apply", read),
                                                         ("Original editor restored", read))],
                         steps=["apply", "restore" if recovers else "search", "stop"],
                         original_box=[1, 2, 3, 4], displacement_css_px=[0, 0] if side == "baseline" else [0, -1],
                         evaluation_sha256=str(recovers), start_sha256="start"))
    return rows


def snapshot(rows, inputs="same"):
    return dict(application="decklab", application_revision="pin", episodes=rows, input_sha256={"file": inputs})


class DesignChoiceTests(unittest.TestCase):
    def setUp(self):
        self.rows = (comparison("raised-undo", 1, "coverage", True, False)
                     + comparison("row-undo", 2, "coverage", True, False)
                     + comparison("raised-undo", 3, "top-to-bottom", False, True)
                     + comparison("row-undo", 4, "top-to-bottom", False, False))

    def result(self, rows, *requirements, outcome="recovery"):
        return decide([(snapshot(rows), "public/index.html")], requirements, outcome)

    def test_required_outcome_and_order(self):
        outward = self.result(self.rows, OUTWARD)
        self.assertEqual(("recommend", ["native"]), (outward["status"], outward["selected"]))
        required = next(row for row in outward["conditions"] if row["required"])
        citation = required["layouts"]["native"]["citations"][-2]
        self.assertEqual(("Original editor restored", "public/index.html#pair-1-baseline-2"),
                         (citation["label"], citation["href"]))
        self.assertIsNone(required["layouts"]["raised-undo"]["look_delta_from_native"])
        both = self.result(self.rows, OUTWARD, TOP)
        self.assertEqual("unmet", both["status"])
        self.assertEqual({"native": [TOP], "raised-undo": [OUTWARD], "row-undo": [OUTWARD, TOP]}, both["missed"])
        reverse = self.result(list(reversed(self.rows)), TOP, OUTWARD)
        self.assertEqual(both, reverse)
        tied = self.result(self.rows, OUTWARD, TOP, outcome="apply")
        self.assertEqual("tie", tied["status"])
        self.assertEqual(3, len(tied["selected"]))

    def test_csv_treatment_evaluator_membership_follows_the_frozen_release(self):
        adapter = get_adapter("decklab")
        treatment = {"percept/csv_treatment.cjs": "a" * 64}
        worker = {"percept/decklab_worker.cjs": "b" * 64}
        template = {"percept/csv_template_evidence.py": "c" * 64}
        old = _role_versions(adapter, {**treatment, **worker}, False)
        new = _role_versions(adapter, {**treatment, **worker, **template}, False)
        self.assertEqual(_digest({**treatment, **worker}), old["fixture_version"])
        self.assertEqual(old["fixture_version"], new["fixture_version"])
        self.assertEqual(_digest(worker), old["evaluator_version"])
        self.assertEqual(_digest({**treatment, **worker, **template}), new["evaluator_version"])

    def test_missing_condition_cannot_support_a_three_way_decision(self):
        result = self.result(self.rows[:-2], OUTWARD, TOP)
        self.assertEqual("inconclusive", result["status"])
        missing = next(row for row in result["conditions"] if row["condition"] == TOP)
        self.assertIn("row-undo", " ".join(missing["issues"]))
        self.assertFalse(missing["layouts"])
        self.assertTrue(missing["pair_links"])
        self.assertEqual("recommend", self.result(self.rows[:-2], OUTWARD)["status"])

    def test_identical_policy_verdict_does_not_resolve_baseline_disagreement(self):
        for field in ("start_sha256", "steps", "original_box"):
            with self.subTest(field=field):
                rows = deepcopy(self.rows)
                rows[2][field] = "different"
                if field == "start_sha256":
                    rows[3][field] = "different"
                result = self.result(rows, OUTWARD)
                self.assertEqual("inconclusive", result["status"])
                self.assertIn("native baseline differs", str(result["conditions"]))

    def test_candidate_started_in_a_different_state(self):
        self.rows[1]["start_sha256"] = "changed seed"
        result = self.result(self.rows, OUTWARD)
        self.assertEqual("inconclusive", result["status"])
        required = next(row for row in result["conditions"] if row["required"])
        self.assertIn("lacks matching, qualified inputs", " ".join(required["issues"]))

    def test_frozen_provenance_is_required_within_and_across_paths(self):
        for split in (2, 4):
            with self.subTest(split=split):
                sources = [(snapshot(self.rows[:split]), "a/index.html"),
                           (snapshot(self.rows[split:], inputs="different"), "b/index.html")]
                result = decide(sources, (OUTWARD, TOP))
                self.assertEqual(("inconclusive", []), (result["status"], result["selected"]))
                self.assertIn("incompatible frozen inputs", str(result["issues"]))

    def test_unqualified_or_uncited_outcomes_do_not_preserve_recovery(self):
        self.rows[1]["comparable"] = False
        self.assertEqual("inconclusive", self.result(self.rows, OUTWARD)["status"])
        self.rows[1]["comparable"] = True
        for row in (self.rows[0], self.rows[2]):
            row["milestones"][-1]["steps"] = []
        self.assertEqual("unmet", self.result(self.rows, OUTWARD)["status"])

    def test_interrupted_native_is_a_different_start(self):
        for row in self.rows[:2]:
            row["recovery_condition"] = "interrupted"
        self.assertEqual("inconclusive", self.result(self.rows, OUTWARD)["status"])

    def test_requirements_reject_typographical_errors(self):
        with self.assertRaisesRegex(ValueError, "rendering/profile/strategy"):
            self.result(self.rows, "default/reference/outward")
