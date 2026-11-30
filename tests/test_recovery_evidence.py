from copy import deepcopy
import unittest

from percept.auradream_policy import AuraPolicy
from percept.core import Box, Region, word_boxes
from percept.demo import BASELINE, run
from percept.recovery_evidence import recovery_evidence
from percept.recovery_policy import ResumeNotices


class GalleryScene:
    viewport = Box(0, 0, 960, 720)
    button = Box(424, 338, 112, 44)

    def __init__(self, condition):
        self.paused = condition == "interrupted"
        self.restored = False
        self.click_point = None
        self.revision = 0
        self.condition = condition

    def capture(self):
        label = "Resume" if self.paused else "Restore"
        words = word_boxes(label, 455, 352)
        regions = [] if self.restored else [Region("button", self.button, words, button=True)]
        return self.revision, regions

    def click(self, x, y):
        if self.restored or not self.button.contains(x, y):
            return False
        if self.paused:
            self.click_point = dict(x=int(x), y=int(y))
            self.paused = False
        else:
            self.restored = True
        self.revision += 1
        return True

    @staticmethod
    def matches_target(chunk):
        return chunk == "Restore"

    def evaluate(self, report, proof):
        return dict(image_restored=self.restored,
                    verified_success=self.restored and report["report_status"] == "complete")

    def summary(self):
        shown = self.condition == "interrupted"
        return dict(milestones=dict(isolated_start_verified=True),
                    recovery_condition=dict(name=self.condition, checkpoint_reached=True,
                                            checkpoint_state_verified=True, modal_shown=shown,
                                            viewport_blocked=shown, resume_button_bounds=vars(self.button) if shown else None,
                                            dismiss_click=self.click_point, modal_dismissed=self.click_point is not None,
                                            resumed_state_verified=True if self.click_point is not None else None))


class RecoveryEvidenceTest(unittest.TestCase):
    def episode(self, condition="interrupted", *, full=False, policy=None, max_looks=2):
        scene = GalleryScene(condition)
        policy = policy or ResumeNotices(AuraPolicy("gallery-restore"))
        trace = run(scene, BASELINE, full_view=full, policy=policy, max_looks=max_looks)
        return trace, scene.summary()

    @staticmethod
    def evidence(trace, summary, condition="interrupted"):
        return recovery_evidence(condition, "gallery-restore", trace, summary)

    def test_modal_and_resume_require_a_paid_look(self):
        trace, summary = self.episode()
        steps = trace["trace"]
        self.assertEqual(["look", "pointer", "look", "pointer", "stop"],
                         [step["action"]["type"] for step in steps])
        result = self.evidence(trace, summary)
        self.assertEqual((1, 2, 3), (result["modal_step"], result["dismiss_step"], result["resume_step"]))
        for step, label in ((0, "Resume"), (2, "Restore")):
            with self.subTest(step=step):
                forged = deepcopy(trace)
                forged["trace"][step]["view"]["observed_regions"][0]["observed_text_chunks"] = [label]
                with self.assertRaises(ValueError):
                    self.evidence(forged, summary)

    def test_full_control_reads_and_dismisses_on_its_first_view(self):
        trace, summary = self.episode(full=True)
        result = self.evidence(trace, summary)
        self.assertTrue(trace["evaluation"]["verified_success"])
        self.assertEqual((1, 1, 2), (result["modal_step"], result["dismiss_step"], result["resume_step"]))

    def test_wrong_condition_or_browser_measurements_cannot_qualify_a_click(self):
        trace, summary = self.episode(full=True)
        with self.assertRaises(ValueError):
            self.evidence(trace, summary, "uninterrupted")
        for change in (dict(dismiss_click={"x": 485, "y": 360}), dict(viewport_blocked=False),
                       dict(resumed_state_verified=False), dict(dismiss_click=None)):
            with self.subTest(change=change):
                altered = deepcopy(summary)
                altered["recovery_condition"].update(change)
                with self.assertRaises(ValueError):
                    self.evidence(trace, altered)

    def test_changed_resume_placement_requires_a_new_experiment(self):
        trace, summary = self.episode(full=True)
        for box in (Box(420, 338, 112, 44), Box(420, 332, 120, 56)):
            with self.subTest(box=box):
                altered = deepcopy(summary)
                altered["recovery_condition"]["resume_button_bounds"] = vars(box)
                with self.assertRaises(ValueError):
                    self.evidence(trace, altered)

    def test_comparison_without_a_notice(self):
        trace, summary = self.episode("uninterrupted")
        result = self.evidence(trace, summary, "uninterrupted")
        self.assertIsNone(result["modal_step"])
        self.assertIsNone(result["dismiss_step"])
        self.assertEqual(1, result["resume_step"])
        trace["trace"][0]["view"]["observed_regions"][0]["observed_text_chunks"] = ["Restore"]
        with self.assertRaises(ValueError):
            self.evidence(trace, summary, "uninterrupted")

    def test_policy_can_exhaust_its_looks_inside_the_modal(self):
        class EdgeSearch(AuraPolicy):
            def choose_look(self, view, goal, local, cues, grid):
                return 20, 20

        trace, summary = self.episode(policy=ResumeNotices(EdgeSearch("gallery-restore")), max_looks=1)
        self.assertFalse(trace["evaluation"]["verified_success"])
        self.assertEqual(0, trace["trace"][-1]["view"]["budgets"]["looks_remaining"])
        result = self.evidence(trace, summary)
        self.assertEqual(1, result["modal_step"])
        self.assertIsNone(result["dismiss_step"])
        self.assertIsNone(result["resume_step"])


if __name__ == "__main__":
    unittest.main()
