import unittest
from dataclasses import asdict

from percept.core import Episode
from percept.demo import BASELINE, Synthetic, load_persona
from percept.search_benchmark import (CONDITIONS, CONTROL, RecoverySearch, clicked, evaluate, parse_task,
                                      through_apply)


class SearchBenchmarkTest(unittest.TestCase):
    def test_alternate_fixation_changes_first_view_without_free_text(self):
        adapter, persona = Synthetic("near"), load_persona(BASELINE)
        ep = Episode(adapter, persona, initial_fixation=(150, 310))
        self.assertEqual(ep.view["fixation_css_px"], {"x":150, "y":310})
        self.assertEqual(ep.looks_left, persona["run_budget"]["max_looks"])
        self.assertTrue(ep.view["observed_regions"])
        self.assertTrue(all(r["observed_text_chunks"] is None for r in ep.view["observed_regions"]))
        for point in ((-1, 0), (400, 640), (float("nan"), 2), (4,), (True, 2)):
            with self.subTest(point=point), self.assertRaises(ValueError):
                Episode(adapter, persona, initial_fixation=point)

    def test_each_perturbation_changes_one_setting(self):
        baseline = asdict(CONTROL)
        for name, condition in CONDITIONS.items():
            differences = [k for k,v in asdict(condition).items() if v != baseline[k]]
            self.assertEqual(len(differences), 0 if name == "baseline" else 1)
        self.assertEqual(parse_task(CONTROL.prompt), parse_task(CONDITIONS["alternate-wording"].prompt))
        with self.assertRaises(ValueError):
            RecoverySearch("Resume only.", "coverage")

    def test_unproductive_cue_prompts_another_course(self):
        policy = RecoverySearch(CONTROL.prompt, "cue-following")
        ep = Episode(Synthetic("near"), load_persona(BASELINE))
        first = policy.next(ep.view)
        self.assertEqual(policy.decision, "follow visible control cue")
        receipt = ep.apply(first)
        policy.accept(first, receipt)
        # If following the cue reveals a distractor, another cue in that spot must
        # not keep drawing the search back. Only the projected label is changed.
        for region in ep.view["observed_regions"]:
            if region["observed_text_chunks"] == ["Apply"]:
                region["observed_text_chunks"] = ["Details"]
        second = policy.next(ep.view)
        self.assertEqual(second["type"], "look")
        self.assertEqual(policy.decision, "sweep after unproductive cue")
        self.assertNotEqual(first["point_css_px"], second["point_css_px"])

    def test_step_marks_the_actual_clicked_control_and_matches_pre_apply(self):
        ep = Episode(Synthetic("near"), load_persona(BASELINE), full_view=True)
        policy = RecoverySearch(CONTROL.prompt, "coverage")
        view = ep.view
        action = policy.next(view)
        step = dict(view=view, action=action, receipt=ep.apply(action))
        self.assertTrue(clicked(step, "Apply"))
        self.assertFalse(clicked(step, "Details"))
        self.assertEqual(through_apply([step, {"unrelated":"after Apply"}]), [step])

    def test_evaluator_requires_ordered_browser_transitions_and_restored_state(self):
        restored = dict(events=["interrupt", "resume", "apply", "undo"], status="Original",
                        apply_visible=True, undo_visible=False, dialog_open=False)
        self.assertTrue(evaluate(restored)["restored"])
        for change in (dict(events=[]), dict(events=["undo", "apply"]), dict(dialog_open=True),
                       dict(undo_visible=True), dict(status="Preview")):
            with self.subTest(change=change):
                self.assertFalse(evaluate({**restored, **change})["restored"])


if __name__ == "__main__":
    unittest.main()
