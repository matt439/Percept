import unittest

from percept.auradream_caption_report import caption_decision


class GalleryCaptionDecisionTest(unittest.TestCase):
    def pairs(self, first, second):
        pairs = []
        for order, result in (("gallery-captions", first), ("gallery-captions-reversed", second)):
            for profile, (native, below) in (("reference", result), ("full", (False, False))):
                pair = {"scenario": order, "profile": profile,
                        "outcome": "unchanged" if native == below else "gained" if below else "lost",
                        "baseline": {"verified_success": native, "first_read_step": 2 if native else None},
                        "candidate_run": {"verified_success": below, "first_read_step": 3 if below else None}}
                pairs.append((len(pairs) + 1, pair))
        return pairs

    def test_gain_without_selective_restoration_in_reverse_order_is_insufficient(self):
        result = caption_decision(self.pairs((False, True), (False, False)))
        self.assertIn("choice remains open", result)
        self.assertIn('href="#pair-1-candidate-3"', result)

    def test_gain_with_other_order_verified_and_all_conditions_present_can_choose(self):
        pairs = self.pairs((False, True), (True, True))
        self.assertIn("Put the captions below", caption_decision(pairs))
        self.assertIn("needs qualified", caption_decision(pairs[:-1]))

    def test_opposing_gains_preserve_the_tradeoff(self):
        self.assertIn("Each caption layout loses", caption_decision(self.pairs((False, True), (True, False))))
