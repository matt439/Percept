from contextlib import redirect_stdout
from io import StringIO
from itertools import permutations
import json
import unittest
from unittest.mock import patch

from percept import browser_policy
from percept.draft_line_reader import LineFollowingDraftPolicy
from percept.word_following_reader import WordFollowingDraftPolicy


def view(step, text, x, *, y=100, quality="rounded", role="text_block", memory=8):
    return dict(view_id=f"view-{step:08x}", viewport_css_px=dict(width=375, height=852),
                geometry_grid_css_px=4, fixation_css_px=dict(x=x + 15, y=y + 10),
                budgets=dict(looks_remaining=40, actions_remaining=60, memory_items_remaining=memory),
                peripheral_cues=[], observed_regions=[dict(
                    ref=f"ref-{step:08x}", bounds_css_px=dict(x=x, y=y, width=30, height=20),
                    perceived_affordance=role, geometry_quality=quality, pointer_permission="none",
                    observed_text_chunks=[text], reading_availability="look_again")])


def reader(*stages):
    return WordFollowingDraftPolicy(stages or ("read",), "slots", "")


class WordFollowingReaderTests(unittest.TestCase):
    def test_last_look_can_activate_either_observed_draft_label(self):
        for label in ("Apply", "Use this draft", "Use this", "this draft", "this", "draft", "Apply now"):
            with self.subTest(label=label):
                policy = reader("read", "Use this draft", "Undo")
                policy.next(view(1, "98 open slots", 62))
                final = view(2, label, 150, role="button_like")
                final["observed_regions"][0]["pointer_permission"] = "click_and_hover"
                final["budgets"]["looks_remaining"] = 0
                action = policy.next(final)
                if label in ("Apply", "Use this draft", "Use this", "this draft"):
                    self.assertEqual(action["type"], "pointer")
                    self.assertEqual(action["perceived_ref"], final["observed_regions"][0]["ref"])
                else:
                    self.assertEqual(action["type"], "stop")

    def test_early_apply_reading_only_guides_a_fresh_look_after_the_count(self):
        policy = reader("read", "Use this draft", "Undo")
        button = view(1, "Apply", 150, y=800, role="button_like")
        button["observed_regions"][0]["pointer_permission"] = "click_and_hover"
        self.assertEqual(policy.next(button)["type"], "look")
        look = policy.next(view(2, "98 open slots", 60))
        self.assertEqual(look["type"], "look")
        self.assertEqual(look["point_css_px"]["y"], 810)
        self.assertLessEqual(abs(look["point_css_px"]["x"] - 165), 15)
        unrelated = view(3, "Apply", 150, y=800)
        self.assertEqual(policy.next(unrelated)["type"], "look")

    def test_dispatch_attests_opt_in_reader(self):
        with (patch.dict(browser_policy.os.environ, {"PERCEPT_DRAFT_READER": "word-following"}, clear=True),
              patch("sys.argv", ["broker", "narrow", "undo-routes"]),
              patch.object(browser_policy, "LiveBrowser"),
              patch.object(browser_policy, "run", return_value={}) as run, redirect_stdout(StringIO()) as stream):
            browser_policy.main()
        self.assertIsInstance(run.call_args.kwargs["policy"], WordFollowingDraftPolicy)
        self.assertEqual(json.loads(stream.getvalue())["result"]["draft_reader"], "word-following")

    def test_observed_word_order_is_independent_of_look_order(self):
        readings = (("57", 30), ("open", 62), ("slots", 98))
        for order in permutations(readings):
            with self.subTest(order=order):
                policy = reader()
                seen = {}
                for step, (word, x) in enumerate(order, 1):
                    projected = view(step, word, x)
                    seen[word] = dict(view_id=projected["view_id"], ref=projected["observed_regions"][0]["ref"])
                    action = policy.next(projected)
                    if step < 3:
                        self.assertEqual(action["type"], "look")
                        self.assertEqual(policy.answer_items(), [])
                answer, = action["answer_items"]
                self.assertEqual(answer["value"], 57)
                self.assertEqual(answer["evidence"], [seen[word] for word, _ in readings])

    def test_chunk_with_two_words_has_one_citation(self):
        policy = reader()
        policy.next(view(1, "0 open", 30))
        answer, = policy.next(view(2, "slots today", 62))["answer_items"]
        self.assertEqual(answer["value"], 0)
        self.assertEqual([ref["ref"] for ref in answer["evidence"]], ["ref-00000001", "ref-00000002"])

    def test_missing_word_wrong_order_or_unreliable_geometry_cannot_form_a_claim(self):
        for middle in (view(2, "opened", 62), view(2, "open tables", 62), view(2, "open", 62, y=140),
                       view(2, "open", 20), view(2, "open", 170), view(2, "open", 62, quality="uncertain"),
                       view(2, "open", 62, role="button_like")):
            with self.subTest(observation=middle["observed_regions"][0]):
                policy = reader()
                policy.next(view(1, "57", 30))
                policy.next(middle)
                self.assertEqual(policy.next(view(3, "slots", 98))["type"], "look")
                self.assertEqual(policy.answer_items(), [])

    def test_unrelated_cues_keep_existing_line_following_search(self):
        for label in ("unrelated", "(38"):
            original = LineFollowingDraftPolicy(["read"], "slots", "")
            opt_in = reader()
            observation = view(1, label, 130)
            self.assertEqual(original.next(observation), opt_in.next(observation))

    def test_stale_changed_or_evicted_partial_must_be_observed_again(self):
        for action, status in (("look", "stale"), ("pointer", "applied"), ("scroll", "applied")):
            with self.subTest(status=status, action=action):
                policy = reader()
                policy.next(view(1, "57", 30))
                policy.accept(dict(type=action), dict(status=status))
                self.assertEqual(policy.remember(), [])
                policy.next(view(2, "open", 62))
                policy.next(view(3, "slots", 98))
                self.assertEqual(policy.answer_items(), [])
        policy = reader()
        policy.next_with_context(view(1, "57", 30), [])
        policy.next_with_context(view(2, "open", 62), policy.remember())
        available = [ref for ref in policy.remember() if ref["view_id"] != "view-00000001"]
        self.assertEqual(policy.next_with_context(view(3, "slots", 98), available)["type"], "look")

    def test_stop_uses_current_word_without_evicting_the_oldest_citation(self):
        for stages in (("read",), ("read", "Use this draft")):
            with self.subTest(stages=stages):
                policy = reader(*stages)
                policy.next_with_context(view(1, "57", 30, memory=2), [])
                policy.next_with_context(view(2, "open", 62, memory=2), policy.remember())
                action = policy.next_with_context(view(3, "slots", 98, memory=2), policy.remember())
                self.assertEqual(action["type"], "stop")
                self.assertEqual(action["answer_items"][0]["value"], 57)
                self.assertEqual(policy.remember(), [])
                self.assertEqual(action["report_status"], "complete" if len(stages) == 1 else "confused")
