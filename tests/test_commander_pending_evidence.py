import unittest

from percept.commander_pending import recommendation
from percept.commander_pending_evidence import PENDING, SHEET, response_order
from percept.commander_pending_policy import TARGETS
from percept.pending_schedules import SCHEDULES


class PendingDecisionTests(unittest.TestCase):
    def test_miss_does_not_establish_a_wrong_selection(self):
        pairs = {"delayed-reference": {"keep-clickable": True, "clear": True}}
        for verdict in ("missed", "requested"):
            decision = recommendation(pairs, {"keep-clickable": verdict, "clear": "requested"}, True)
            self.assertNotIn("previous card", decision)
        verified = recommendation(pairs, {"keep-clickable": "previous", "clear": "requested"}, True)
        self.assertIn("Clear cached rows", verified)

    def test_partial_and_missing_named_paths_limit_advice(self):
        probes = {"keep-clickable": "previous", "clear": "requested"}
        pairs = {"held-back": {"keep-clickable": False, "clear": False}}
        self.assertIn("Neither layout", recommendation(pairs, probes, True))
        pairs["ordinary"] = {"keep-clickable": True, "clear": True}
        self.assertIn("remained incomplete for held-back", recommendation(pairs, probes, True))
        self.assertIn("inconclusive", recommendation(pairs, probes, False))

    def test_late_response_may_not_overwrite_a_newer_row(self):
        first, second = "Azami", "Marwyn"
        result = [TARGETS[second]]
        deliveries = [dict(query=q, at_ms=t, matches=[TARGETS[q]], visible_after=result, heading_after=SHEET)
                      for q, t in ((second, 100), (first, 200))]
        checkpoints = [dict(at_ms=t, field=second, pending=t < 100, status=PENDING if t < 100 else "",
                            heading=SHEET, rows=[] if t < 100 else result, clickable=[] if t < 100 else result)
                       for t in (0, 1, 100, 200)]
        record = dict(inputs=[{"before": first, "after": second}], deliveries=deliveries, checkpoints=checkpoints)
        response_order(record, first, second, SCHEDULES["out-of-order"], "clear", proof=True)
        deliveries[-1]["visible_after"] = [TARGETS[first]]
        with self.assertRaisesRegex(ValueError, "superseded response"):
            response_order(record, first, second, SCHEDULES["out-of-order"], "clear", proof=True)


if __name__ == "__main__":
    unittest.main()
