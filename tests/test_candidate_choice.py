from copy import deepcopy
from dataclasses import replace
import unittest

from percept.candidate_choice import decide
from percept.suite_adapters import ApplicationAdapter
from percept.suite_types import ChoiceTask, DesignChoice, Scenario, TaskDefinition


PATHS = ("default/full/coverage", "default/reference/coverage")
DESIGNS = {"inline": "Beside the tally", "margin": "In the margin", "large": "Larger beside the tally"}
OUTCOMES = {"reset": "Cleared the checklist", "edit": "Unticked just the named item"}


def application():
    scenarios = {}
    tasks = []
    for name, outcome in OUTCOMES.items():
        task = TaskDefinition(
            id=name, title=name, question="Which layout?", priority="Preserve completion",
            start="Two ticks", goal=outcome, layouts=DESIGNS, baseline="inline",
            strategies=("coverage",), actions=("look", "pointer", "stop"), target_label="Read the control",
            start_scope="main", fixture_checks={}, completion_checks=("persisted",), evidence=lambda *_: {},
            renderings=("default",), profiles=("full", "reference"),
        )
        alternatives = []
        for layout in ("margin", "large"):
            key = f"{name}-{layout}"
            scenarios[key] = Scenario(key, key, task, layout)
            alternatives.append(key)
        tasks.append(ChoiceTask(name, tuple(alternatives), PATHS, outcome))
    adapter = ApplicationAdapter(
        id="checklist", title="Practice checklist", pin="a" * 40, evidence_dir="qualification",
        scenarios=scenarios, primary=tuple(scenarios), fixture_files=(), policy_files=(), evaluator_files=(),
    )
    return adapter, DesignChoice("Choose a checklist design", tuple(tasks), ("reset",))


def measured_sources():
    """Each alternative has its own replay, with independently repeated inline baselines."""
    sources = []
    for layout in ("margin", "large"):
        episodes = []
        for name, outcome in OUTCOMES.items():
            for condition in PATHS:
                profile = condition.split("/")[1]
                ordinal = len(episodes) // 2 + 1
                for side, design in (("baseline", "inline"), ("candidate", layout)):
                    # All full policies pass. Under reference, larger text gains a reset
                    # and loses the selective edit that the two original-size designs support.
                    passed = profile == "full" or ((design == "large") == (name == "reset"))
                    read = 1 if passed else None
                    episodes.append(dict(
                        scenario=f"{name}-{layout}", task=name, task_title=name, layout=design,
                        layout_label=DESIGNS[design], target_label="Read the control", ordinal=ordinal,
                        side=side, rendering="default", profile=profile, scan_strategy="coverage",
                        fixture_qualified=True, policy_valid=True, comparable=True, verified_success=passed,
                        history_inputs={"application_source": "course-tree", "toolchain": {"browser": "1"},
                                        "budgets": {"run": {"max_looks": 40}}}, start_sha256=f"{name}-{profile}",
                        original_box=[10, 20, 80, 28], displacement_css_px=[0, -20] if design == "margin" else [0, 0],
                        evaluation_sha256=str(passed), first_read_step=read, first_read_looks=0 if passed else None,
                        steps=["read" if passed else "look", "click" if passed else "look", "stop"],
                        milestones=[dict(label="Read the control", verified=passed, steps=[1] if passed else []),
                                    dict(label=outcome, verified=passed, steps=[2] if passed else [])],
                    ))
        snapshot = dict(application="checklist", application_revision="a" * 40, episodes=episodes, max_looks=None,
                        input_sha256={"implementation": "b" * 64}, qualified_suite=True, unchanged_inputs=True)
        sources.append((snapshot, f"{layout}/index.html"))
    return sources


def batch(sources, field, value):
    """Make one suite covering both alternatives for the selected profile or task."""
    snapshot = deepcopy(sources[0][0])
    rows = []
    for source, _ in sources:
        for row in source["episodes"]:
            if row[field] == value:
                rows.append(dict(deepcopy(row), ordinal=len(rows) // 2 + 1))
    snapshot["episodes"] = rows
    return snapshot, f"{value}/index.html"


class CandidateChoiceTests(unittest.TestCase):
    def setUp(self):
        self.adapter, self.choice = application()
        self.sources = measured_sources()

    def test_required_neighbour_changes_decision_from_same_replays(self):
        reset = decide(self.adapter, self.choice, self.sources)
        self.assertEqual(("recommend", ["large"]), (reset["status"], reset["selected"]))
        both = decide(self.adapter, replace(self.choice, required_tasks=("reset", "edit")), self.sources)
        self.assertEqual(("unmet", []), (both["status"], both["selected"]))
        self.assertEqual({
            "inline": ["reset/default/reference/coverage"],
            "margin": ["reset/default/reference/coverage"],
            "large": ["edit/default/reference/coverage"],
        }, both["missed"])
        row = next(row for row in both["conditions"] if row["condition"] == "edit/default/reference/coverage")
        failed = row["layouts"]["large"]
        self.assertFalse(failed["met"])
        self.assertIn("large/index.html#pair-4-candidate-3", [c["href"] for c in failed["citations"]])
        full_only = replace(self.choice, tasks=tuple(replace(t, conditions=(PATHS[0],)) for t in self.choice.tasks))
        tied = decide(self.adapter, full_only, self.sources)
        self.assertEqual("tie", tied["status"])
        self.assertCountEqual(DESIGNS, tied["selected"])

    def test_source_and_declaration_order_preserve_citations(self):
        required = replace(self.choice, required_tasks=("reset", "edit"))
        forward = decide(self.adapter, required, self.sources)
        reversed_tasks = tuple(replace(t, scenarios=t.scenarios[::-1], conditions=t.conditions[::-1])
                               for t in required.tasks[::-1])
        reordered = replace(required, tasks=reversed_tasks, required_tasks=required.required_tasks[::-1])
        self.assertEqual(forward, decide(self.adapter, reordered, self.sources[::-1]))

    def test_missing_neighbour_evidence_limits_only_decisions_that_require_it(self):
        del self.sources[0][0]["episodes"][-2:]
        reset = decide(self.adapter, self.choice, self.sources)
        self.assertEqual(["large"], reset["selected"])
        missing = next(row for row in reset["conditions"] if row["condition"] == "edit/default/reference/coverage")
        self.assertTrue(missing["issues"])
        both = decide(self.adapter, replace(self.choice, required_tasks=("reset", "edit")), self.sources)
        self.assertEqual(("inconclusive", []), (both["status"], both["selected"]))

    def test_same_verdict_cannot_substitute_for_compatible_measurements(self):
        for change in ("inputs", "start", "budget", "missing_pair", "unqualified_pair"):
            with self.subTest(change=change):
                sources = deepcopy(self.sources)
                snapshot = sources[1][0]
                # Pair 2 is the alternative compared against inline for the reference reset.
                native, candidate = snapshot["episodes"][2:4]
                if change == "inputs":
                    snapshot["input_sha256"]["implementation"] = "c" * 64
                elif change == "start":
                    native["start_sha256"] = candidate["start_sha256"] = "other-seeded-state"
                elif change == "budget":
                    for row in (native, candidate):
                        row["history_inputs"]["budgets"]["run"]["max_looks"] = 5
                elif change == "missing_pair":
                    del snapshot["episodes"][2:4]
                else:
                    native["comparable"] = candidate["comparable"] = candidate["fixture_qualified"] = False
                result = decide(self.adapter, self.choice, sources)
                self.assertEqual(("inconclusive", []), (result["status"], result["selected"]))

    def test_profile_defaults_and_explicit_suite_look_limits(self):
        full = batch(self.sources, "profile", "full")
        reference = batch(self.sources, "profile", "reference")
        for row in full[0]["episodes"]:
            row["history_inputs"]["budgets"]["run"]["max_looks"] = 20
        defaults = decide(self.adapter, self.choice, [full, reference])
        self.assertEqual(("recommend", ["large"]), (defaults["status"], defaults["selected"]))
        for row in defaults["conditions"]:
            self.assertFalse(row["issues"])
            self.assertCountEqual(DESIGNS, row["layouts"])

        reference[0]["max_looks"] = 8
        for row in reference[0]["episodes"]:
            row["history_inputs"]["budgets"]["run"]["max_looks"] = 8
        mixed = decide(self.adapter, self.choice, [full, reference])
        self.assertEqual(("inconclusive", []), (mixed["status"], mixed["selected"]))
        self.assertTrue(mixed["issues"])

    def test_incompatible_neighbour_is_excluded_from_reset_evidence(self):
        reset = batch(self.sources, "task", "reset")
        for change in ("revision", "toolchain", "max_looks"):
            with self.subTest(change=change):
                edit = batch(self.sources, "task", "edit")
                snapshot = edit[0]
                if change == "revision":
                    snapshot["application_revision"] = "d" * 40
                elif change == "max_looks":
                    snapshot["max_looks"] = 8
                for row in snapshot["episodes"]:
                    inputs = row["history_inputs"]
                    if change == "revision":
                        inputs.update(application_revision=snapshot["application_revision"], application_source="new-tree")
                    elif change == "toolchain":
                        inputs["toolchain"]["browser"] = "2"
                    else:
                        inputs["budgets"]["run"]["max_looks"] = snapshot["max_looks"]
                sources = [reset, edit]
                decision = decide(self.adapter, self.choice, sources)
                self.assertEqual(("recommend", ["large"]), (decision["status"], decision["selected"]))
                self.assertFalse(decision["issues"])
                for row in decision["conditions"]:
                    if row["task"] == "reset":
                        self.assertFalse(row["issues"])
                        self.assertCountEqual(DESIGNS, row["layouts"])
                    else:
                        self.assertTrue(row["issues"])
                        self.assertEqual({}, row["layouts"])
                        self.assertTrue(row["pair_links"])
                both = decide(self.adapter, replace(self.choice, required_tasks=("reset", "edit")), sources)
                self.assertEqual(("inconclusive", []), (both["status"], both["selected"]))

    def test_required_outcome_needs_independent_completion_and_a_cited_step(self):
        for no_witness in ("evaluation", "outcome_step"):
            with self.subTest(no_witness=no_witness):
                sources = deepcopy(self.sources)
                candidate = sources[1][0]["episodes"][3]
                if no_witness == "evaluation":
                    candidate["verified_success"] = False
                else:
                    candidate["milestones"][-1]["steps"] = []
                decision = decide(self.adapter, self.choice, sources)
                self.assertEqual(("unmet", []), (decision["status"], decision["selected"]))
