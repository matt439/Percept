from copy import deepcopy
from types import SimpleNamespace
import unittest

from percept.route_choice import _condition, _decision, _recommend


def episode(layout, recovered, step):
    routes = {"native": dict(first_read_step=step, first_read_looks=0 if step else None,
                             activation_step=step if recovered and layout == "native" else None)}
    if layout != "native":
        routes["secondary"] = dict(routes["native"], activation_step=step if recovered else None)
    return dict(layout=layout, fixture_qualified=True, policy_valid=True, verified_success=recovered, treatment_reached=True,
                first_read_step=step, first_read_looks=0 if step else None, milestones=[], routes=routes,
                budgets=dict(looks_remaining=40), history_inputs=dict(application_source="app-tree", toolchain={"browser": "version"},
                rendering=dict(viewport=dict(width=960, height=720))))


def pair(control=None):
    baseline = episode("native", True, 1)
    layout = "native" if control == "unchanged" else "dual-restore"
    candidate = episode(layout, True, 1)
    if control == "broken":
        candidate["fixture_qualified"] = False
        candidate["routes"] = deepcopy(baseline["routes"])
    scenario = "two-entries" if not control else f"two-entries-{control}"
    return dict(task="gallery-routes", scenario=scenario, candidate=layout,
                profile="full", rendering="default", scan_strategy="coverage", control=control,
                control_expectation_met=True if control else None, baseline=baseline, candidate_run=candidate,
                comparable=control != "broken", observed_look_delta=None if control == "broken" else 0)


class RouteChoiceTests(unittest.TestCase):
    def setUp(self):
        task = SimpleNamespace(id="gallery-routes", baseline="native", question="Where should Restore appear?",
                               layouts={"native": "Native", "dual-restore": "Both"},
                               profiles=("full", "reference"), renderings=("default",), strategies=("coverage",))
        self.scenario = SimpleNamespace(id="two-entries", task=task, candidate="dual-restore",
                                        route_priority="recovery-then-looks", control_for=None)
        catalog = {self.scenario.id: self.scenario}
        for name in ("two-entries-broken", "two-entries-unchanged"):
            catalog[name] = SimpleNamespace(id=name, control_for=self.scenario.id)
        self.adapter = SimpleNamespace(id="example", title="Custom application", scenarios=catalog)
        self.matrix = dict(application_revision="rev", input_sha256={"worker": "hash"}, toolchain={"node": "version"},
                           max_looks=None, pairs=[pair(), dict(pair(), profile="reference"), pair("unchanged"), pair("broken")])

    def result(self, matrices=None):
        sources = []
        for index, matrix in enumerate(matrices or [self.matrix]):
            episodes = [dict(ordinal=n, side=side, steps=["one", "two"]) for n, p in enumerate(matrix["pairs"], 1)
                        if not p["control"] for side in ("baseline", "candidate")]
            sources.append((matrix, {"episodes": episodes}, f"source-{index + 1}/index.html"))
        return _decision(self.adapter, self.scenario, sources)["renderings"][0]

    def test_tied_recoveries_and_simultaneous_readings_keep_separate_citations(self):
        decision = self.result()
        self.assertEqual("tie", decision["status"])
        routes = decision["required"][0]["candidate"]["routes"]
        self.assertEqual(routes["native"]["first_read"], routes["secondary"]["first_read"])
        self.assertIsNone(routes["native"]["activation"])
        self.assertEqual("source-1/index.html#pair-2-candidate-1", routes["secondary"]["activation"]["href"])

    def test_matched_cost_only_breaks_ties_when_declared(self):
        path = self.result()["required"][0]
        path["first_read_difference"] = -3
        self.assertEqual("add", _recommend([path], [], True)[0])
        self.assertEqual("tie", _recommend([path], [], False)[0])
        path["outcome"] = "loss"
        path["candidate"]["recovered"] = False
        self.assertEqual("keep", _recommend([path], [], True)[0])

    def test_policy_pass_even_when_the_omitted_route_invalidates_the_fixture(self):
        self.matrix["pairs"][-1]["candidate_run"]["verified_success"] = False
        self.assertEqual("inconclusive", self.result()["status"])
        self.matrix["pairs"].pop()
        self.assertIn("broken", str(self.result()["issues"]))

    def test_missing_or_changed_measurements_limit_advice(self):
        split = deepcopy(self.matrix)
        split["pairs"] = [split["pairs"].pop(1)]
        self.matrix["pairs"].pop(1)
        self.assertEqual("inconclusive", self.result()["status"])
        self.assertEqual("tie", self.result([self.matrix, split])["status"])
        split["toolchain"]["node"] = "another version"
        self.assertEqual("inconclusive", self.result([self.matrix, split])["status"])

    def test_witnessed_restoration_survives_an_incomplete_policy_report(self):
        self.matrix["pairs"][1]["candidate_run"]["verified_success"] = False
        result = self.result()
        trial = result["required"][0]["candidate"]
        self.assertTrue(trial["recovered"])
        self.assertFalse(trial["policy_passed"])
        self.assertEqual("tie", result["status"])

    def test_actual_budgets_and_viewport_drift(self):
        for p in self.matrix["pairs"]:
            for side in ("baseline", "candidate_run"):
                p[side]["budgets"]["looks_remaining"] = 5
        row = self.result()["required"][0]
        self.assertEqual(5, row["candidate"]["max_looks"])
        self.matrix["pairs"][1]["candidate_run"]["history_inputs"]["rendering"]["viewport"]["width"] = 800
        self.assertEqual("inconclusive", self.result()["status"])

    def test_unreached_opportunity_and_missing_read_cost(self):
        p = self.matrix["pairs"][1]
        p["candidate_run"] = dict(episode("dual-restore", False, None), treatment_reached=False)
        p["observed_look_delta"] = None
        result = self.result()
        self.assertEqual("prerequisite", result["status"])
        self.assertIsNone(result["required"][0]["first_read_difference"])
        p["comparable"] = False
        self.assertEqual("inconclusive", self.result()["status"])

    def test_unavailable_route_citation_rejected(self):
        p = pair()
        p["candidate_run"]["routes"]["native"]["first_read_step"] = 3
        with self.assertRaisesRegex(ValueError, "unavailable projected step"):
            _condition(p, 1, "index.html", {"baseline": 2, "candidate": 2})
