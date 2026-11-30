from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from percept import browser_policy
from percept.browser_policy import DraftPolicy
from percept.draft_line_reader import LineFollowingDraftPolicy


STAGES = ("read", "Use this draft", "Undo")


def reading(step, label, x=100, y=125, *, button=False):
    return dict(
        view_id=f"view-{step:08x}", fixation_css_px=dict(x=x + 30, y=y + 10),
        viewport_css_px=dict(width=500, height=700), geometry_grid_css_px=4,
        budgets=dict(looks_remaining=30, actions_remaining=60), peripheral_cues=[],
        observed_regions=[dict(
            ref=f"ref-{step:08x}", bounds_css_px=dict(x=x, y=y, width=60, height=20),
            perceived_affordance="button_like" if button else "text_block",
            pointer_permission="click_and_hover" if button else "none",
            observed_text_chunks=[label], reading_availability="look_again",
        )],
    )


class LineReaderTests(unittest.TestCase):
    def test_explicit_reader_attests_the_dispatched_object(self):
        for implementation in (LineFollowingDraftPolicy, DraftPolicy):
            with self.subTest(implementation=implementation.__name__):
                stream = StringIO()
                with (patch.object(browser_policy.os, "environ", {"PERCEPT_DRAFT_READER": "follow-line"}),
                      patch("sys.argv", ["broker", "reference", "undo-routes"]),
                      patch("percept.draft_line_reader.LineFollowingDraftPolicy", implementation),
                      patch.object(browser_policy, "LiveBrowser"),
                      patch.object(browser_policy, "run", return_value={}) as run,
                      redirect_stdout(stream)):
                    browser_policy.main()
                self.assertIs(type(run.call_args.kwargs["policy"]), implementation)
                self.assertEqual(implementation.draft_reader, json.loads(stream.getvalue())["result"]["draft_reader"])

    def test_number_suggests_a_paid_look_but_never_submits_an_answer(self):
        reader = LineFollowingDraftPolicy(STAGES, "slots", "")
        number = reading(1, "status 57")
        action = reader.next(number)
        self.assertEqual("look", action["type"])
        self.assertGreater(action["point_css_px"]["x"], number["fixation_css_px"]["x"])
        self.assertEqual([], reader.answer_items())

        # The original same-line reader requires a shared word across readings.
        reader.next(reading(2, "57 open"))
        reader.next(reading(3, "slots", x=165))
        self.assertEqual([], reader.answer_items())

    def test_earlier_partial_label_can_only_guide_a_look(self):
        reader = LineFollowingDraftPolicy(STAGES, "slots", "")
        reader.next(reading(1, "this", x=250, y=500, button=True))
        status = reading(2, "57 open slots")
        action = reader.next(status)
        self.assertEqual("look", action["type"])
        self.assertEqual(510, action["point_css_px"]["y"])
        self.assertLessEqual(abs(action["point_css_px"]["x"] - 280), 30)
        self.assertEqual(57, reader.answer_items()[0]["value"])

        fresh = reading(3, "this draft", x=260, y=500, button=True)
        action = reader.next(fresh)
        self.assertEqual("pointer", action["type"])
        self.assertEqual(fresh["observed_regions"][0]["ref"], action["perceived_ref"])
        reader.accept(action, dict(status="applied"))
        self.assertIsNone(reader.next_button)
        self.assertEqual(2, reader.stage)

    def test_ambiguous_partial_buttons_and_scene_changes_retire_location(self):
        reader = LineFollowingDraftPolicy(STAGES, "slots", "")
        reader.next(reading(1, "this", button=True))
        reader.next(reading(2, "this", x=300, button=True))
        self.assertIsNone(reader.next_button)
        reader.next(reading(3, "this", button=True))
        self.assertIsNone(reader.next_button)
        reader.next(reading(4, "this draft", button=True))
        self.assertIsNotNone(reader.next_button)
        reader.accept(dict(type="pointer"), dict(status="stale"))
        self.assertIsNone(reader.next_button)
        self.assertEqual(0, reader.next_button_words)

    def test_recovery_scan_uses_the_selected_existing_strategy(self):
        for search in ("coverage", "top-to-bottom"):
            original, opt_in = [cls(STAGES, "slots", "", scan_strategy=search)
                                for cls in (DraftPolicy, LineFollowingDraftPolicy)]
            view = reading(7, "unrelated", button=True)
            for policy in (original, opt_in):
                policy.stage = 1
                policy.accept(dict(type="pointer"), dict(status="applied"))
            self.assertEqual(original.next(view), opt_in.next(view))
