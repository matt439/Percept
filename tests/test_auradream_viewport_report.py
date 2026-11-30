import unittest

from percept.auradream_viewport_report import viewport_decisions


def cell(width, number, rendering, native, moved, *, qualified=True):
    def run(looks):
        return dict(verified_success=looks is not None, first_read_step=None if looks is None else looks + 1,
                    first_read_looks=looks)
    outcome = "unchanged"
    if (native is None) != (moved is None):
        outcome = "lost" if moved is None else "gained"
    return width, number, dict(rendering=rendering, baseline=run(native), candidate_run=run(moved),
                               comparable=qualified, outcome=outcome if qualified else "inconclusive",
                               observed_look_delta=moved - native if qualified and None not in (native, moved) else None)


class ViewportDecisionTests(unittest.TestCase):
    def test_width_reversal_is_linked_and_compared_at_fixed_text(self):
        page = viewport_decisions([cell(960, 1, "default", 11, 14), cell(960, 2, "enlarged", 12, 15),
                                   cell(640, 3, "default", 16, 14), cell(640, 4, "enlarged", 17, 15)])
        self.assertIn("Which takes fewer looks depends on the rendering", page)
        self.assertIn("At default text, 960 to 640 px · Upper-left minus native changed from +3 to -2", page)
        self.assertIn("At 640 px, default to 125% text · Upper-left minus native stayed at -2", page)
        self.assertIn('href="#pair-3-baseline-17"', page)
        self.assertIn('href="#pair-3-candidate-15"', page)

    def test_verified_recovery_takes_priority_over_faster_reading_and_unqualified_cells(self):
        page = viewport_decisions([cell(960, 1, "default", 14, 11), cell(640, 2, "default", 15, None),
                                   cell(640, 3, "enlarged", None, 1, qualified=False)])
        self.assertIn("Keep native Restore to preserve recovery", page)
        self.assertIn("Only native restored the image", page)
        self.assertIn("Missed · no verified reading", page)
        self.assertIn("Unqualified renderings leave the choice open", page)
        self.assertNotIn("Upper-left minus native changed", page)
