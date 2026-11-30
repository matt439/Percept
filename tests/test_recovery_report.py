import json
from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.core import ROOT
from percept.suite_adapters import get_adapter
from percept.suite_types import SuiteCase


class LinkedPage(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.links = []
        self.words = []
        self.feed(path.read_text("utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])

    def handle_data(self, data):
        self.words.extend(data.split())


def measurement(case, layout, restored):
    interrupted = case.recovery_condition == "interrupted"
    checkpoint = 2 if case.task.id == "marwyn" else 1
    resumed = checkpoint + 2 if interrupted else checkpoint
    recovery = dict(name=case.recovery_condition, checkpoint_step=checkpoint,
                    modal_step=checkpoint if interrupted else None,
                    dismiss_step=resumed - 1 if interrupted else None, resume_step=resumed,
                    prefix_sha256="a" * 64)
    milestone = "Original editor restored" if case.task.id == "marwyn" else "The binned image returned to the gallery"
    return dict(layout=layout, fixture_qualified=True, fixture_intact=True, treatment_verified=True,
                start_sha256="d" * 64, seed=0, budgets={"looks_remaining": 40, "actions_remaining": 60},
                verified_success=restored, treatment_reached=True, policy_valid=True, recovery=recovery,
                first_read_looks=2 if restored else None, first_read_step=5 if restored else None,
                milestones=[dict(label=milestone, verified=restored, citation_required=True,
                                 steps=[6] if restored else [])],
                original_box=dict(x=30, y=80, width=50, height=24),
                displacement_css_px=dict(x=0, y=0 if layout == "native" else -30), evidence_errors=[],
                history_inputs=dict(version=1, rendering={"name": "default"}, budgets={"looks": 40},
                                    toolchain={"browser": "test"}, fixture="test", policy_version="a" * 64))


def matrix_for(app, outcomes=None):
    adapter = get_adapter(app)
    scenario = adapter.scenarios["raised-undo" if app == "decklab" else "gallery-restore"]
    searches = [("full", "coverage"), ("reference", "coverage")]
    if app == "decklab":
        searches.append(("reference", "top-to-bottom"))
    pairs = []
    for profile, strategy in searches:
        for condition in ("uninterrupted", "interrupted"):
            case = SuiteCase(scenario, profile, "default", strategy, recovery_condition=condition)
            # Both placements preserve the uninterrupted workflow. After the interruption,
            # the reference search succeeds only with the proposed placement.
            recovered = (profile == "full" or condition == "uninterrupted", True)
            if outcomes:
                recovered = outcomes.get((profile, strategy, condition), recovered)
            outcome = "unchanged" if recovered[0] == recovered[1] else "gained" if recovered[1] else "lost"
            pairs.append(dict(scenario=scenario.id, profile=profile, scan_strategy=strategy,
                              rendering="default", recovery_condition=condition, control=None,
                              task=case.task.id, candidate=case.candidate, comparable=True, outcome=outcome,
                              baseline_label=case.task.layouts["native"], candidate_label=case.task.layouts[case.candidate],
                              baseline=measurement(case, "native", recovered[0]),
                              candidate_run=measurement(case, case.candidate, recovered[1])))
    plan_file = "percept/recovery_plan.py"
    inputs = {plan_file: sha256((ROOT / plan_file).read_bytes()).hexdigest()}
    return dict(application=app, application_revision=adapter.pin, kind="percept-suite", version=2,
                input_sha256=inputs, unchanged_inputs=True, qualified_suite=True,
                max_looks=None, pairs=pairs)


class RecoveryReportTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.matrices = {app: matrix_for(app) for app in ("auradream", "decklab")}

    def export(self):
        from percept.recovery_report import write_recovery_report

        for app, matrix in self.matrices.items():
            folder = self.root / app
            folder.mkdir(exist_ok=True)
            (folder / "matrix.json").write_text(json.dumps(matrix), encoding="utf-8")

        def verified_snapshot(path, output):
            # build_snapshot separately tests verification against private measurements.
            # Its public replay has one anchor per verified step, including unsuccessful episodes.
            matrix = self.matrices[path.parent.name]
            episodes, anchors = [], []
            for ordinal, pair in enumerate(matrix["pairs"], 1):
                for side, key in (("baseline", "baseline"), ("candidate", "candidate_run")):
                    row = pair[key]
                    episodes.append(dict(row, ordinal=ordinal, side=side, steps=["f" * 64] * 7))
                    anchors.extend(f'<p id="pair-{ordinal}-{side}-{n}"></p>' for n in range(1, 8))
                anchors.append(f'<p id="pair-{ordinal}"></p>')
            output.mkdir(parents=True)
            (output / "index.html").write_text("".join(anchors), encoding="utf-8")
            return dict(application=matrix["application"], application_revision=matrix["application_revision"],
                        episodes=episodes)

        with patch("percept.recovery_report.build_snapshot", side_effect=verified_snapshot):
            return write_recovery_report(self.root, self.root / "brief")

    def test_movable_brief_links_to_resume_reading_recovery_and_miss(self):
        page = self.export()
        moved = page.parent.rename(self.root / "moved")
        doc = LinkedPage(moved / page.name)
        self.assertTrue({"decklab", "auradream"} <= doc.ids)
        self.assertIn("Prefer Undo raised by 300 CSS pixels.", " ".join(doc.words))
        for href in doc.links:
            name, _, anchor = href.partition("#")
            target = moved / name if name else moved / page.name
            self.assertTrue(target.is_file(), href)
            if anchor:
                self.assertIn(anchor, LinkedPage(target).ids, href)
        # Pair 4 is the interrupted reference coverage case in both apps.
        self.assertIn("decklab/index.html#pair-4-baseline-7", doc.links)
        self.assertIn("decklab/index.html#pair-4-candidate-2", doc.links)
        self.assertIn("decklab/index.html#pair-4-candidate-4", doc.links)
        self.assertIn("auradream/index.html#pair-4-candidate-5", doc.links)
        self.assertIn("auradream/index.html#pair-4-candidate-6", doc.links)

    def test_missing_interrupted_case_is_inconclusive(self):
        self.matrices["decklab"]["pairs"].pop()
        words = " ".join(LinkedPage(self.export()).words).casefold()
        self.assertIn("inconclusive", words)
        self.assertIn("top", words)

    def test_independently_saved_matrices_must_establish_the_decision_rule(self):
        key = "percept/recovery_plan.py"
        del self.matrices["decklab"]["input_sha256"][key]
        self.matrices["auradream"]["input_sha256"][key] = "f" * 64
        words = " ".join(LinkedPage(self.export()).words)
        self.assertEqual(2, words.count("The frozen plan cannot establish the current decision rule."))
        self.assertEqual(2, words.count("Inconclusive. The required comparisons"))

    def test_budget_changes_between_interruptions_prevent_layout_advice(self):
        pair = self.matrices["auradream"]["pairs"][-1]
        for field in ("baseline", "candidate_run"):
            pair[field]["history_inputs"]["budgets"]["looks"] = 39
        words = " ".join(LinkedPage(self.export()).words).casefold()
        self.assertIn("inconclusive", words)
        self.assertIn("the source, starting scene", words)

    def test_qualified_recovery_verdict_does_not_qualify_a_broken_fixture(self):
        pair = self.matrices["auradream"]["pairs"][-1]
        pair.update(comparable=False, outcome="inconclusive")
        pair["candidate_run"]["fixture_qualified"] = False
        words = " ".join(LinkedPage(self.export()).words)
        self.assertIn("Recovered Fixture unqualified", words)
        self.assertIn("interrupted comparison did not qualify", words)
        self.assertNotIn("Prefer Restore near", words)

    def test_winning_after_interruption_must_preserve_uninterrupted_recovery(self):
        # Opposite trade-offs in two apps should both be visible.
        self.matrices["decklab"] = matrix_for("decklab", {("reference", "coverage", "uninterrupted"): (True, False)})
        self.matrices["auradream"] = matrix_for("auradream", {
            ("reference", "coverage", "interrupted"): (True, False),
            ("reference", "coverage", "uninterrupted"): (False, True),
        })
        words = " ".join(LinkedPage(self.export()).words).casefold()
        self.assertEqual(2, words.count("there is a trade-off"))

    def test_tied_recoveries_favor_native_and_missed_recoveries_leave_the_choice_open(self):
        self.matrices["auradream"] = matrix_for("auradream", {("reference", "coverage", "interrupted"): (True, True)})
        self.matrices["decklab"] = matrix_for("decklab", {
            (profile, strategy, "interrupted"): (False, False) for profile, strategy in
            (("full", "coverage"), ("reference", "coverage"), ("reference", "top-to-bottom"))
        })
        words = " ".join(LinkedPage(self.export()).words)
        self.assertIn("Keep Native Restore placement.", words)
        self.assertIn("Neither layout produced a verified recovery after interruption.", words)

    def test_uninterrupted_searches_break_an_interrupted_tie_in_either_direction(self):
        from percept.recovery_report import _advice, _index

        examples = [
            ([(False, True), (True, True)], "Prefer Raised to preserve the additional uninterrupted recovery."),
            ([(True, False), (True, True)], "Keep Native. Interrupted outcomes match"),
            ([(False, True), (True, False)], "Placement depends on the uninterrupted search strategy"),
        ]
        for guardrails, expected in examples:
            with self.subTest(guardrails=guardrails):
                outcomes = {}
                for strategy, recovered in zip(("coverage", "top-to-bottom"), guardrails):
                    outcomes["reference", strategy, "interrupted"] = (True, True)
                    outcomes["reference", strategy, "uninterrupted"] = recovered
                _, indexed = _index("decklab", matrix_for("decklab", outcomes)["pairs"])
                self.assertIn(expected, _advice(indexed, [], "Native", "Raised"))

    def test_duplicate_evidence_cannot_stand_in_for_a_missing_condition(self):
        pairs = self.matrices["decklab"]["pairs"]
        pairs[-1] = deepcopy(pairs[-2])
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse((self.root / "brief" / "index.html").exists())
