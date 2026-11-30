import unittest

from percept.browser_policy import CommanderPolicy, DraftPolicy
from percept.core import Episode
from percept.demo import BASELINE, Synthetic, load_persona
from percept.heldback_policy import CASES, PROMPTS, SEARCHES, condition, make_policy, run_case
from percept.search_benchmark import CONTROL, RecoverySearch


class HeldBackPolicyTest(unittest.TestCase):
    def test_only_requested_input_changes_and_both_wordings_select_same_stages(self):
        for task in PROMPTS:
            original, center = condition(task, "baseline")
            for case in CASES:
                prompt, fixation = condition(task, case)
                self.assertEqual(prompt != original, case == "paraphrase")
                self.assertEqual(fixation != center, case == "fixation")
                for strategy in SEARCHES:
                    policy = make_policy(prompt, strategy)
                    self.assertEqual(policy.stages, make_policy(original, strategy).stages)
                    self.assertEqual(type(policy), CommanderPolicy if task == "commander-entry" else DraftPolicy)
                    self.assertEqual(policy.scan_strategy, strategy)
            with self.assertRaises(ValueError):
                make_policy(original.replace("undo", "save").replace("Undo", "Save"), "coverage")
            with self.assertRaises(ValueError):
                make_policy(original, "unknown")

    def test_transferred_cue_and_sweep_choose_benchmark_points_from_the_same_view(self):
        view = Episode(Synthetic("near"), load_persona(BASELINE)).view
        local = [tuple(view["fixation_css_px"].values())]
        benchmark = RecoverySearch(CONTROL.prompt, "cue-following")
        for task in PROMPTS:
            policy = make_policy(condition(task, "baseline")[0], "cue-following")
            benchmark.begin_stage("pointer")
            for reason in ("follow visible control cue", "sweep after unproductive cue"):
                points = []
                for search in (benchmark, policy):
                    point = search.choose_look(view, search.stages[0], local, [], [])
                    self.assertIsNotNone(point)
                    self.assertEqual(search.decision, reason)
                    search.visited.add(point)
                    points.append(point)
                self.assertEqual(*points)
            policy.begin_stage("pointer")
            policy.choose_look(view, policy.stages[0], local, [], [])
            self.assertEqual(policy.decision, "follow visible control cue")

    def test_evidence_records_only_admitted_looks_and_policy_stops_on_a_miss(self):
        result = run_case(Synthetic("near"), "commander-entry", "fixation", "cue-following")
        data = result["search"]
        trace = result["trace"]
        self.assertEqual(data["initial_fixation"], {"x": 18, "y": 40})
        self.assertEqual(data["prompt"], condition("commander-entry", "fixation")[0])
        self.assertTrue(all(r["observed_text_chunks"] is None for r in trace[0]["view"]["observed_regions"]))
        self.assertEqual([row["step"] for row in data["decisions"]],
                         [i for i, s in enumerate(trace, 1)
                          if s["action"]["type"] == "look" and s["receipt"]["status"] == "applied"])
        self.assertIn("sweep after unproductive cue", {row["reason"] for row in data["decisions"]})
        self.assertEqual(trace[-1]["action"]["report_status"], "confused")
        self.assertFalse(result["evaluation"]["verified_success"])
        self.assertTrue(all("search" not in step["view"] for step in trace))

    def test_top_to_bottom_app_strategy_changes_search_at_the_placement_in_question(self):
        view = Episode(Synthetic("near"), load_persona(BASELINE)).view
        local = [tuple(view["fixation_css_px"].values())]
        for task, target in (("commander-entry", "Build from my cards"), ("marwyn", "Undo")):
            policy = make_policy(condition(task, "baseline")[0], "top-to-bottom")
            policy.choose_look(view, "read", local, [], [])
            self.assertEqual(policy.decision, "outward coverage")
            point = policy.choose_look(view, target, local, [], [])
            self.assertEqual(point, (400 * .125, 640 * .06))
            self.assertEqual(policy.decision, "top-to-bottom sweep")
