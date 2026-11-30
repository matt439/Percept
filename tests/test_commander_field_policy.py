import unittest

from percept.commander_field_policy import CommanderFieldPolicy, FieldAssociation, LABEL, field_citations


def region(ref, x, y, w, h, *, chunk=None, field=False, ring=False):
    return dict(ref=ref, bounds_css_px=dict(x=x, y=y, width=w, height=h), can_type_if_focused=field,
                perceived_affordance="text_field_like" if field else "text_block",
                observed_text_chunks=[chunk] if chunk else None, visible_cues=["focus_ring"] if ring else [])


def view(identity, *regions):
    return dict(view_id=identity, observed_regions=regions, focus_ref="field", budgets=dict(actions_remaining=5))


class CommanderFieldPolicyTest(unittest.TestCase):
    def test_label_needs_one_adjacent_textbox_and_a_visible_focus_indicator(self):
        field = region("field", 112, 30, 80, 28, field=True, ring=True)
        for label in (region("row", 8, 36, 96, 16, chunk=LABEL), region("row", 112, 4, 96, 16, chunk=LABEL)):
            self.assertIsNotNone(FieldAssociation().observe(view("v1", field, label)))
            other = dict(field, ref="second", visible_cues=[])
            self.assertIsNone(FieldAssociation().observe(view("v1", field, other, label)))
            self.assertIsNone(FieldAssociation().observe(view("v1", dict(field, visible_cues=[]), label)))
        distant = region("row", 8, 0, 96, 16, chunk=LABEL)
        self.assertIsNone(FieldAssociation().observe(view("v1", field, distant)))

    def test_cited_fragments_must_overlap_in_reading_order_on_one_line(self):
        first = view("v1", region("r1", 8, 40, 75, 16, chunk="Commander"))
        last = view("v2", region("r2", 60, 40, 50, 16, chunk="search"),
                    region("field", 116, 36, 80, 30, field=True, ring=True))
        read = dict(view=first, action=dict(type="look"))
        insert = dict(view=last, action=dict(type="type_text"))
        self.assertEqual(field_citations([read, insert])[2]["label"],
                         [dict(view_id="v1", ref="r1"), dict(view_id="v2", ref="r2")])
        self.assertEqual(field_citations([dict(read, action=dict(type="key")), insert]), {})
        first["observed_regions"][0]["bounds_css_px"]["y"] = 20
        self.assertEqual(field_citations([read, insert]), {})

    def test_escape_clearing_text_allows_one_more_dismissal(self):
        policy = CommanderFieldPolicy()
        policy.stage = 2
        policy.typed = True
        focused = view("typed", region("field", 100, 20, 80, 32, field=True, ring=True))
        for _ in range(2):
            key = policy.next(focused)
            self.assertEqual(key["chord"], "Escape")
            policy.accept(key, dict(status="applied"))
        self.assertTrue(policy.second_escape)
        self.assertEqual(policy.stage, 3)
