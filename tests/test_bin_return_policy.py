import unittest

from percept.bin_return_policy import BinReturnPolicy, close_from_glyph, identified_thumbnail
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
    def _inspected_wheel(self, strategy="identified-thumbnail-wheel"):
        image = dict(ref="harbour", perceived_affordance="button_like", pointer_permission="click_and_hover",
                     geometry_quality="rounded", observed_text_chunks=["Harbour"], reading_availability="readable_now",
                     bounds_css_px=dict(x=400, y=210, width=200, height=120))
        view = dict(view_id="initial", observed_regions=[image], peripheral_cues=[], geometry_grid_css_px=4,
                    fixation_css_px=dict(x=500, y=270), viewport_css_px=dict(width=960, height=720),
                    budgets=dict(actions_remaining=40, looks_remaining=22))
        policy = BinReturnPolicy(strategy)
        open_image = policy.next(view)
        self.assertEqual(open_image["perceived_ref"], "harbour")
        policy.accept(open_image, dict(status="applied"))
        policy.accept(dict(type="pointer", point_css_px=dict(x=800, y=30)), dict(status="applied"))
        return policy, image, view

    def test_wheel_reacquires_at_remembered_fixation_and_resolves_current_named_thumbnail(self):
        for placement in ("overlaid", "below"):
            with self.subTest(placement=placement):
                policy, image, view = self._inspected_wheel()
                generate = dict(image, ref="generate", observed_text_chunks=["Generate"],
                                bounds_css_px=dict(x=82, y=440, width=205, height=48))
                outside = dict(view, view_id="outside", observed_regions=[generate], fixation_css_px=dict(x=185, y=460))
                look = policy.next(outside)
                self.assertEqual((look["type"], look["point_css_px"]), ("look", view["fixation_css_px"]))
                policy.accept(look, dict(status="applied", new_view_id="new"))
                current_image = dict(image, ref="current-image", observed_text_chunks=["Meadow"],
                                     bounds_css_px=dict(x=408, y=222, width=200, height=120))
                regions = [current_image]
                if placement == "below":
                    regions = [dict(current_image, observed_text_chunks=None),
                               dict(image, ref="name", pointer_permission="none", perceived_affordance="text_block",
                                    observed_text_chunks=["Meadow"], bounds_css_px=dict(x=458, y=345, width=70, height=16))]
                wheel = policy.next(dict(view, view_id="new", observed_regions=regions))
                self.assertEqual((wheel["view_id"], wheel["type"], wheel["at_css_px"], wheel["delta_y_css_px"]),
                                 ("new", "scroll", dict(x=508, y=282), 144))

    def test_wheel_rejects_stale_ambiguous_unrelated_and_exhausted_targets(self):
        for kind in ("unread", "uncertain", "duplicate", "wrong-column", "toolbar-height", "oversized", "no-budget"):
            with self.subTest(kind=kind):
                policy, image, view = self._inspected_wheel()
                generate = dict(image, ref="elsewhere", observed_text_chunks=["Generate"],
                                bounds_css_px=dict(x=82, y=440, width=205, height=48))
                look = policy.next(dict(view, view_id="outside", observed_regions=[generate]))
                policy.accept(look, dict(status="applied", new_view_id="new"))
                updates = {
                    "unread": dict(observed_text_chunks=None, reading_availability="look_again"),
                    "uncertain": dict(geometry_quality="uncertain"), "duplicate": {},
                    "wrong-column": dict(bounds_css_px=dict(x=0, y=210, width=200, height=120)),
                    "toolbar-height": dict(bounds_css_px=dict(x=400, y=210, width=200, height=48)),
                    "oversized": dict(bounds_css_px=dict(x=400, y=205, width=300, height=400)),
                    "no-budget": {},
                }
                current = dict(image, ref="fresh", observed_text_chunks=["Other"])
                current.update(updates[kind])
                regions = [current, dict(current, ref="also-fresh")] if kind == "duplicate" else [current]
                now = dict(view, view_id="new", observed_regions=regions)
                if kind == "no-budget":
                    now.update(budgets=dict(actions_remaining=2, looks_remaining=0))
                self.assertEqual(policy.next(now)["type"], "stop")
        baseline, image, view = self._inspected_wheel("viewport-sweep-captions")
        generate = dict(image, ref="generate", observed_text_chunks=["Generate"],
                        bounds_css_px=dict(x=82, y=440, width=205, height=48))
        self.assertEqual(baseline.next(dict(view, observed_regions=[generate]))["type"], "scroll")

    def test_stale_reacquisition_receipt_does_not_authorize_a_wheel_at_the_old_point(self):
        policy, image, view = self._inspected_wheel()
        unrelated = dict(image, ref="current-generate", observed_text_chunks=["Generate"],
                         bounds_css_px=dict(x=82, y=440, width=205, height=48))
        outside = dict(view, view_id="outside", observed_regions=[unrelated])
        look = policy.next(outside)
        policy.accept(look, dict(status="stale"))
        result = policy.next(dict(outside, view_id="refreshed"))
        self.assertEqual((look["type"], result["type"]), ("look", "stop"))

    def test_caption_sweep_uses_one_current_identified_image_in_either_placement(self):
        policy = BinReturnPolicy("viewport-sweep-captions")
        image = dict(ref="ref-img", perceived_affordance="button_like", pointer_permission="click_and_hover",
                     geometry_quality="rounded", observed_text_chunks=None, reading_availability="look_again",
                     bounds_css_px=dict(x=50, y=25, width=120, height=60))
        caption = dict(ref="ref-word", perceived_affordance="text_block", pointer_permission="none",
                       geometry_quality="rounded", observed_text_chunks=["Harbour"], reading_availability="readable_now",
                       bounds_css_px=dict(x=85, y=88, width=55, height=16))
        view = dict(view_id="current", viewport_css_px=dict(width=960, height=720),
                    budgets=dict(actions_remaining=20, looks_remaining=12), geometry_grid_css_px=4,
                    observed_regions=[], peripheral_cues=[])
        for stage, name in ((0, "Harbour"), (2, "Lighthouse")):
            policy.stage = stage
            label = dict(caption, observed_text_chunks=[name])
            for regions in ([dict(image, observed_text_chunks=[name])], [image, label]):
                current = dict(view, observed_regions=regions)
                self.assertEqual(identified_thumbnail(current, name)["ref"], image["ref"])
                click = policy.next(current)
                self.assertEqual((click["type"], click["view_id"], click["perceived_ref"]),
                                 ("pointer", "current", image["ref"]))
            for regions in ([image, label, dict(label, ref="ref-duplicate-name")],
                            [image, label, dict(image, ref="ref-competing-image")],
                            [image, dict(label, geometry_quality="uncertain")],
                            [image, dict(label, observed_text_chunks=[name + " Lights"])]):
                current = dict(view, observed_regions=regions)
                self.assertIsNone(identified_thumbnail(current, name))
                self.assertNotEqual(policy.next(current)["type"], "pointer")

    def test_following_a_visible_plain_name_requires_reidentification_after_the_look(self):
        policy = BinReturnPolicy("viewport-sweep-captions")
        name = dict(ref="prior-word", observed_text_chunks=["Harbour"], geometry_quality="rounded",
                    perceived_affordance="text_block", pointer_permission="none", reading_availability="readable_now",
                    bounds_css_px=dict(x=100, y=160, width=60, height=16))
        view = dict(view_id="prior", viewport_css_px=dict(width=960, height=720), geometry_grid_css_px=4,
                    budgets=dict(actions_remaining=20, looks_remaining=12), observed_regions=[name], peripheral_cues=[])
        look = policy.next(view)
        self.assertEqual((look["type"], look["point_css_px"]), ("look", dict(x=130, y=128)))
        self.assertNotEqual(policy.next(dict(view, view_id="new", observed_regions=[]))["type"], "pointer")
        exhausted = dict(view, budgets=dict(actions_remaining=2, looks_remaining=0))
        self.assertEqual(BinReturnPolicy("viewport-sweep-captions").next(exhausted)["type"], "stop")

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
