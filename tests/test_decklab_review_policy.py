import unittest

from percept.decklab_review_policy import run_review_policy
from percept.demo import Synthetic
from percept.replay import _valid_steps


class ScrollScene(Synthetic):
    def __init__(self):
        super().__init__("far")
        self.reached_next_screen = False

    def capture(self):
        region = (self._region("next", "Finished wells", 148, 304) if self.reached_next_screen
                  else self._region("start", "Well overview", 148, 304))
        return self.revision, (region,)

    def scroll(self, x, y, dx, dy):
        if self.reached_next_screen or dy <= 0:
            return False
        self.reached_next_screen = True
        self.revision += 1
        return True


class NoEffectScene(Synthetic):
    def click(self, x, y):
        return False


class ReviewPolicyTests(unittest.TestCase):
    def test_cues_link_to_projected_replay_and_constrained_looks(self):
        steps = [{"mode": "click", "label": "Apply"}, {"mode": "read", "label": "trial"},
                 {"mode": "click", "label": "Undo"}]
        for profile in ("reference", "narrow", "full"):
            with self.subTest(profile=profile):
                scene = Synthetic("far")
                result = run_review_policy(scene, steps, profile)
                self.assertTrue(result["policy"]["completed"])
                self.assertEqual(scene.history, ["apply", "undo"])
                self.assertTrue(_valid_steps(result["trace"]))
                trace = {row["view"]["view_id"]: row for row in result["trace"]}
                for event in result["policy"]["milestones"]:
                    row = trace[event["view_id"]]
                    region = next(r for r in row["view"]["observed_regions"] if r["ref"] == event["ref"])
                    self.assertIn(event["observed_text"], region["observed_text_chunks"])
                    if profile == "full":
                        self.assertEqual(event["look"], 0)
                    else:
                        self.assertGreater(event["look"], 0)

    def test_partial_button_label_does_not_authorize_click(self):
        scene = Synthetic("far")
        result = run_review_policy(scene, [{"mode": "click", "label": "App"}], "full", max_looks=2)
        self.assertEqual(scene.history, [])
        self.assertEqual(result["policy"]["stop_reason"], "look_budget")
        self.assertEqual(result["metrics"]["looks"], 2)
        self.assertEqual(result["policy"]["sightings"], [])

    def test_no_effect_preserves_sighting_without_progress(self):
        result = run_review_policy(NoEffectScene("far"), [{"mode": "click", "label": "Apply"}],
                                   "reference", max_looks=2)
        self.assertFalse(result["policy"]["completed"])
        self.assertEqual(result["policy"]["milestones"], [])
        self.assertEqual(result["policy"]["sightings"][0]["observed_text"], "Apply")
        clicks = [row for row in result["trace"] if row["action"]["type"] == "pointer"]
        self.assertTrue(clicks)
        self.assertTrue(all(row["receipt"]["status"] == "no_effect" for row in clicks))

    def test_text_appearing_after_scroll_requires_another_look(self):
        result = run_review_policy(ScrollScene(), [{"mode": "read", "label": "Finished wells"}], "reference")
        self.assertTrue(result["policy"]["completed"])
        self.assertEqual(result["metrics"]["scrolls_applied"], 1)
        scroll = next(i for i, row in enumerate(result["trace"]) if row["action"]["type"] == "scroll")
        self.assertEqual(result["trace"][scroll + 1]["action"]["type"], "look")
        paid_before_scroll = sum(row["action"]["type"] == "look" for row in result["trace"][:scroll])
        self.assertGreater(result["policy"]["milestones"][0]["look"], paid_before_scroll)


if __name__ == "__main__":
    unittest.main()
