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

    def _inspected_below(self, strategy="reacquire-thumbnail-wheel", *, tile_height=112, fix_y=292, cap_y=332):
        image = dict(ref="harbour-img", perceived_affordance="button_like", pointer_permission="click_and_hover",
                     geometry_quality="rounded", observed_text_chunks=None, reading_availability="look_again",
                     bounds_css_px=dict(x=370, y=cap_y - tile_height, width=268, height=tile_height))
        caption = dict(ref="harbour-word", perceived_affordance="text_block", pointer_permission="none",
                       geometry_quality="rounded", observed_text_chunks=["Harbour"], reading_availability="readable_now",
                       bounds_css_px=dict(x=472, y=cap_y, width=64, height=20))
        view = dict(view_id="initial", observed_regions=[image, caption], peripheral_cues=[], geometry_grid_css_px=4,
                    fixation_css_px=dict(x=504, y=fix_y), viewport_css_px=dict(width=960, height=720),
                    budgets=dict(actions_remaining=40, looks_remaining=22))
        policy = BinReturnPolicy(strategy)
        open_image = policy.next(view)
        self.assertEqual(open_image["perceived_ref"], "harbour-img")
        policy.accept(open_image, dict(status="applied"))
        policy.accept(dict(type="pointer", point_css_px=dict(x=800, y=30)), dict(status="applied"))
        return policy, image, caption, view

    def test_reacquire_wheel_reframes_clipped_overlaid_tile_and_scrolls(self):
        for clipped in ("bottom", "top"):
            with self.subTest(clipped=clipped):
                policy, image, view = self._inspected_wheel("reacquire-thumbnail-wheel")
                # Fixation at (505, 270) is offset horizontally from tile centre 500;
                # reacquisition must preserve fixation.x so clipped width stays matched.
                policy.wheel_fixation = (505, 270)
                policy.tile_top_offset = 60
                policy.tile_bottom_offset = -60
                if clipped == "bottom":
                    partial = dict(image, ref="garden-part", observed_text_chunks=["Garden"],
                                   bounds_css_px=dict(x=400, y=260, width=200, height=72))
                    expected_y = 320
                    full_y = 260
                else:
                    partial = dict(image, ref="garden-part", observed_text_chunks=["Garden"],
                                   bounds_css_px=dict(x=400, y=180, width=200, height=72))
                    expected_y = 192
                    full_y = 132
                post_scroll = dict(view, view_id="post", fixation_css_px=dict(x=505, y=270),
                                   observed_regions=[partial])
                look = policy.next(post_scroll)
                self.assertEqual((look["type"], look["point_css_px"]), ("look", dict(x=505, y=expected_y)))
                policy.accept(look, dict(status="applied", new_view_id="framed"))
                full = dict(partial, ref="garden-full",
                            bounds_css_px=dict(x=400, y=full_y, width=200, height=120))
                wheel = policy.next(dict(post_scroll, view_id="framed",
                                         fixation_css_px=dict(x=505, y=expected_y), observed_regions=[full]))
                self.assertEqual((wheel["view_id"], wheel["type"], wheel["at_css_px"], wheel["delta_y_css_px"]),
                                 ("framed", "scroll", dict(x=500, y=full_y + 60), 144))

    def test_reacquire_wheel_uncovers_below_caption_in_one_or_two_looks(self):
        # 1-look path: box.y + inspected_tile.height reveals both caption and matching shape.
        policy, image, caption, view = self._inspected_below()
        unnamed = dict(image, ref="orchard-unnamed", bounds_css_px=dict(x=370, y=240, width=268, height=124))
        post_scroll = dict(view, view_id="post", fixation_css_px=dict(x=504, y=302), observed_regions=[unnamed])
        policy.visited.add((504, 302))
        look = policy.next(post_scroll)
        self.assertEqual((look["type"], look["point_css_px"]), ("look", dict(x=504, y=352)))
        policy.accept(look, dict(status="applied", new_view_id="named"))
        named_img = dict(image, ref="orchard-img", bounds_css_px=dict(x=370, y=280, width=268, height=112))
        named_cap = dict(caption, ref="orchard-word", observed_text_chunks=["Orchard"],
                         bounds_css_px=dict(x=472, y=392, width=64, height=20))
        wheel = policy.next(dict(post_scroll, view_id="named", fixation_css_px=dict(x=504, y=352),
                                 observed_regions=[named_img, named_cap]))
        self.assertEqual((wheel["view_id"], wheel["type"], wheel["at_css_px"], wheel["delta_y_css_px"]),
                         ("named", "scroll", dict(x=504, y=336), 144))

        # 2-look path: first look exposes caption with clipped tile; second frames via caption_offset.
        policy2, image2, caption2, view2 = self._inspected_below(tile_height=120, fix_y=270, cap_y=333)
        unnamed2 = dict(image2, ref="meadow-unnamed", bounds_css_px=dict(x=370, y=240, width=268, height=90))
        post2 = dict(view2, view_id="p1", fixation_css_px=dict(x=504, y=285), observed_regions=[unnamed2])
        policy2.visited.add((504, 285))
        look1 = policy2.next(post2)
        self.assertEqual((look1["type"], look1["point_css_px"]), ("look", dict(x=504, y=360)))
        policy2.accept(look1, dict(status="applied", new_view_id="p2"))
        clipped_img = dict(image2, ref="meadow-clip", bounds_css_px=dict(x=370, y=288, width=268, height=72))
        meadow_cap = dict(caption2, ref="meadow-word", observed_text_chunks=["Meadow"],
                          bounds_css_px=dict(x=472, y=363, width=64, height=20))
        look2 = policy2.next(dict(post2, view_id="p2", fixation_css_px=dict(x=504, y=360),
                                  observed_regions=[clipped_img, meadow_cap]))
        self.assertEqual((look2["type"], look2["point_css_px"]), ("look", dict(x=504, y=300)))
        policy2.accept(look2, dict(status="applied", new_view_id="p3"))
        full_img = dict(image2, ref="meadow-full", bounds_css_px=dict(x=370, y=240, width=268, height=120))
        wheel2 = policy2.next(dict(post2, view_id="p3", fixation_css_px=dict(x=504, y=300),
                                   observed_regions=[full_img, meadow_cap]))
        self.assertEqual((wheel2["view_id"], wheel2["type"], wheel2["at_css_px"], wheel2["delta_y_css_px"]),
                         ("p3", "scroll", dict(x=504, y=300), 144))

    def test_reacquire_wheel_rejects_invalid_targets_stale_receipts_and_never_loops(self):
        for kind in ("unread", "uncertain", "duplicate", "wrong-column", "toolbar-height", "oversized", "no-budget"):
            with self.subTest(kind=kind):
                policy, image, view = self._inspected_wheel("reacquire-thumbnail-wheel")
                generate = dict(image, ref="elsewhere", observed_text_chunks=["Generate"],
                                bounds_css_px=dict(x=82, y=440, width=205, height=48))
                look = policy.next(dict(view, view_id="outside", observed_regions=[generate]))
                policy.accept(look, dict(status="applied", new_view_id="new"))
                updates = {
                    "unread": dict(observed_text_chunks=None, reading_availability="look_again"),
                    "uncertain": dict(geometry_quality="uncertain"),
                    "duplicate": {},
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

        # Stale receipt during reacquisition must block further looks and stop.
        policy, image, view = self._inspected_wheel("reacquire-thumbnail-wheel")
        partial = dict(image, ref="part", observed_text_chunks=["Garden"],
                       bounds_css_px=dict(x=400, y=260, width=200, height=72))
        look = policy.next(dict(view, view_id="v1", observed_regions=[partial]))
        self.assertEqual(look["type"], "look")
        policy.accept(look, dict(status="stale"))
        self.assertEqual(policy.next(dict(view, view_id="v2", observed_regions=[partial]))["type"], "stop")

        # Missing caption after 1 look in below mode stops without a second blind look.
        policy_b, image_b, _, view_b = self._inspected_below()
        unnamed = dict(image_b, ref="u1", bounds_css_px=dict(x=370, y=240, width=268, height=124))
        policy_b.visited.add((504, 302))
        look_b = policy_b.next(dict(view_b, view_id="b1", fixation_css_px=dict(x=504, y=302), observed_regions=[unnamed]))
        self.assertEqual(look_b["type"], "look")
        policy_b.accept(look_b, dict(status="applied", new_view_id="b2"))
        still_unnamed = dict(image_b, ref="u2", bounds_css_px=dict(x=370, y=280, width=268, height=112))
        self.assertEqual(policy_b.next(dict(view_b, view_id="b2", fixation_css_px=dict(x=504, y=352),
                                            observed_regions=[still_unnamed]))["type"], "stop")

    def test_second_column_wheel_records_sibling_column_sweeps_after_scroll_and_stops_at_end(self):
        # Overlay: ignores 48px sidebar button and oversized block, records sibling thumbnail,
        # sweeps second column after an applied scroll, opens Lighthouse if found, else reacquires.
        policy, image, view = self._inspected_wheel("second-column-wheel")
        sidebar = dict(image, ref="gen", observed_text_chunks=["Generate"],
                       bounds_css_px=dict(x=50, y=440, width=200, height=48))
        oversized = dict(image, ref="big", observed_text_chunks=["Big"],
                         bounds_css_px=dict(x=650, y=100, width=200, height=300))
        policy._record_sibling_column(dict(view, observed_regions=[sidebar, oversized]))
        self.assertIsNone(policy.sibling_column_x)
        sibling = dict(image, ref="meadow", observed_text_chunks=["Meadow"],
                       bounds_css_px=dict(x=650, y=210, width=204, height=120))
        policy._record_sibling_column(dict(view, observed_regions=[sibling]))
        self.assertEqual(policy.sibling_column_x, 752.0)

        # After an applied scroll, look across the second column on the current tile's framed row.
        policy.accept(dict(type="scroll"), dict(status="applied"))
        partial = dict(image, ref="garden", observed_text_chunks=None, reading_availability="look_again",
                       bounds_css_px=dict(x=400, y=260, width=200, height=72))
        look = policy.next(dict(view, view_id="after-scroll", observed_regions=[partial]))
        self.assertEqual((look["type"], look["point_css_px"]), ("look", dict(x=752.0, y=320.0)))
        policy.accept(look, dict(status="applied", new_view_id="right-col"))

        # If Lighthouse is read in the second column, open it immediately.
        lighthouse = dict(image, ref="lh", observed_text_chunks=["Lighthouse"],
                          bounds_css_px=dict(x=650, y=260, width=204, height=120))
        click = policy.next(dict(view, view_id="right-col", fixation_css_px=dict(x=752.0, y=320.0),
                                 observed_regions=[lighthouse]))
        self.assertEqual((click["type"], click["perceived_ref"]), ("pointer", "lh"))

        # If another image is read instead, fall back to wheel reacquisition; a no_effect scroll stops cleanly.
        policy2, image2, view2 = self._inspected_wheel("second-column-wheel")
        policy2._record_sibling_column(dict(view2, observed_regions=[sibling]))
        policy2.accept(dict(type="scroll"), dict(status="applied"))
        l1 = policy2.next(dict(view2, view_id="s1", observed_regions=[partial]))
        policy2.accept(l1, dict(status="applied", new_view_id="s2"))
        cliffs = dict(sibling, ref="cliffs", observed_text_chunks=["Cliffs"])
        l2 = policy2.next(dict(view2, view_id="s2", fixation_css_px=dict(x=752.0, y=320.0),
                               observed_regions=[cliffs]))
        self.assertEqual((l2["type"], l2["point_css_px"]), ("look", dict(x=500, y=270)))
        policy2.accept(dict(type="scroll"), dict(status="no_effect"))
        policy2.reacquiring_tile = False
        read_tile = dict(image2, ref="garden-read", observed_text_chunks=["Garden"])
        stop = policy2.next(dict(view2, view_id="s3", observed_regions=[read_tile]))
        self.assertEqual((stop["type"], stop["summary"]), ("stop", "The bin search reached its end."))

        # Below-caption mode uses box.y + inspected_tile.height for the second-column look.
        policy_b, image_b, _, view_b = self._inspected_below("second-column-wheel")
        sibling_b = dict(image_b, ref="meadow-b", bounds_css_px=dict(x=652, y=186, width=266, height=144))
        policy_b._record_sibling_column(dict(view_b, observed_regions=[sibling_b]))
        self.assertEqual(policy_b.sibling_column_x, 785.0)
        policy_b.accept(dict(type="scroll"), dict(status="applied"))
        unnamed_b = dict(image_b, ref="orchard-b", bounds_css_px=dict(x=370, y=240, width=268, height=124))
        look_b = policy_b.next(dict(view_b, view_id="b1", observed_regions=[unnamed_b]))
        self.assertEqual((look_b["type"], look_b["point_css_px"]), ("look", dict(x=785.0, y=352)))

        # Single-column bin (no sibling column ever observed) degrades cleanly to reacquire-thumbnail-wheel.
        single, img_s, view_s = self._inspected_wheel("second-column-wheel")
        single.accept(dict(type="scroll"), dict(status="applied"))
        self.assertIsNone(single.sibling_column_x)
        action_s = single.next(dict(view_s, view_id="single", observed_regions=[partial]))
        self.assertEqual(action_s["type"], "look")
