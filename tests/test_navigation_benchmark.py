import unittest

from percept.navigation_benchmark import NavigationScene, native_delivery, passive_reading_check


class NavigationEvidenceTests(unittest.TestCase):
    def test_wrong_or_untrusted_key_does_not_prove_delivery(self):
        record = dict(operation="key", requested={"chord": "Shift+Tab"}, dispatched=True,
                      events=[dict(type="keydown", key="Tab", shift=False, trusted=True)])
        self.assertFalse(native_delivery(record))
        record["events"][0]["shift"] = True
        self.assertTrue(native_delivery(record))
        record["events"][0]["trusted"] = False
        self.assertFalse(native_delivery(record))

    def test_new_focus_cannot_reintroduce_a_previously_read_label(self):
        def step(chunks, action):
            return dict(view=dict(observed_regions=[dict(bounds_css_px={"x": 10}, observed_text_chunks=chunks)]),
                        action=dict(type=action), receipt=dict(status="applied"))

        trace = [step([], "look"), step(["Undo"], "key"), step(["Undo"], "stop")]
        self.assertFalse(passive_reading_check(trace))
        trace[-1] = step([], "stop")
        self.assertTrue(passive_reading_check(trace))

    def test_only_browser_restoration_and_closure_prove_recovery(self):
        adapter = object.__new__(NavigationScene)
        adapter.key_chords = ("Tab", "Enter", "Escape")
        initial = dict(dialog_open=False, edit_value="temporary", original_value="saved edit",
                       undo_count=0, focus=None)
        adapter.history = [dict(state=initial, events=[])]
        claimed = {"report_status": "complete"}
        self.assertFalse(adapter.evaluate(claimed)["verified_success"])
        for button in ("recovery", "review", "undo"):
            adapter.history.append(dict(state=dict(initial, dialog_open=button != "recovery"),
                                        events=[dict(type="click", target=button, trusted=True)]))
        adapter.history.append(dict(state=dict(initial, dialog_open=False, focus="review", undo_count=1),
                                    events=[]))
        self.assertFalse(adapter.evaluate(claimed)["verified_success"])
        adapter.state["edit_value"] = "saved edit"
        self.assertTrue(adapter.evaluate(None)["verified_success"])


if __name__ == "__main__":
    unittest.main()
