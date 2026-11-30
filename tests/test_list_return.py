from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.list_return import (
    FIRST, SECOND, ListBrowser, _choice, _delivered, _paid_after_close, _return_valid, compare,
)


class ListReturnEvidenceTests(unittest.TestCase):
    def test_only_paid_looks_after_close_and_before_reading_count(self):
        def step(action, status="applied"):
            return dict(action=dict(type=action), receipt=dict(status=status))

        trace = [step("look"), step("pointer"), step("scroll"), step("look", "rejected"),
                 step("look"), step("pointer")]
        self.assertEqual(_paid_after_close(trace, 2, 6), 1)
        self.assertEqual(_paid_after_close(trace, 2, 3), 0)
        self.assertIsNone(_paid_after_close(trace, None, 3))
        self.assertIsNone(_paid_after_close(trace, 2, None))

    def test_top_offset_must_move_the_same_rows_inside_the_same_scroller(self):
        box = dict(x=12, y=100, width=40, height=18)
        previous = dict(scroll_top=18, scroller_box=dict(x=10, y=96, width=54, height=42),
                        order=[FIRST, SECOND], row_boxes={FIRST: box, SECOND: dict(box, y=120)})
        close = dict(previous, detail=None, close_count=1, open_history=[FIRST])
        self.assertTrue(_return_valid(previous, close, "previous"))
        self.assertFalse(_return_valid(previous, close, "top"))
        close["scroll_top"] = 0
        self.assertFalse(_return_valid(previous, close, "top"))
        close["row_boxes"] = {FIRST: dict(box, y=118), SECOND: dict(box, y=138)}
        self.assertTrue(_return_valid(previous, close, "top"))
        close["order"] = [SECOND, FIRST]
        self.assertFalse(_return_valid(previous, close, "top"))

    def test_wrong_item_and_false_report_fail_independent_evaluation(self):
        adapter = object.__new__(ListBrowser)
        state = dict(open_history=[FIRST, "Lighthouses"], detail="Lighthouses", close_count=1)
        adapter.records = [dict(state=state)]
        self.assertFalse(adapter.evaluate(dict(report_status="complete"))["verified_success"])
        state.update(open_history=[FIRST, SECOND], detail=SECOND)
        self.assertTrue(adapter.evaluate(None)["verified_success"])
        state["close_count"] = 0
        self.assertFalse(adapter.evaluate(dict(report_status="complete"))["verified_success"])

    def test_cost_ranks_only_verified_successes(self):
        rows = {layout: dict(independent_success=False, looks_to_select_after_close=None)
                for layout in ("previous", "top")}
        self.assertEqual(_choice(rows), "unmet")
        rows["top"].update(independent_success=True, looks_to_select_after_close=3)
        self.assertEqual(_choice(rows), "top")
        rows["previous"].update(independent_success=True, looks_to_select_after_close=3)
        self.assertEqual(_choice(rows), "tie")
        rows["previous"]["looks_to_select_after_close"] = 2
        self.assertEqual(_choice(rows), "previous")

    def test_wheel_delivery_requires_native_amount_and_viewport_point(self):
        event = dict(trusted=True, type="wheel", x=20, y=40, dy=128)
        row = dict(dispatched=True, operation="wheel", requested=dict(x=20, y=40, dy=128), events=[event])
        self.assertTrue(_delivered(row))
        for changes in (dict(trusted=False), dict(x=25), dict(dy=-128)):
            self.assertFalse(_delivered(dict(row, events=[dict(event, **changes)])))

    def test_output_inside_dependency_checkout_is_rejected_before_launch(self):
        with TemporaryDirectory() as tmp:
            checkout = Path(tmp)
            with self.assertRaisesRegex(ValueError, "outside the DeckLab"):
                compare(checkout, checkout / "evidence")
            self.assertFalse((checkout / "evidence").exists())
