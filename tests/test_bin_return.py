import unittest

from percept.bin_return import _decision, _first_read, checked_offsets, decide, plan, trial_name
from percept.bin_return_seed import ORDERS


class BinReturnComparisonTests(unittest.TestCase):
    def test_both_orders_are_paired_and_repeated_from_fresh_fixtures(self):
        cases = plan()
        self.assertEqual(len(set(map(trial_name, cases))), 14)
        for order, seeds in ORDERS.items():
            self.assertEqual(set(seeds), set(range(1, 19)))
            self.assertEqual(seeds.index(1), 8)
            for profile in ("full", "reference"):
                self.assertEqual({c["layout"] for c in cases if c["order"] == order and
                                  c["profile"] == profile and not c["repeat"]}, {"top", "previous"})
            self.assertEqual([c["layout"] for c in cases if c["order"] == order and c["repeat"]], ["previous"])
        self.assertGreater(ORDERS["farther"].index(2), ORDERS["fixed"].index(2))

    def test_priority_and_incomplete_reading(self):
        missed = {"recovered": False, "looks_after_close": None}
        recovered = {"recovered": True, "looks_after_close": 7}
        self.assertEqual(_decision(missed, recovered), {
            "choice":"top", "previous_looks":None, "top_looks":7, "top_minus_previous_looks":None})
        self.assertEqual(decide(missed, missed), "neither completed")
        self.assertEqual(decide(recovered, dict(recovered, looks_after_close=8)), "previous")
        self.assertEqual(decide(recovered, recovered), "tie")

    def test_post_close_reading_requires_a_current_thumbnail(self):
        def step(permission, words):
            return {"view":{"observed_regions":[{"pointer_permission":permission, "observed_text_chunks":words}]}}
        steps = [step("click_and_hover", ["Lighthouse"]), step("none", ["Lighthouse"]),
                 step("click_and_hover", []), step("click_and_hover", ["Lighthouse"])]
        self.assertEqual(_first_read(steps, 1, "Lighthouse"), 4)
        self.assertIsNone(_first_read(steps[:3], 1, "Lighthouse"))

    def test_return_offset_requires_matching_native_close_event(self):
        offsets = dict(start=859, maximum=1430, before_close=859, after_close=0)
        record = dict(geometry=dict(start=859, maximum=1430), offsets=offsets, clicks=[
            dict(recipient=dict(role="image"), offset=859),
            dict(recipient=dict(role="close"), offset=859, offset_after=0, opened_id=None)])
        self.assertEqual(checked_offsets(record, "top"), offsets)
        with self.assertRaisesRegex(ValueError, "Recorded return offsets"):
            checked_offsets(dict(record, offsets=dict(offsets, after_close=-42)), "top")
        with self.assertRaisesRegex(ValueError, "input witnesses"):
            checked_offsets(record, "previous")
        with self.assertRaisesRegex(ValueError, "Recorded return offsets"):
            checked_offsets(dict(record, clicks=[]), "top")
