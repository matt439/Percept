import unittest

from percept.commander_field import PAIRS, decision, findings_for
from percept.commander_field_evidence import focused_search, native_clear, native_dismissal, native_type


class FieldEvidenceTests(unittest.TestCase):
    def test_fragment_and_complete_reading_have_distinct_replay_citations(self):
        row = dict(profile="reference", description="Missed", first_label_looks=15,
                   citations={"first_label": [19, 20], "label": [19, 20]})
        findings = findings_for("reference-beside", row, [object()])
        self.assertEqual([(19, "Read part of the label"), (20, "Completed the label reading")],
                         [(f["step"], f["outcome"]) for f in findings])

    def test_native_typing_needs_an_input_event_in_the_intended_field(self):
        event = dict(type="input", data="Marwyn", input_type="insertText",
                     target="search", trusted=True, focused=True, value="Marwyn")
        record = dict(chord="type_text", text="Marwyn", dispatched=True, events=[dict(event, type="beforeinput", value=""), event],
                      before=dict(search_focused=True, search_value=""), after=dict(search_focused=True, search_value="Marwyn"))
        self.assertTrue(native_type(record))
        event["target"] = "notes"
        self.assertFalse(native_type(record))
        event["target"] = "search"
        del record["events"][0]
        self.assertFalse(native_type(record))

    def test_field_geometry_and_painted_focus_are_qualification_requirements(self):
        field = dict(x=158, y=505, width=204, height=38)
        state = dict(focus="search", search_focused=True, focus_visible=True, focus_box=field,
                     dialog="Commanders we could build",
                     focus_paint=dict(style="solid", color="rgb(17, 34, 85)", width="3px", offset="-3px"))
        self.assertTrue(focused_search(state, field))
        self.assertFalse(focused_search(dict(state, focus_visible=False), field))
        self.assertFalse(focused_search(state, dict(field, x=170)))

    def test_escape_clearing_the_query_is_distinct_from_dismissing_the_sheet(self):
        key = dict(type="keydown", key="Escape", shift=False, target="search", trusted=True)
        sheet = "Commanders we could build"
        record = dict(chord="Escape", dispatched=True,
                      before=dict(focus="search", search_focused=True, search_value="Marwyn", dialog=sheet),
                      after=dict(search_focused=True, search_value="", dialog=sheet),
                      events=[key, dict(type="input", target="search", trusted=True, value="")])
        self.assertTrue(native_clear(record))
        self.assertFalse(native_dismissal(record))
        record.update(after=dict(original_build_focused=True, dialog=None), events=[key])
        self.assertFalse(native_dismissal(record))
        record["events"] += [dict(type="close", trusted=True, target="sheet"),
                             dict(type="focusin", trusted=True, target="build")]
        self.assertTrue(native_dismissal(record))

    def test_advice_requires_qualified_paths_and_preserves_either_profile(self):
        rows = {name: dict(policy_checked=True, verified_success=layout == "beside") for name, (_, layout) in PAIRS.items()}
        self.assertIn("beside", decision(rows, True))
        self.assertIn("open", decision(rows, False))
        rows["full-beside"]["verified_success"] = False
        rows["full-heading"]["verified_success"] = True
        self.assertIn("trade", decision(rows, True))
        rows["full-heading"]["policy_checked"] = False
        self.assertIn("open", decision(rows, True))
