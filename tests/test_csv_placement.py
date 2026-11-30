import unittest
from unittest.mock import patch

from percept.browser_policy import CsvPolicy, LiveBrowser


class CsvPlacementTest(unittest.TestCase):
    def test_first_template_acquisition_precedes_stop_and_requires_a_genuine_adjacent_pair(self):
        with patch("percept.browser_policy.exchange", return_value=dict(
                width=393, height=900, csv_template_sources=[41])):
            adapter = LiveBrowser("csv-guidance")
        read = adapter.observe_target_reading
        self.assertIsNone(read("v1", "r1", [(1, 10, 1, "blank"), (1, 10, 2, "collection")]))
        self.assertIsNone(read("v2", "r2", [(1, 41, 1, "blank"), (1, 41, 4, "collection")]))
        self.assertIsNone(read("v3", "r3", [(2, 41, 2, "collection")]))
        self.assertEqual([{"view_id":"v3", "ref":"r3"}, {"view_id":"v4", "ref":"r4"}],
                         read("v4", "r4", [(2, 41, 1, "blank")]))

    def view(self, *regions):
        return dict(view_id="view-00000001", viewport_css_px=dict(width=393, height=900),
                    budgets=dict(actions_remaining=20, looks_remaining=12), peripheral_cues=[],
                    fixation_css_px=dict(x=196, y=450),
                    observed_regions=[dict(ref=f"ref-{i:08x}",
                                           bounds_css_px=dict(x=16, y=i * 48, width=180, height=32),
                                           observed_text_chunks=[words],
                                           perceived_affordance="button_like" if button else "text_block",
                                           pointer_permission="click_and_hover" if button else "none")
                                      for i, (words, button) in enumerate(regions, start=1)])

    def test_policy_can_finish_at_the_point_of_entry_without_clicking_disclosure(self):
        policy = CsvPolicy()
        policy.stage = 2  # The import sheet just opened.
        action = policy.next(self.view(("Where to export, or start a CSV", True),
                                       ("set code, collector number", False),
                                       ("Download blank collection CSV", True)))
        self.assertEqual("complete", action["report_status"])
        self.assertEqual({"set_code", "collector_number", "blank_template"},
                         {item["question_key"] for item in action["answer_items"]})

    def test_same_policy_opens_disclosure_when_guidance_is_hidden(self):
        policy = CsvPolicy()
        policy.stage = 2
        action = policy.next(self.view(("set and number", False),
                                       ("Where to export, or start a CSV", True)))
        self.assertEqual("pointer", action["type"])
        self.assertEqual("ref-00000002", action["perceived_ref"])
        policy.accept(action, {"status":"applied"})
        self.assertEqual([], policy.remember())

    def test_stop_keeps_current_and_retained_answers_after_an_evidence_ref_is_evicted(self):
        policy = CsvPolicy()
        policy.stage = len(policy.stages)
        view = self.view(("set code", False))
        current = dict(view_id=view["view_id"], ref="ref-00000001")
        retained = dict(view_id="view-00000002", ref="ref-00000008")
        evicted = dict(view_id="view-00000003", ref="ref-00000009")
        policy.proofs.update(set_code=[current], blank_template=[retained],
                             collector_number=[retained, evicted])
        action = policy.next_with_context(view, [dict(retained, text=["blank collection"])])
        self.assertEqual(("stop", "confused"), (action["type"], action["report_status"]))
        self.assertEqual({"set_code":[current], "blank_template":[retained]},
                         {item["question_key"]:item["evidence"] for item in action["answer_items"]})
        self.assertEqual([], policy.remember())


if __name__ == "__main__":
    unittest.main()
