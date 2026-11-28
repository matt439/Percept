import unittest
from unittest.mock import patch

from percept.browser_policy import CommanderPolicy, LiveBrowser
from percept.core import Episode, word_boxes
from percept.demo import BASELINE, load_persona


class CommanderPolicyTest(unittest.TestCase):
    def test_focus_cue_is_observed_only_with_the_field_edge(self):
        words = word_boxes("Find commander", 153, 312, 14)
        scene = {
            "width": 400, "height": 640,
            "text": [{"font_css_px": 14, "words": [{"text": word, "box": vars(box)} for word, box in words]}],
            "controls": [{"label": "private composed label", "text_entry": True, "focused": True,
                          "disabled": False, "bounds": {"x": 120, "y": 300, "width": 170, "height": 40}}],
        }
        with patch("percept.browser_policy.exchange", return_value=scene):
            app = LiveBrowser("commander-discovery")
        episode = Episode(app, load_persona(BASELINE))
        observed_field = episode.view["observed_regions"][0]
        self.assertEqual("text_field_like", observed_field["perceived_affordance"])
        self.assertEqual(observed_field["ref"], episode.view["focus_ref"])
        self.assertEqual(["focus_ring"], observed_field["visible_cues"])
        self.assertIsNone(observed_field["observed_text_chunks"])

        revised = {**scene, "controls": [dict(scene["controls"][0], bounds={
            "x": 0, "y": 220, "width": 400, "height": 200})]}
        with patch("percept.browser_policy.exchange", return_value=revised):
            episode = Episode(LiveBrowser("commander-discovery"), load_persona(BASELINE))
        episode.apply(dict(schema_version="0.1", kind="action", action_id="action-00000001",
                           view_id=episode.view["view_id"], type="look", point_css_px={"x": 200, "y": 320},
                           dwell_ms=250))
        projected = episode.view
        self.assertIsNone(projected["focus_ref"])
        self.assertEqual([], projected["observed_regions"][0]["visible_cues"])
        self.assertEqual(["Find commander"], projected["observed_regions"][0]["observed_text_chunks"])

    def test_text_entry_rejects_unobserved_focus_old_views_and_live_focus_drift(self):
        base = {"text_entry": True, "disabled": False, "bounds": {"x": 130, "y": 300, "width": 140, "height": 40}}
        scene = {"width": 400, "height": 640, "text": [], "controls": [dict(base, focused=True)]}
        unfocused = {**scene, "controls": [dict(base, focused=False)]}

        def action(episode, n, kind, **fields):
            return dict(schema_version="0.1", kind="action", action_id=f"action-{n:08x}",
                        view_id=episode.view["view_id"], type=kind, **fields)

        with patch("percept.browser_policy.exchange", return_value=unfocused):
            episode = Episode(LiveBrowser("commander-discovery"), load_persona(BASELINE))
        with patch("percept.browser_policy.exchange") as exchange:
            receipt = episode.apply(action(episode, 1, "type_text", text="Marwyn"))
            self.assertEqual(("rejected", "not_available"), (receipt["status"], receipt["feedback_code"]))
            exchange.assert_not_called()

        with patch("percept.browser_policy.exchange", return_value=scene):
            episode = Episode(LiveBrowser("commander-discovery"), load_persona(BASELINE))
        queued = action(episode, 2, "type_text", text="Marwyn")
        episode.apply(action(episode, 1, "look", point_css_px={"x": 200, "y": 320}, dwell_ms=250))
        with patch("percept.browser_policy.exchange") as exchange:
            self.assertEqual("stale", episode.apply(queued)["status"])
            exchange.assert_not_called()

        drifted = dict(accepted=False, changed=False, scene=unfocused)
        with patch("percept.browser_policy.exchange", return_value=drifted) as exchange:
            self.assertEqual("stale", episode.apply(action(episode, 3, "type_text", text="Marwyn"))["status"])
            exchange.assert_called_once_with("type_text", text="Marwyn")
        self.assertIsNone(episode.view["focus_ref"])

    def test_search_requires_an_observed_field_and_candidate_selection_requires_result_text(self):
        policy = CommanderPolicy()

        def view(n, *regions, focus_ref=None):
            return dict(view_id=f"view-{n:08x}", viewport_css_px=dict(width=400, height=640),
                        fixation_css_px=dict(x=200, y=320), budgets=dict(looks_remaining=40, actions_remaining=60),
                        observed_regions=list(regions), peripheral_cues=[], focus_ref=focus_ref)

        def region(n, label, affordance="button_like", *, focused=False):
            return dict(ref=f"ref-{n:08x}", bounds_css_px=dict(x=160, y=300, width=80, height=40),
                        perceived_affordance=affordance, can_type_if_focused=affordance == "text_field_like",
                        visible_cues=["focus_ring"] if focused else [], pointer_permission="click_and_hover",
                        observed_text_chunks=[label] if label else None)

        def choose(n, label):
            target = region(n, label)
            action = policy.next(view(n, target))
            self.assertEqual("pointer", action["type"])
            self.assertEqual(target["ref"], action["perceived_ref"])
            policy.accept(action, {"status": "applied"})

        choose(1, "Build from my cards")
        choose(2, "Find commanders")
        self.assertEqual("look", policy.next(view(3, region(3, "Find a commander by name")))["type"])

        search = region(4, "commander by name", "text_field_like")
        click = policy.next(view(4, search))
        self.assertEqual("pointer", click["type"])
        policy.accept(click, {"status": "applied"})
        search = region(5, None, "text_field_like", focused=True)
        self.assertEqual("look", policy.next(view(5, search))["type"])
        type_text = policy.next(view(6, search, focus_ref=search["ref"]))
        self.assertEqual("type_text", type_text["type"])
        self.assertEqual("Marwyn", type_text["text"])
        policy.accept(type_text, {"status": "applied"})

        field_value = region(7, "Marwyn", "text_field_like", focused=True)
        self.assertEqual("look", policy.next(view(7, field_value, focus_ref=field_value["ref"]))["type"])
        choose(8, "Marwyn,")
        choose(9, "free tonight")
        status = region(10, "23 open slots", "text_block")
        self.assertEqual("look", policy.next(view(10, status))["type"])
        choose(11, "Use this draft")
        choose(12, "Undo")
        report = policy.next(view(13))
        self.assertEqual("complete", report["report_status"])
        self.assertEqual([dict(question_key="slots", value=23,
                               evidence=[dict(view_id="view-0000000a", ref=status["ref"])])],
                         report["answer_items"])
