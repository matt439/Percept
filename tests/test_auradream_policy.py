from copy import deepcopy
import unittest

from percept.auradream_policy import AuraBrowser, AuraPolicy, GalleryThumbnailSweep
from percept.auradream_tasks import gallery_evidence, setup_evidence
from percept.demo import BASELINE, run
from percept.recovery_policy import ResumeNotices


def scene(label, *, target):
    button = dict(x=250, y=218, width=120, height=42)
    word = dict(x=280, y=232, width=56, height=16)
    return dict(width=640, height=480, controls=[dict(bounds=button, disabled=False)],
                text=[dict(source_node="text", font_css_px=16,
                           words=[dict(text=label, source_index=0, box=word)])],
                target_sources=["text"] if target else [])


class Browser:
    """Coordinate-based input and a separate state verdict for a reversible test scene."""

    def __init__(self, task):
        self.task = task
        self.clicks = []
        self.witnesses = {}

    def __call__(self, operation, **data):
        setup = self.task == "setup-recovery"
        if operation == "capture":
            return scene("Restore", target=not setup)
        if operation == "click":
            self.clicks.append(data)
            key = ("setup_loaded", "composer_restored")[len(self.clicks)-1] if setup else "image_restored"
            self.witnesses[key] = dict(pointer_index=len(self.clicks), **data)
            next_label = "Undo" if setup and len(self.clicks) == 1 else "Done"
            return dict(accepted=True, changed=True, scene=scene(next_label, target=next_label == "Undo"))
        if operation == "evaluate":
            states = (dict(setup_loaded=len(self.clicks) >= 1, composer_restored=len(self.clicks) == 2,
                           queue_untouched=True) if setup else dict(image_restored=len(self.clicks) == 1))
            return dict(**states, verified_success=all(states.values()) and data["claimed_complete"])
        raise AssertionError(operation)

    def episode(self, *, full=False, max_looks=None):
        return run(AuraBrowser(self.task, self), BASELINE, full_view=full,
                   policy=AuraPolicy(self.task), max_looks=max_looks)

    def summary(self):
        return dict(input_witnesses=self.witnesses, milestones=dict(isolated_start_verified=True))


class AuraDreamPolicyTest(unittest.TestCase):
    def test_only_the_positive_control_prescribes_the_known_restore_location(self):
        view = {"viewport_css_px": {"width": 960, "height": 720}, "observed_regions": []}
        start = [(480, 360)]
        find = lambda policy, goal: policy.choose_look(view, goal, start, [], [])
        coverage = AuraPolicy("gallery-selection")
        sweep = GalleryThumbnailSweep("gallery-selection")
        guided = GalleryThumbnailSweep("gallery-selection", guided_restore=True)
        self.assertEqual(find(coverage, "Restore"), start[0])
        self.assertEqual(find(sweep, "Restore"), start[0])
        self.assertEqual(find(guided, "Lighthouse"), find(sweep, "Lighthouse"))
        self.assertEqual(find(guided, "Restore"), (.85 * 960, .89 * 720))

    def test_resuming_a_gallery_search_requires_a_new_look_and_its_own_restore_click(self):
        class InterruptedBrowser(Browser):
            resumed = False

            def __call__(self, operation, **data):
                if not self.resumed:
                    if operation == "capture":
                        return scene("Resume", target=False)
                    if operation == "click":
                        self.resumed = True
                        return dict(accepted=True, changed=True, scene=scene("Restore", target=True))
                reply = super().__call__(operation, **data)
                if operation == "click":
                    self.witnesses["image_restored"]["pointer_index"] += 1
                return reply

        browser = InterruptedBrowser("gallery-restore")
        result = run(AuraBrowser(browser.task, browser), BASELINE,
                     policy=ResumeNotices(AuraPolicy(browser.task)), max_looks=2)
        evidence = gallery_evidence(result, result["evaluation"], browser.summary())
        self.assertTrue(result["evaluation"]["verified_success"])
        self.assertEqual(["look", "pointer", "look", "pointer", "stop"],
                         [step["action"]["type"] for step in result["trace"]])
        self.assertEqual(2, evidence["first_read_looks"])
        self.assertEqual([4], evidence["milestones"][1]["steps"])

    def test_restore_has_a_paid_observation_and_state_witness(self):
        browser = Browser("gallery-restore")
        episode = browser.episode(max_looks=1)
        self.assertEqual(1, episode["trace"][0]["view"]["budgets"]["looks_remaining"])
        self.assertTrue(episode["evaluation"]["verified_success"])
        evidence = gallery_evidence(episode, episode["evaluation"], browser.summary())
        self.assertEqual(1, evidence["first_read_looks"])
        self.assertEqual([2], evidence["milestones"][1]["steps"])
        summary = deepcopy(browser.summary())
        summary["input_witnesses"]["image_restored"]["x"] += 2
        with self.assertRaises(ValueError):
            gallery_evidence(episode, episode["evaluation"], summary)

    def test_loading_a_setup_does_not_grant_an_unpaid_undo_read(self):
        browser = Browser("setup-recovery")
        episode = browser.episode(max_looks=1)
        self.assertFalse(episode["evaluation"]["verified_success"])
        evidence = setup_evidence(episode, episode["evaluation"], browser.summary())
        self.assertIsNone(evidence["first_read_step"])
        self.assertTrue(evidence["milestones"][0]["verified"])
        self.assertFalse(evidence["milestones"][2]["verified"])
        browser = Browser("setup-recovery")
        episode = browser.episode(full=True)
        evidence = setup_evidence(episode, episode["evaluation"], browser.summary())
        self.assertEqual(0, evidence["first_read_looks"])
        self.assertEqual([[1], [2], [2]], [m["steps"] for m in evidence["milestones"][:3]])

    def test_duplicate_displayed_word_is_not_a_target_read(self):
        adapter = AuraBrowser("gallery-restore", lambda *args: scene("Restore", target=False))
        self.assertFalse(adapter.matches_target("Restore"))
        self.assertIsNone(adapter.observe_target_reading("view-12345678", "ref-12345678",
                                                         [(0, "text", 0, "Restore")]))

    def test_refuse_invalid_budget_override(self):
        for bad in (0, 41, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Browser("gallery-restore").episode(max_looks=bad)
