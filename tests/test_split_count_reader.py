from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from percept import browser_policy
from percept.split_count_reader import SplitCountDraftPolicy


def region(ref, label, x, y, width, *, quality="rounded", role="text_block"):
    return dict(ref=ref, perceived_affordance=role, geometry_quality=quality,
                bounds_css_px=dict(x=x, y=y, width=width, height=20),
                pointer_permission="none", observed_text_chunks=[label], reading_availability="look_again")


def projected(step, *regions, fixation_x=187):
    return dict(view_id=f"view-{step:08x}", viewport_css_px=dict(width=375, height=852),
                geometry_grid_css_px=4, budgets=dict(looks_remaining=40, actions_remaining=60),
                fixation_css_px=dict(x=fixation_x, y=426), observed_regions=list(regions), peripheral_cues=[])


def reader():
    return SplitCountDraftPolicy(["read"], "slots", "")


class SplitCountReaderTests(unittest.TestCase):
    def test_dispatch_reports_selected_reader(self):
        with (patch.dict(browser_policy.os.environ, {"PERCEPT_DRAFT_READER": "split-count"}, clear=True),
              patch("sys.argv", ["broker", "reference", "undo-routes"]),
              patch.object(browser_policy, "LiveBrowser"),
              patch.object(browser_policy, "run", return_value={}) as run,
              redirect_stdout(StringIO()) as stream):
            browser_policy.main()
        self.assertIsInstance(run.call_args.kwargs["policy"], SplitCountDraftPolicy)
        self.assertEqual(json.loads(stream.getvalue())["result"]["draft_reader"], "split-count")

    def test_split_requires_two_distinct_citations_in_either_reading_order(self):
        number = region("num", "status 57", 295, 424, 42)
        qualifier = region("words", "open slots today", 16, 448, 85)
        for order in ((number, qualifier), (qualifier, number)):
            with self.subTest(order=order[0]["ref"]):
                policy = reader()
                self.assertEqual(policy.next(projected(1, order[0]))["type"], "look")
                self.assertEqual(policy.remember(), [dict(view_id="view-00000001", ref=order[0]["ref"])])
                answer, = policy.next(projected(2, order[1]))["answer_items"]
                self.assertEqual(answer["value"], 57)
                self.assertEqual(answer["evidence"], [dict(view_id=f"view-{order.index(r)+1:08x}", ref=r["ref"])
                                                      for r in (number, qualifier)])

        # The full structured view can project both lines at once.
        answer, = reader().next(projected(1, number, qualifier))["answer_items"]
        self.assertEqual([ref["ref"] for ref in answer["evidence"]], ["num", "words"])

    def test_missing_words_uncertain_or_nonadjacent_geometry_do_not_support_a_split(self):
        original = region("num", "47", 295, 424, 42)
        qualifier = region("words", "open slots", 16, 448, 85)
        cases = [
            (original, region("words", "slots", 16, 448, 85)),
            (original, region("words", "open slots", 16, 424, 85)),
            (original, region("words", "open slots", 16, 478, 85)),
            (original, region("words", "open slots", 250, 448, 85)),
            (original, region("words", "open slots", 16, 448, 85, quality="uncertain")),
            (region("num", "47", 16, 424, 42), qualifier),
            (region("num", "47", 295, 424, 42, quality="uncertain"), qualifier),
            (region("num", "47", 295, 424, 42, role="button_like"), qualifier),
            (region("num", "v47", 295, 424, 42), qualifier),
        ]
        for count, words in cases:
            with self.subTest(count=count, words=words):
                self.assertEqual(reader().next(projected(1, count, words))["type"], "look")

    def test_partial_open_only_guides_a_look(self):
        policy = reader()
        policy.next(projected(1, region("num", "47", 295, 424, 42)))
        action = policy.next(projected(2, region("open", "open", 16, 448, 68.375), fixation_x=46.875))
        self.assertEqual(action["type"], "look")
        self.assertEqual(action["point_css_px"], dict(x=53.5, y=458))
        self.assertEqual(policy.answer_items(), [])

    def test_scene_change_discards_the_pending_count(self):
        for action, status in (("look", "stale"), ("pointer", "applied"), ("scroll", "applied")):
            with self.subTest(action=action, status=status):
                policy = reader()
                policy.next(projected(1, region("num", "47", 295, 424, 42)))
                policy.accept(dict(type=action), dict(status=status))
                self.assertEqual(policy.remember(), [])
                policy.next(projected(2, region("words", "open slots", 16, 448, 85)))
                self.assertEqual(policy.answer_items(), [])
