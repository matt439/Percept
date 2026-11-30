import json
import math
import unittest

from percept.contrast_benchmark import LOOK, read_status, trial_checks
from percept.core import Episode
from percept.demo import BASELINE, load_persona
from percept.reading_benchmark import ReadingScene


def status_capture(ratio):
    return dict(width=640, height=400, controls=[], text=[dict(
        source_node=12345, font_css_px=16, fg="private-foreground", resolved_contrast=ratio,
        words=[dict(text=word, source_index=i, box=dict(x=256 + 38*i, y=188, width=30, height=18))
               for i, word in enumerate(("98", "open", "slots"))])])


class ContrastProjectionTest(unittest.TestCase):
    def test_declared_threshold_and_unknown_policy(self):
        for ratio, unknown, should_read, category in (
            (3, "suppress_text", True, "medium"),
            (math.nextafter(3, 0), "allow_with_uncertainty", False, "low"),
            (None, "allow_with_uncertainty", True, "unknown"),
            (None, "suppress_text", False, "unknown"),
        ):
            with self.subTest(ratio=ratio, unknown=unknown):
                row, trace = read_status(status_capture(ratio), threshold=3, unknown_policy=unknown)
                checks = trial_checks(row, trace, should_read=should_read, category=category)
                self.assertTrue(all(checks.values()), checks)
                public = json.dumps(trace)
                for private in ("private-foreground", "resolved_contrast", "12345", "source_node", "source_index"):
                    self.assertNotIn(private, public)

    def test_control_does_not_bridge_unreadable_words(self):
        capture = status_capture(7)
        original = capture["text"][0]
        capture["text"] = [dict(original, words=[word], resolved_contrast=ratio)
                           for word, ratio in zip(original["words"], [7, 2, 7])]
        capture["controls"] = [dict(bounds=dict(x=240, y=180, width=160, height=50), disabled=False)]
        episode = Episode(ReadingScene(capture), load_persona(BASELINE))
        receipt = episode.apply(dict(schema_version="0.1", kind="action", type="look", action_id="action-00000001",
                                     view_id=episode.view["view_id"], point_css_px=dict(x=LOOK[0], y=LOOK[1]),
                                     dwell_ms=250))
        self.assertEqual("applied", receipt["status"])
        region, = episode.view["observed_regions"]
        self.assertEqual(["98", "slots"], region["observed_text_chunks"])
        self.assertEqual("high", region["appearance"]["contrast"])
        self.assertEqual("click_and_hover", region["pointer_permission"])

    def test_full_structured_control_retains_immediate_reading(self):
        episode = Episode(ReadingScene(status_capture(2)), load_persona(BASELINE), full_view=True)
        region, = episode.view["observed_regions"]
        self.assertEqual(["98 open slots"], region["observed_text_chunks"])
        self.assertEqual("low", region["appearance"]["contrast"])
        self.assertEqual(0, episode.private_metrics["looks"])
