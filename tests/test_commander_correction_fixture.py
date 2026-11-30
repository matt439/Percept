import unittest

from percept.commander_correction_checks import OTHER, QUERY, TARGET, TYPO, _control, _placement


class CommanderCorrectionFixtureTests(unittest.TestCase):
    def test_cue_must_move_beside_same_field_and_leave_message_intact(self):
        def box(x, y, width, height):
            return dict(x=x, y=y, width=width, height=height)

        field = box(16, 580, 249, 44)
        message = box(33, 703, 281, 17)
        proof = dict(layout="field-guidance", before=box(16, 749, 83, 19), after=box(273, 592, 83, 19),
                     field=field, original_field=field, no_match_box=message, original_message=message,
                     area=box(16, 676, 361, 71), field_hittable=True, text_visible=True,
                     text="Try Marwyn", qualified=True)
        self.assertTrue(_placement(proof, "field-guidance"))
        self.assertFalse(_placement(dict(proof, after=proof["before"]), "field-guidance"))
        self.assertFalse(_placement(dict(proof, field=box(20, 580, 245, 44)), "field-guidance"))

    def test_wrong_card_requires_verified_alternate_detail_on_an_unsaved_editor(self):
        edits, keys = [], []
        for before, after in (("", TYPO), (TYPO, QUERY), (QUERY, "Azami")):
            edits.append(dict(before=before, after=after, start=0, end=len(before), text=after,
                              type="insertText", trusted=True, focused=True))
            if before:
                keys.append(dict(value=before, ctrl=True, meta=False, key="a", trusted=True, focused=True))
        searches = [dict(operation="search", query=query, matches=names)
                    for query, names in (("", [TARGET, OTHER]), (TYPO, []), (QUERY, [TARGET]), ("Azami", [OTHER]))]
        editor = dict(title="", lists={}, saving=False, dialog_open=False)
        record = dict(inputs=edits, selections=keys, requests=[*searches, dict(operation="detail", candidate=OTHER)],
                      clicks=[dict(candidate=OTHER, trusted=True, pointer=True, query="Azami", pointer_ordinal=1)],
                      heading=OTHER, detail=OTHER, editor=dict(before=editor, after=editor, unsaved_route=True),
                      evaluation=dict(initial_no_match=True, corrected_query=True, selected_commander=False,
                                      editor_unsaved=True, repeated_mistype=False, verified_success=False))
        self.assertTrue(_control(record, "wrong_card"))
        self.assertFalse(_control(dict(record, requests=searches), "wrong_card"))
        self.assertFalse(_control(dict(record, evaluation={**record["evaluation"], "verified_success":True}), "wrong_card"))
        self.assertFalse(_control(dict(record, editor={**record["editor"], "after":dict(editor, lists={"Deck":[TARGET]})}),
                                  "wrong_card"))
