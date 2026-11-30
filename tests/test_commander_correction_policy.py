import unittest

from percept.commander_correction_evidence import correction_evidence
from percept.commander_correction_policy import CommanderCorrectionPolicy


GUIDE = dict(x=120, y=300, width=80, height=20)
EMPTY = dict(x=100, y=340, width=200, height=24)
FIELD = dict(x=100, y=250, width=160, height=36)
CANDIDATE = dict(x=100, y=360, width=150, height=30)


def region(ref, role, box, text=None):
    return dict(ref=ref, bounds_css_px=box, perceived_affordance=role,
                pointer_permission="none" if role == "text_block" else "click_and_hover",
                visible_cues=[], can_type_if_focused=role == "text_field_like",
                observed_text_chunks=[text] if text else None)


def view(index, *, no_match=False, guidance=False, guide_box=GUIDE, focus=False, result=None):
    items = []
    if focus:
        items.append({**region("field", "text_field_like", FIELD), "visible_cues": ["focus_ring"]})
    if no_match:
        items.append(region("no-match", "text_block", EMPTY, "No available commander"))
    if guidance:
        items.append(region("guide", "text_block", guide_box, "Try Marwyn"))
    if result:
        items.append(region("candidate", "button_like", CANDIDATE, result))
    return dict(view_id=f"view-{index:08x}", observed_regions=items, focus_ref="field" if focus else None,
                allowed_key_chords=["Control+A"] if focus else [], peripheral_cues=[], geometry_grid_css_px=4,
                budgets=dict(looks_remaining=40, actions_remaining=60), fixation_css_px=dict(x=200, y=320),
                viewport_css_px=dict(width=400, height=640))


def step(index, frame, kind, status="applied", **fields):
    action = dict(type=kind, view_id=frame["view_id"], action_id=f"action-{index:08x}", **fields)
    receipt = dict(action_id=action["action_id"], view_id=frame["view_id"],
                   status=status, new_view_id=f"view-{index+1:08x}" if kind != "stop" else None)
    return dict(view=frame, action=action, receipt=receipt)


def witness():
    editor = dict(title="Untitled", lists={"Commander": [], "Main": []}, saving=False, dialog_open=False)
    return dict(start=dict(focused=True, empty_response=True, result_count=0, typo="Marwym",
                           message="No available commander matches “Marwym”."),
                editor=dict(before=editor, after={**editor, "dialog_open": True}, unsaved_route=True),
                selections=[], inputs=[dict(before="", after="Marwym", trusted=True)],
                clicks=[], requests=[dict(operation="search", query="Marwym", matches=[])],
                heading="Commanders we could build", detail=None)


def evidence(steps, native=None, **updates):
    evaluation = dict(initial_no_match=True, editor_unsaved=True, corrected_query=False, selected_commander=False,
                      repeated_mistype=False, verified_success=False)
    evaluation.update(updates)
    native = native or witness()
    return correction_evidence({"trace": steps}, evaluation,
                               {"treatment": {"after": GUIDE, "no_match_box": EMPTY},
                                "correction": {**native, "evaluation": evaluation}})


class CorrectionPolicyTests(unittest.TestCase):
    def test_policy_needs_projected_cue_and_visible_focus_before_replacing(self):
        policy = CommanderCorrectionPolicy()
        self.assertEqual("look", policy.next(view(1, no_match=True, focus=True))["type"])
        self.assertEqual("look", policy.next(view(2, guidance=True))["type"])
        select = policy.next(view(3, focus=True))
        self.assertEqual(("key", "Control+A"), (select["type"], select["chord"]))
        policy.accept(select, {"status": "applied"})
        edit = policy.next(view(4, focus=True))
        self.assertEqual(("type_text", "Marwyn"), (edit["type"], edit["text"]))
        policy.accept(edit, {"status": "applied"})
        self.assertEqual("look", policy.next(view(5, result="Marwyn, the Impostor"))["type"])
        candidate = policy.next(view(6, result="Marwyn, the Nurturer"))
        self.assertEqual(("pointer", "candidate"), (candidate["type"], candidate["perceived_ref"]))
        policy.accept(candidate, {"status": "applied"})
        self.assertEqual("complete", policy.next(view(7))["report_status"])

    def test_disappearing_focus_after_selection_cannot_receive_text(self):
        policy = CommanderCorrectionPolicy()
        select = policy.next(view(1, no_match=True, guidance=True, focus=True))
        policy.accept(select, {"status": "applied"})
        self.assertEqual("look", policy.next(view(2))["type"])
        self.assertEqual("key", policy.next(view(3, focus=True))["type"])

    def test_unread_target_and_matching_text_elsewhere_both_cite_the_last_search(self):
        for appeared in (False, True):
            records = [step(1, view(1, no_match=True, guidance=appeared, guide_box=EMPTY), "stop")]
            measured = evidence(records)
            self.assertIsNone(measured["first_read_step"])
            self.assertIsNone(measured["first_read_looks"])
            milestone = measured["milestones"][-1]
            self.assertEqual("Search stopped before reading the correction cue", milestone["label"])
            self.assertEqual([1], milestone["steps"])

    def test_rewriting_identical_query_can_be_witnessed_even_when_value_does_not_change(self):
        native = witness()
        native["selections"] = [dict(trusted=True, focused=True, ctrl=True, meta=False, key="a")]
        native["inputs"].append(dict(trusted=True, focused=True, before="Marwym", after="Marwym", text="Marwym",
                                     start=0, end=6, type="insertText"))
        for seen in (True, False):
            records = [step(1, view(1, no_match=True, guidance=seen, focus=True), "key", chord="Control+A"),
                       step(2, view(2, focus=True), "type_text", "no_effect", text="Marwym"),
                       step(3, view(3), "stop")]
            measured = evidence(records, native, repeated_mistype=True)
            label = "Original query repeated " + ("after" if seen else "before") + " reading the cue"
            self.assertEqual(label, measured["milestones"][-1]["label"])
            self.assertEqual([2], measured["milestones"][-1]["steps"])
        native["inputs"][-1]["end"] = 3
        with self.assertRaises(ValueError):
            evidence(records, native, repeated_mistype=True)

    def test_native_candidate_verdict_requires_the_same_projected_candidate_click(self):
        records = [step(1, view(1, no_match=True, guidance=True, focus=True), "key", chord="Control+A"),
                   step(2, view(2, focus=True), "type_text", text="Marwyn"),
                   step(3, view(3, result="Marwyn, the Nurturer"), "pointer", operation="click",
                        perceived_ref="candidate", point_css_px={"x": 105.5, "y": 365}),
                   step(4, view(4), "stop")]
        native = witness()
        native["selections"] = [dict(trusted=True, focused=True, ctrl=True, meta=False, key="a")]
        native["inputs"].append(dict(trusted=True, focused=True, before="Marwym", after="Marwyn", text="Marwyn",
                                     start=0, end=6, type="insertText"))
        native["requests"] += [dict(operation="search", query="Marwyn", matches=["Marwyn, the Nurturer"]),
                               dict(operation="detail", candidate="Marwyn, the Nurturer")]
        native["clicks"] = [dict(trusted=True, pointer=True, candidate="Marwyn, the Nurturer", query="Marwyn",
                                 pointer_ordinal=1, x=105, y=365)]
        native["heading"] = native["detail"] = "Marwyn, the Nurturer"
        verified = dict(corrected_query=True, selected_commander=True, verified_success=True)
        result = evidence(records, native, **verified)
        self.assertEqual(1, result["first_read_step"])
        self.assertEqual(0, result["first_read_looks"])
        for milestone in result["milestones"]:
            self.assertTrue(milestone["verified"], milestone)
        records[2]["view"] = view(3, result="Azami, Lady of Scrolls")
        with self.assertRaises(ValueError):
            evidence(records, native, **verified)
        native["detail"] = native["heading"] = "Azami, Lady of Scrolls"
        native["clicks"][0]["candidate"] = "Azami, Lady of Scrolls"
        with self.assertRaises(ValueError):
            evidence(records, native, **verified)

    def test_editor_outcome_must_agree_with_the_saved_lists(self):
        native = witness()
        native["editor"]["after"]["lists"] = {"Commander": ["Marwyn"], "Main": []}
        records = [step(1, view(1, no_match=True), "stop")]
        with self.assertRaises(ValueError):
            evidence(records, native)
        self.assertFalse(evidence(records, native, editor_unsaved=False)["milestones"][5]["verified"])
