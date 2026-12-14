import unittest

from percept.library_preview_policy import LibraryPreviewPolicy


def region(ref, x, y, width, height, *chunks, kind="button_like"):
    return dict(ref=ref, perceived_affordance=kind, bounds_css_px=dict(x=x, y=y, width=width, height=height),
                observed_text_chunks=list(chunks), pointer_permission="click_and_hover" if kind == "button_like" else "none",
                reading_availability="readable_now")


def view(n, *regions):
    return dict(view_id=f"view-{n}", viewport_css_px={"width": 700, "height": 500},
                geometry_grid_css_px=4, fixation_css_px={"x": 350, "y": 250}, observed_regions=regions,
                peripheral_cues=[], budgets=dict(looks_remaining=30, actions_remaining=35, memory_items_remaining=8))


def context(policy):
    return [dict(view_id=r["view_id"], ref=r["ref"], text=[r["observed_text"]]) for r in policy.remember()]


class LibraryPreviewPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = LibraryPreviewPolicy([{"mode": "click", "label": "Preview"}], "Copper meadow garden")

    def test_binds_an_adjacent_current_control_to_the_separate_title(self):
        title = region("title", 80, 200, 250, 90, "Copper meadow garden", "20 cards")
        for box in [(330, 230, 64, 28), (100, 290, 145, 30)]:
            with self.subTest(box=box):
                policy = LibraryPreviewPolicy([{"mode": "click", "label": "Preview"}], "Copper meadow garden")
                expected = region("target", *box, "Preview Copper")
                wrong = region("other", 330, 335, 64, 28, "Preview")
                action = policy.next_with_context(view(1, wrong, title, expected), [])
                self.assertEqual("target", action["perceived_ref"])
                self.assertEqual("title", policy.summary()["title_readings"][0]["ref"])

    def test_overlapping_title_fragments_from_same_row_require_retention(self):
        left = region("first", 100, 150, 175, 80, "Copper meadow", "20 cards")
        right = region("second", 170, 150, 160, 80, "meadow garden", "3 missing")
        button = region("action", 330, 171, 60, 30, "Preview")
        action = self.policy.next_with_context(view(1, left, button), [])
        self.assertEqual("look", action["type"])
        self.policy.accept(action, {"status": "applied"})
        action = self.policy.next_with_context(view(2, right, button), context(self.policy))
        self.assertEqual(("pointer", "action"), (action["type"], action["perceived_ref"]))
        self.assertEqual([("first", 1), ("second", 2)],
                         [(r["ref"], r["trace_step"]) for r in self.policy.summary()["title_readings"]])
        self.policy.accept(action, {"status": "no_effect"})
        self.assertEqual([], self.policy.remember())
        self.assertEqual(2, len(self.policy.summary()["title_readings"]))

    def test_neighbour_row_or_evicted_reading_cannot_complete_title(self):
        for offset, evict in [(100, False), (0, True)]:
            with self.subTest(offset=offset, evict=evict):
                self.setUp()
                first = region("first", 100, 150, 175, 80, "Copper meadow", "20 cards")
                other = region("other", 110, 150 + offset, 170, 80, "meadow garden", "3 missing")
                self.policy.next_with_context(view(1, first), [])
                button = region("preview", 280, 170 + offset, 60, 30, "Preview")
                action = self.policy.next_with_context(view(2, other, button), [] if evict else context(self.policy))
                self.assertEqual("look", action["type"])

    def test_stale_or_scrolled_title_and_button_name_alone_are_insufficient(self):
        title = region("title", 80, 200, 250, 90, "Copper meadow garden", "20 cards")
        for kind, status in [("look", "stale"), ("scroll", "applied")]:
            with self.subTest(kind=kind):
                self.setUp()
                self.policy.next_with_context(view(1, title), [])
                self.policy.accept({"type": kind}, {"status": status})
                self.assertEqual([], self.policy.remember())
                named_suffix = region("suffix", 80, 200, 250, 44, "Copper meadow garden")
                unrelated = region("another", 330, 208, 65, 30, "Preview")
                self.assertEqual("look", self.policy.next_with_context(view(2, named_suffix, unrelated), [])["type"])

    def test_two_adjacent_actions_or_wrong_named_action_do_not_authorize_a_click(self):
        title = region("title", 80, 200, 250, 90, "Copper meadow garden", "20 cards")
        first = region("first", 330, 225, 60, 28, "Preview")
        second = region("second", 100, 290, 80, 30, "Preview")
        wrong = region("wrong", 330, 225, 90, 28, "Preview Copper mountain")
        self.assertEqual("look", self.policy.next_with_context(view(1, title, first, second), [])["type"])
        self.assertEqual("look", self.policy.next_with_context(view(2, title, wrong), context(self.policy))["type"])

    def test_stale_proposal_cannot_supply_a_later_admitted_clicks_title(self):
        preview = region("preview", 300, 120, 64, 28, "Preview")
        def title(ref):
            return region(ref, 100, 100, 200, 90, "Copper meadow garden", "20 cards")
        first = self.policy.next_with_context(view(1, title("old"), preview), [])
        self.policy.accept(first, {"status": "stale"})
        self.assertEqual([], self.policy.summary()["title_readings"])
        second = self.policy.next_with_context(view(2, title("fresh"), preview), [])
        self.policy.accept(second, {"status": "applied"})
        self.assertEqual(["fresh"], [r["ref"] for r in self.policy.summary()["title_readings"]])

    def test_isolated_visible_title_selects_closest_generic_preview_to_the_right(self):
        for column in (44, 181):
            with self.subTest(column=column):
                policy = LibraryPreviewPolicy([{"mode": "click", "label": "Preview"}], "Silver river archive")
                title = region("heading", column, 215, 180, 24, "Silver river archive", kind="text_block")
                left = region("left", column + 46, 217, 72, 30, "Preview")
                above = region("another-row", column + 290, 155, 72, 30, "Preview")
                correct = region("right-row", column + 290, 231, 72, 30, "Preview")
                action = policy.next_with_context(view(1, left, above, title, correct), [])
                self.assertEqual("right-row", action["perceived_ref"])
                self.assertEqual({"x": column + 326, "y": 246}, action["point_css_px"])

    def test_isolated_title_refuses_rounded_tie_and_button_touching_another_row(self):
        title = region("title", 42, 208, 150, 24, "Copper meadow garden", kind="text_block")
        preview = region("candidate", 318, 224, 68, 32, "Preview")
        for conflict in (region("rounded-tie", 318, 186, 68, 32, "Preview"),
                         region("other-row", 209, 205, 109, 68, "Garden of the moon", "30 cards")):
            with self.subTest(ref=conflict["ref"]):
                self.setUp()
                action = self.policy.next_with_context(view(1, title, preview, conflict), [])
                self.assertEqual("look", action["type"])
