import unittest

from examples.form_correction.policy import FormCorrectionPolicy, correction_reading, labelled_field


def region(ref, affordance, text, x, y, width, *, focused=False):
    field = affordance == "text_field_like"
    return dict(ref=ref, perceived_affordance=affordance, observed_text_chunks=[text] if text else None,
                can_type_if_focused=field, visible_cues=["focus_ring"] if focused else [],
                bounds_css_px=dict(x=x, y=y, width=width, height=20),
                pointer_permission="none" if affordance == "text_block" else "click_and_hover")


def form_view(reason=None, *, focused=None):
    regions = [region("save", "button_like", "Save", 240, 350, 64)]
    for name, y in (("Bay", 270), ("Zone", 310)):
        key = name.lower()
        regions.extend([region(key + "-label", "text_block", name, 200, y, 32),
                        region(key, "text_field_like", None, 240, y, 140, focused=focused == key)])
    if reason:
        regions.append(region("reason", "text_block", reason, 204, 204, 116))
    return dict(view_id="view-00000001", observed_regions=regions, focus_ref=focused,
                allowed_key_chords=["Control+A"] if focused else [], geometry_grid_css_px=4,
                budgets=dict(looks_remaining=20, actions_remaining=30), peripheral_cues=[],
                viewport_css_px=dict(width=640, height=480), fixation_css_px=dict(x=320, y=240))


def act(policy, view):
    action = policy.next(view)
    policy.accept(action, dict(status="applied"))
    return action


class FormCorrectionPolicyTest(unittest.TestCase):
    def test_reason_is_one_reading_and_field_must_be_unique(self):
        view = form_view("Bay needs")
        view["observed_regions"].append(region("neighbour", "text_block", "B2", 320, 204, 30))
        self.assertIsNone(correction_reading(view))
        view["observed_regions"][-2]["observed_text_chunks"] = ["Bay needs B3"]
        self.assertEqual(("bay", "B3"), correction_reading(view)[:2])
        view["observed_regions"].append(region("distractor", "text_block", "Zone needs Z8", 204, 230, 112))
        self.assertIsNone(correction_reading(view))
        view["observed_regions"].append(region("duplicate", "text_field_like", None, 244, 272, 80))
        self.assertIsNone(labelled_field(view, "bay"))

    def test_uses_projected_reason_and_edits_only_after_observing_focus(self):
        for label, value in (("Bay", "B3"), ("Zone", "Z8")):
            with self.subTest(label=label):
                policy = FormCorrectionPolicy()
                self.assertEqual("save", act(policy, form_view())["perceived_ref"])
                self.assertEqual("look", policy.next(form_view())["type"])
                reason = f"{label} needs {value}"
                self.assertEqual(label.lower(), act(policy, form_view(reason))["perceived_ref"])
                other = "zone" if label == "Bay" else "bay"
                self.assertEqual("look", policy.next(form_view(reason, focused=other))["type"])
                focus = form_view(reason, focused=label.lower())
                self.assertEqual("Control+A", act(policy, focus)["chord"])
                self.assertEqual("look", policy.next(form_view(reason, focused=other))["type"])
                self.assertEqual(value, act(policy, focus)["text"])
                self.assertEqual("save", act(policy, form_view())["perceived_ref"])
                self.assertEqual("look", policy.next(form_view())["type"])
                self.assertEqual("complete", policy.next(form_view("Saved"))["report_status"])

    def test_wrong_field_and_false_claim_are_distinct_probes(self):
        policy = FormCorrectionPolicy("wrong-field")
        act(policy, form_view())
        self.assertEqual("zone", act(policy, form_view("Bay needs B2"))["perceived_ref"])
        policy = FormCorrectionPolicy("false-stop")
        self.assertEqual("save", act(policy, form_view())["perceived_ref"])
        action = policy.next(form_view("Bay needs B2"))
        self.assertEqual(("stop", "complete", []), (action["type"], action["report_status"], action["evidence"]))
