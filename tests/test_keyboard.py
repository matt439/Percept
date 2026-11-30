import unittest

from percept.browser_policy import LiveBrowser
from percept.core import Box, Episode
from percept.demo import BASELINE, load_persona


def capture(label, outline=()):
    return dict(width=400, height=640, text=[dict(font_css_px=16, words=[
        dict(text=label, box=dict(x=179, y=310, width=42, height=18))])], controls=[
        dict(bounds=dict(x=124, y=294, width=152, height=48), disabled=False, label="private",
             focused=bool(outline), focus_points=[dict(x=x, y=y) for x, y in outline])])


class KeyboardAdapter(LiveBrowser):
    key_chords = ("Tab", "Shift+Tab", "Escape", "Enter", "Space", "Delete")

    def __init__(self):
        self.task = "navigation"
        self.scene = capture("Begin")
        self.viewport = Box(0, 0, 400, 640)
        self.revision = 0
        self.dispatched = []
        self.effect = "no_effect"
        self.next_scene = None

    def press_key(self, chord):
        self.dispatched.append(chord)
        if self.next_scene:
            self.scene = self.next_scene
            self.next_scene = None
            self.revision += 1
        return self.effect


def action(ep, num, kind, **data):
    return dict(schema_version="0.1", kind="action", action_id=f"action-{num:08x}",
                view_id=ep.view["view_id"], type=kind, **data)


def look(ep, num):
    return ep.apply(action(ep, num, "look", point_css_px=dict(x=200, y=320), dwell_ms=150))


class KeyboardTest(unittest.TestCase):
    def test_sampled_text_field_requires_a_visible_painted_point(self):
        app = KeyboardAdapter()
        app.scene = capture("Search", [(126, 315), (274, 315)])
        app.scene["controls"][0]["text_entry"] = True
        ep = Episode(app, load_persona(BASELINE))
        self.assertIsNone(ep.view["focus_ref"])
        self.assertEqual("rejected", ep.apply(action(ep, 1, "type_text", text="Marwyn"))["status"])
        app.scene["controls"][0]["focus_points"].append(dict(x=200, y=296))
        ep = Episode(app, load_persona(BASELINE))
        self.assertEqual(ep.view["observed_regions"][0]["ref"], ep.view["focus_ref"])
        self.assertNotIn("Enter", ep.view["allowed_key_chords"])

    def test_traversal_updates_focus_without_granting_reading(self):
        for full in (False, True):
            with self.subTest(full=full):
                app = KeyboardAdapter()
                ep = Episode(app, load_persona(BASELINE), full_view=full)
                self.assertEqual(["Tab", "Shift+Tab", "Escape"], ep.view["allowed_key_chords"])
                if not full:
                    look(ep, 1)
                    self.assertEqual(["Begin"], ep.view["observed_regions"][0]["observed_text_chunks"])
                before = ep.view["budgets"]
                app.next_scene, app.effect = capture("Return", [(200, 296)]), "applied"
                self.assertEqual("applied", ep.apply(action(ep, 2, "key", chord="Tab"))["status"])
                observed = ep.view["observed_regions"][0]
                self.assertEqual(observed["ref"], ep.view["focus_ref"])
                self.assertEqual(["focus_ring"], observed["visible_cues"])
                self.assertIn("Enter", ep.view["allowed_key_chords"])
                self.assertNotIn("Delete", ep.view["allowed_key_chords"])
                self.assertEqual(["Return"] if full else None, observed["observed_text_chunks"])
                self.assertEqual(before["looks_remaining"], ep.view["budgets"]["looks_remaining"])
                self.assertEqual(before["actions_remaining"] - 1, ep.view["budgets"]["actions_remaining"])
                if not full:
                    look(ep, 3)
                    self.assertEqual(["Return"], ep.view["observed_regions"][0]["observed_text_chunks"])
                self.assertEqual(["Tab"], app.dispatched)

    def test_activation_requires_an_observed_outline_sample_and_opt_in(self):
        app = KeyboardAdapter()
        # The control overlaps the fovea, but neither visible outline sample reaches it.
        app.scene = capture("Return", [(126, 315), (274, 315)])
        ep = Episode(app, load_persona(BASELINE))
        self.assertIsNone(ep.view["focus_ref"])
        self.assertEqual("rejected", ep.apply(action(ep, 1, "key", chord="Enter"))["status"])
        self.assertEqual("rejected", ep.apply(action(ep, 2, "key", chord="Delete"))["status"])
        app.key_chords = ()
        ep = Episode(app, load_persona(BASELINE), full_view=True)
        self.assertIsNotNone(ep.view["focus_ref"])
        self.assertEqual([], ep.view["allowed_key_chords"])
        self.assertEqual("rejected", ep.apply(action(ep, 3, "key", chord="Tab"))["status"])
        self.assertEqual([], app.dispatched)

    def test_replay_focus_drift_and_exhaustion_do_not_activate_a_new_target(self):
        app = KeyboardAdapter()
        app.scene = capture("Return", [(200, 296)])
        persona = load_persona(BASELINE)
        persona["run_budget"]["max_actions"] = 4
        ep = Episode(app, persona)
        old_action = action(ep, 1, "key", chord="Enter")
        self.assertEqual("no_effect", ep.apply(action(ep, 2, "key", chord="Shift+Tab"))["status"])
        self.assertEqual("stale", ep.apply(old_action)["status"])
        self.assertEqual("rejected", ep.apply(action(ep, 2, "key", chord="Enter"))["status"])
        app.next_scene, app.effect = capture("Changed"), "stale"
        receipt = ep.apply(action(ep, 3, "key", chord="Space"))
        self.assertEqual(("stale", "stale_view"), (receipt["status"], receipt["feedback_code"]))
        self.assertIsNone(ep.view["focus_ref"])
        self.assertIsNone(ep.view["observed_regions"][0]["observed_text_chunks"])
        self.assertEqual("budget_exhausted", ep.apply(action(ep, 4, "key", chord="Tab"))["feedback_code"])
        self.assertEqual(["Shift+Tab", "Space"], app.dispatched)
