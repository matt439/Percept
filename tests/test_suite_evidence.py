import unittest

from percept.suite_evidence import commander_entry_evidence, commander_evidence, csv_evidence, undo_evidence


def region(label, *, y=240, affordance="button_like"):
    return dict(ref="ref-00000001", bounds_css_px=dict(x=24, y=y, width=128, height=40),
                appearance=dict(luminance="mid", contrast="unknown", hue="ambiguous", prominence="medium"),
                geometry_quality="rounded", reading_availability="readable_now",
                perceived_affordance=affordance, observed_text_chunks=[label],
                pointer_permission="none" if affordance == "text_block" else "click_and_hover",
                can_type_if_focused=affordance == "text_field_like", visible_cues=[])


class Trace:
    def __init__(self):
        self.steps = []
        self.looks = 0

    def add(self, action_type, observed=None, **fields):
        index = len(self.steps) + 1
        view_id = f"view-{index:08x}"
        action_id = f"action-{index:08x}"
        view = dict(kind="view", schema_version="0.1", channel="visual", view_id=view_id,
                    observed_regions=[observed] if observed else [], peripheral_cues=[], allowed_key_chords=[],
                    geometry_grid_css_px=4, viewport_css_px=dict(width=393, height=852), focus_ref=None,
                    fixation_css_px=dict(x=100, y=260),
                    budgets=dict(looks_remaining=40 - self.looks, actions_remaining=61 - index,
                                 read_words_remaining=12, memory_items_remaining=8))
        action = dict(kind="action", schema_version="0.1", action_id=action_id, view_id=view_id,
                      type=action_type, **fields)
        if action_type == "look":
            action.update(point_css_px=view["fixation_css_px"], dwell_ms=250)
        if action_type == "pointer":
            action.update(operation="click", perceived_ref=observed["ref"],
                          point_css_px=dict(x=80, y=observed["bounds_css_px"]["y"] + 20))
        if action_type == "stop":
            action.update(report_status="complete", summary="Finished", evidence=[])
            action.setdefault("answer_items", [])
        receipt = dict(kind="action_result", schema_version="0.1", evidence_refs=[], status="applied",
                       feedback_code="accepted", action_id=action_id, view_id=view_id,
                       new_view_id=f"view-{index+1:08x}")
        self.steps.append(dict(view=view, action=action, receipt=receipt))
        self.looks += action_type == "look"
        if observed:
            return dict(view_id=view_id, ref=observed["ref"])

    def report(self, **metrics):
        return dict(trace=self.steps, metrics=dict(looks=self.looks, actions=len(self.steps), **metrics))


class SuiteEvidenceTest(unittest.TestCase):
    def test_opportunity_comes_from_the_independent_workflow_check(self):
        for extract, key in ((undo_evidence, "applied"), (csv_evidence, "guidance_opportunity"),
                             (commander_evidence, "search_opportunity")):
            with self.subTest(key=key):
                for value in (True, False):
                    result = extract({"trace": []}, {key: value}, {})
                    self.assertIs(result["treatment_reached"], value)
                self.assertIsNone(extract({"trace": []}, {}, {})["treatment_reached"])

    def test_undo_read_requires_apply_and_the_measured_recovery_control(self):
        trace = Trace()
        apply = region("Use this draft", y=600)
        undo = region("Undo", y=300)
        trace.add("look", undo)
        trace.add("pointer", apply)
        trace.add("look", region("Undo", y=120))
        trace.add("stop", undo)
        summary = dict(undo_treatment=dict(after=undo["bounds_css_px"]))
        oracle = dict(applied=True, restored=False)
        result = undo_evidence(trace.report(), oracle, summary)
        self.assertEqual((4, 2), (result["first_read_step"], result["first_read_looks"]))

        self.assertIsNone(undo_evidence(trace.report(), dict(applied=False), summary)["first_read_step"])
        trace.steps[1]["receipt"]["status"] = "no_effect"
        self.assertIsNone(undo_evidence(trace.report(), oracle, summary)["first_read_step"])
        trace.steps[1]["receipt"].update(status="applied", action_id="action-99999999")
        self.assertIsNone(undo_evidence(trace.report(), oracle, summary)["first_read_step"])

    def test_csv_first_read_precedes_the_template_citation_at_stop(self):
        trace = Trace()
        trace.add("look", region("blank collection", affordance="text_block"))
        collection = trace.add("look", region("collection"))
        blank = trace.add("look", region("blank"))
        later = trace.add("look", region("Download blank collection CSV"))
        trace.add("stop", answer_items=[dict(question_key="blank_template", value=True, evidence=[later])])
        report = trace.report(target_read_evidence=[collection, blank], looks_before_target_read=2)
        oracle = dict(template_observation_supported=True, template_visible=True)
        result = csv_evidence(report, oracle, {})
        self.assertEqual((3, 2), (result["first_read_step"], result["first_read_looks"]))
        self.assertIn([4], [m["steps"] for m in result["milestones"] if m["verified"]])
        self.assertIsNone(csv_evidence(trace.report(), oracle, {})["first_read_step"])

        trace.steps[-1]["action"].update(report_status="confused", answer_items=[])
        result = csv_evidence(report, dict(template_observation_supported=False), {})
        self.assertEqual((3, 2), (result["first_read_step"], result["first_read_looks"]))

    def test_csv_first_read_accepts_clipped_label_and_rejects_unmatched_refs_words_and_counts(self):
        trace = Trace()
        blank = trace.add("look", region("blank"))
        collection = trace.add("look", region("collection"))
        unrelated = trace.add("look", region("Import"))
        read_only = trace.add("stop", region("collection", affordance="text_block"))
        clipped = trace.report(target_read_evidence=[blank, read_only], looks_before_target_read=3)
        self.assertEqual(4, csv_evidence(clipped, {}, {})["first_read_step"])
        for refs, count in (([blank, dict(collection, ref="ref-99999999")], 1),
                            ([blank, unrelated], 2),
                            ([blank, collection], 0)):
            with self.subTest(refs=refs, count=count):
                report = trace.report(target_read_evidence=refs, looks_before_target_read=count)
                result = csv_evidence(report, dict(guidance_opportunity=True), {})
                self.assertIsNone(result["first_read_step"])
                self.assertIsNone(result["first_read_looks"])

    def test_commander_read_requires_the_search_field_before_typing(self):
        trace = Trace()
        trace.add("look", region("Find a commander by name"))
        trace.add("look", region("commander roster", affordance="text_field_like"))
        trace.add("pointer", region("commander by name", affordance="text_field_like"))
        result = commander_evidence(trace.report(), dict(submitted_matching_search=False), {})
        self.assertEqual((3, 2), (result["first_read_step"], result["first_read_looks"]))
        trace.add("type_text", region("Marwyn", affordance="text_field_like"), text="Marwyn")
        result = commander_evidence(trace.report(), dict(submitted_matching_search=True), {})
        self.assertEqual((3, 2), (result["first_read_step"], result["first_read_looks"]))

        trace.steps[2]["view"]["observed_regions"] = []
        trace.add("stop", region("Find a commander by name", affordance="text_field_like"))
        self.assertIsNone(commander_evidence(trace.report(), dict(submitted_matching_search=True), {})["first_read_step"])

    def test_entry_read_and_options_citation_use_the_measured_button(self):
        trace = Trace()
        build = region("Build from my cards", y=240)
        trace.add("look", region("Build from my cards", y=320))
        trace.add("pointer", build)
        trace.add("pointer", region("Find commanders"))
        trace.add("stop")
        summary = dict(treatment=dict(after=build["bounds_css_px"]), milestones=dict(empty_editor_verified=True))
        oracle = dict(build_options_opened=True, search_opportunity=True)
        result = commander_entry_evidence(trace.report(), oracle, summary)
        self.assertEqual((2, 1, True), (result["first_read_step"], result["first_read_looks"], result["treatment_reached"]))
        self.assertEqual([[2], [2], [3]], [item["steps"] for item in result["milestones"][:3]])
        trace.steps[1]["receipt"]["status"] = "no_effect"
        result = commander_entry_evidence(trace.report(), dict(build_options_opened=False, search_opportunity=False), summary)
        self.assertEqual([True, False, False], [item["verified"] for item in result["milestones"][:3]])
