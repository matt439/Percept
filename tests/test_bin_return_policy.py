import unittest

from percept.bin_return_policy import BinReturnPolicy, close_from_glyph
from percept.core import Box, Region, word_boxes
from percept.demo import BASELINE, run


class ReturningBin:
    viewport = Box(0, 0, 960, 720)

    def __init__(self, return_to_top):
        self.return_to_top = return_to_top
        self.revision = 0
        self.phase = "inspect"
        self.scrolled = False
        self.clicks = []

    def capture(self):
        label, bounds = {
            "inspect": ("Harbour", Box(382, 288, 180, 144)),
            "details": ("✕", Box(812, 60, 28, 28)),
            "return": ("Lighthouse" if self.scrolled else "Harbour Lights", Box(382, 288, 180, 144)),
            "restore": ("↶ Restore", Box(792, 622, 92, 44)),
            "done": ("Restored", Box(420, 320, 120, 44)),
        }[self.phase]
        # Task words on unrelated text cannot identify a clickable thumbnail.
        distractor = Region("note", Box(350, 450, 160, 40), word_boxes("Lighthouse", 360, 458, 16))
        card = Region("action", bounds, word_boxes(label, bounds.x+8, bounds.y+8, 16), button=True)
        return self.revision, (distractor, card)

    def click(self, x, y):
        _, regions = self.capture()
        if not regions[1].box.contains(x, y):
            return False
        self.clicks.append(self.phase)
        if self.phase == "return" and not self.scrolled:
            raise AssertionError("A near-neighbour was clicked")
        phases = ("inspect", "details", "return", "restore", "done")
        self.phase = phases[phases.index(self.phase) + 1]
        if self.phase == "return":
            self.scrolled = not self.return_to_top
        self.revision += 1
        return True

    def scroll(self, x, y, dx, dy):
        if self.phase != "return" or self.scrolled or not self.capture()[1][1].box.contains(x, y) or dy <= 0:
            return False
        self.scrolled = True
        self.revision += 1
        return True

    def matches_target(self, chunk):
        return False

    def evaluate(self, report, proof):
        return {"verified_success": self.clicks == ["inspect", "details", "return", "restore"]
                and report["report_status"] == "complete"}


class BinReturnPolicyTests(unittest.TestCase):
    def test_viewport_sweep_restarts_the_gallery_and_uses_the_close_column(self):
        # The source gallery, budgets, outputs and control associations stay
        # matched. These are the two search decisions that differ.
        view = dict(view_id="view-00000000", viewport_css_px={"width": 960, "height": 720},
                    budgets={"actions_remaining": 20, "looks_remaining": 12},
                    observed_regions=[], peripheral_cues=[])
        glyph = {"x": 930, "y": 30}
        first = {"x": 515, "y": 258}
        applied = {"status": "applied"}
        cases = [("viewport-sweep", {"x": 480, "y": 360}, glyph["x"]),
                 ("coverage", first, 816)]
        for strategy, resume, column in cases:
            with self.subTest(strategy=strategy):
                policy = BinReturnPolicy(strategy)
                for point in (first, glyph):
                    policy.accept({"type": "pointer", "point_css_px": point}, applied)
                self.assertEqual(policy.next(view)["point_css_px"], resume)
                policy.accept({"type": "pointer", "point_css_px": first}, applied)
                self.assertEqual(policy.next(view)["point_css_px"]["x"], column)

    def test_detached_close_line_box_needs_a_unique_overlapping_button(self):
        glyph = dict(perceived_affordance="text_block", observed_text_chunks=["✕"], pointer_permission="none",
                     bounds_css_px=dict(x=920, y=16, width=20, height=32))
        button = dict(perceived_affordance="button_like", observed_text_chunks=None, pointer_permission="click_and_hover",
                      bounds_css_px=dict(x=916, y=16, width=28, height=28))
        view = {"observed_regions": [glyph, button]}
        self.assertIs(close_from_glyph(view), button)
        view["observed_regions"].append(dict(button))
        self.assertIsNone(close_from_glyph(view))
        view["observed_regions"] = [glyph, dict(button, observed_text_chunks=["Delete"])]
        self.assertIsNone(close_from_glyph(view))

    def test_close_and_scroll_require_fresh_reading_of_next_image(self):
        for top in (False, True):
            with self.subTest(top=top):
                result = run(ReturningBin(top), BASELINE, policy=BinReturnPolicy())
                self.assertTrue(result["evaluation"]["verified_success"])
                trace = result["trace"]
                if top:
                    self.assertEqual(result["metrics"]["scrolls_applied"], 1)
                clicks = [i for i, step in enumerate(trace) if step["action"]["type"] == "pointer"]
                for index, label in zip(clicks, ("Harbour", "✕", "Lighthouse", "↶ Restore")):
                    step = trace[index]
                    ref = step["action"]["perceived_ref"]
                    region = next(r for r in step["view"]["observed_regions"] if r["ref"] == ref)
                    self.assertIn(label, region["observed_text_chunks"])
                after_close = trace[clicks[1]+1]
                self.assertFalse(any(r["observed_text_chunks"] for r in after_close["view"]["observed_regions"]))
                self.assertTrue(any(step["action"]["type"] == "look" for step in trace[clicks[1]+1:clicks[2]]))

    def test_rejected_input_cannot_advance_the_task(self):
        policy = BinReturnPolicy()
        for status in ("stale", "no_effect", "rejected"):
            policy.accept({"type": "pointer"}, {"status": status})
        self.assertEqual(policy.stage, 0)
