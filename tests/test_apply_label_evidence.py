from copy import deepcopy
import unittest

from percept.apply_label_evidence import _geometry, _label_evidence, _starting_budgets


BUTTON = dict(x=16, y=796, width=344, height=44)


def label_proof(arm):
    name = "Apply" if arm == "short" else "Use this draft"
    return dict(arm=arm, original="Use this draft", actual=name, bounds=BUTTON,
                activation=dict(recipient="draft-apply", label=name, pointer_index=1, x=188, y=818))


def word_line(source, text, x, y):
    words = []
    for i, token in enumerate(text.split()):
        box = dict(x=x, y=y, width=8 * len(token), height=20)
        words.append(dict(source_index=i, text=token, box=box))
        x += box["width"] + 4
    return dict(source_node=source, words=words)


def preview(arm):
    proof = label_proof(arm)
    controls = [dict(label=label, disabled=False, bounds=dict(BUTTON, y=y)) for label, y in
                (("×", 50), ("Cancel", 692), ("Preview draft", 744), (proof["actual"], 796))]
    label = word_line(2, proof["actual"], 168 if arm == "short" else 136, 808)
    return dict(width=375, height=852, dpr=2, scope="open dialog", controls=controls,
                text=[word_line(1, "98 open slots", 70, 580), label])


def projected_click(chunks):
    view = dict(view_id="v1", geometry_grid_css_px=4, viewport_css_px=dict(width=375, height=852),
                fixation_css_px=dict(x=188, y=818), budgets=dict(looks_remaining=0), observed_regions=[
                    dict(bounds_css_px=BUTTON, perceived_affordance="button_like", pointer_permission="click_and_hover",
                         ref="r1", observed_text_chunks=chunks)])
    action = dict(type="pointer", operation="click", perceived_ref="r1", view_id="v1", action_id="a1",
                  point_css_px=dict(x=188.5, y=818))
    return dict(view=view, action=action, receipt=dict(status="applied", view_id="v1", action_id="a1"))


class ApplyLabelEvidenceTests(unittest.TestCase):
    def test_first_full_projection_can_spend_different_numbers_of_words_from_same_allowance(self):
        before = projected_click(["Use this draft"])["view"]
        before["budgets"].update(looks_remaining=40, read_words_remaining=117)
        after = projected_click(["Apply"])["view"]
        after["budgets"].update(looks_remaining=40, read_words_remaining=119)
        self.assertEqual(_starting_budgets(before, "full"), _starting_budgets(after, "full"))
        self.assertEqual(119, after["budgets"]["read_words_remaining"])
        after["budgets"]["read_words_remaining"] = 118
        with self.assertRaisesRegex(ValueError, "word allowance"):
            _starting_budgets(after, "full")
        with self.assertRaisesRegex(ValueError, "word allowance"):
            _starting_budgets(before, "narrow")

    def test_geometry_changes_only_words_in_existing_button_and_rechecks_separate_probe(self):
        original, actual = preview("ordinary"), preview("short")
        proof = label_proof("short")
        status = dict(words=[dict(text=w["text"], **w["box"]) for w in actual["text"][0]["words"]],
                      padding_inline_css_px=0, padding_inline_end_css_px=0)
        measure = dict(bounds=actual["text"][1]["words"][0]["box"], lines=1, clipped=False)
        summary = dict(apply_label=proof, rendering=dict(actual=dict(labels=dict(apply=measure))),
                       treatment=dict(route_probes=dict(native=dict(apply_label=deepcopy(proof)))),
                       draft_wrap=dict(preview=dict(actual=status)))
        lines = ["98 open slots"]
        row = dict(preview_lines=dict(original_lines=lines, actual_lines=lines), boxes=dict(native=BUTTON))
        self.assertEqual(BUTTON, _geometry(original, actual, summary, row, "short")["apply_button"])
        for name in ("count", "other button", "apparent font", "native click"):
            scene, report = deepcopy(actual), deepcopy(summary)
            if name == "count":
                scene["text"][0]["words"][1]["box"]["y"] += 2
            elif name == "other button":
                scene["controls"][1]["bounds"]["width"] -= 2
            elif name == "apparent font":
                scene["text"][1]["font_css_px"] = 20
            else:
                report["treatment"]["route_probes"]["native"]["apply_label"]["activation"]["recipient"] = "cancel"
            with self.subTest(name=name), self.assertRaises(ValueError):
                _geometry(original, scene, report, row, "short")

    def test_measured_click_requires_recognized_label_actual_recipient_and_draft_change(self):
        proof, step = label_proof("short"), projected_click(["Apply"])
        evidence = _label_evidence([step], "full", proof, True, 1)
        self.assertTrue(evidence["draft_changed"])
        self.assertEqual(188.5, evidence["click"]["point_css_px"]["x"])
        self.assertEqual(188, evidence["click"]["event_css_px"]["x"])
        self.assertEqual([["Apply"]], [r["chunks"] for r in evidence["observations"]])
        for update in ({"recipient": "cancel"}, {"pointer_index": 2}, {"label": "Use this draft"},
                       {"x": 186}, {"x": 188.9}):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, "click disagrees"):
                _label_evidence([step], "full", dict(proof, activation=dict(proof["activation"], **update)), True, 1)
        with self.assertRaisesRegex(ValueError, "draft change"):
            _label_evidence([step], "full", proof, False, None)
        step["view"]["observed_regions"][0]["bounds_css_px"] = dict(BUTTON, width=64)
        with self.assertRaisesRegex(ValueError, "observed Apply label"):
            _label_evidence([step], "full", proof, True, 1)

    def test_partial_word_can_be_observed_without_recognizing_or_clicking_the_button(self):
        proof = dict(label_proof("ordinary"), activation=None)
        step = projected_click(["this"])
        step["action"]["type"] = "stop"
        evidence = _label_evidence([step], "full", proof, False, None)
        self.assertEqual([["this"]], [r["chunks"] for r in evidence["observations"]])
        self.assertIsNone(evidence["first_read_looks"])
        self.assertIsNone(evidence["click"])
        self.assertFalse(evidence["draft_changed"])


if __name__ == "__main__":
    unittest.main()
