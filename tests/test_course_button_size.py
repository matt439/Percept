from copy import deepcopy
from unittest import TestCase

from examples.manual_course.button_size import classify_treatment, verify_typography
from percept.suite_matrix import _treatment


def sample(size):
    width = 40 + 5 * size
    box = dict(x=100, y=100, width=width, height=30)
    return dict(font_css_px=size, button=box, label="Clear the ticks", scroll_y=50,
                words=[dict(text=text, box=dict(x=105 + index * 20, y=105, width=18, height=size))
                       for index, text in enumerate(("Clear", "the", "ticks"))],
                toolbar=dict(box, width=500), print=dict(box, x=box["x"] + width + 10),
                tally=dict(box, x=box["x"] + width + 130))


def capture(sample):
    return dict(width=960, height=720, scope="main", controls=[dict(bounds=sample["button"], disabled=False)],
                target_sources=[12], text=[dict(source_node=12, font_css_px=sample["font_css_px"],
                                                words=sample["words"])])


def episode(layout="native-12", actual_size=12):
    before, actual = sample(11), sample(actual_size)
    measurements = dict(before=before, actual=actual, native_sized=deepcopy(actual), restored=deepcopy(before))
    proof = dict(layout=layout, before=before["button"], after=actual["button"], qualified=True,
                 reason=None, center_receives_input=True, viewport=dict(width=960, height=720))
    return dict(task="clear-size", layout=layout, typography=measurements, treatment=proof)


class ChecklistSizeTests(TestCase):
    def test_source_layout_qualifies_measured_styles_and_rejects_a_fixture_override(self):
        for size in (11, 12):
            observed = sample(size)
            summary = episode(layout="source", actual_size=size)
            summary["task"] = "clear-source"
            summary["typography"].update(before=observed, restored=deepcopy(observed))
            summary["treatment"]["before"] = observed["button"]
            with self.subTest(size=size):
                self.assertTrue(verify_typography(summary, capture(observed), capture(observed)))
        injected = episode(layout="source")
        injected["task"] = "untick-source"
        self.assertFalse(verify_typography(injected, capture(sample(11)), capture(sample(12))))

    def test_equal_to_threshold_at_fixed_anchor_qualifies(self):
        summary = episode()
        self.assertTrue(verify_typography(summary, capture(sample(11)), capture(sample(12))))
        evidence = _treatment(summary, "native-12", "native", classify_treatment)
        self.assertEqual({"x": 0, "y": 0}, evidence["displacement_css_px"])
        self.assertTrue(evidence["treatment_verified"])

    def test_label_in_neighbour_wrong_font_or_unrestored_flow_invalidates_treatment(self):
        for change in ("neighbour", "wrong-size", "reflow"):
            summary, scene = episode(), capture(sample(12))
            if change == "neighbour":
                scene["target_sources"] = [13]
            elif change == "wrong-size":
                scene["text"][0]["font_css_px"] = 11
            else:
                summary["typography"]["restored"]["print"]["x"] += 1
            with self.subTest(change=change):
                self.assertFalse(verify_typography(summary, capture(sample(11)), scene))

    def test_omission_keeps_fixture_evidence_without_qualifying_requested_size(self):
        summary = episode(actual_size=11)
        summary["treatment"].update(qualified=False, reason="requested-font-size-absent")
        self.assertTrue(verify_typography(summary, capture(sample(11)), capture(sample(11))))
        evidence = _treatment(summary, "native-12", "native", classify_treatment)
        self.assertTrue(evidence["expected_treatment_missing"])
        self.assertFalse(evidence["treatment_verified"])

    def test_restoration_requires_a_measured_intermediate_size(self):
        summary = episode(layout="restored-11", actual_size=11)
        summary["typography"]["before_revert"] = sample(13)
        self.assertTrue(verify_typography(summary, capture(sample(11)), capture(sample(11))))
        summary["typography"]["before_revert"] = sample(11)
        self.assertFalse(verify_typography(summary, capture(sample(11)), capture(sample(11))))

    def test_placement_omission_must_retain_the_selected_size(self):
        summary = episode(layout="raised-12")
        summary["task"] = "clear-placement-12"
        summary["treatment"].update(qualified=False, reason="requested-placement-absent")
        self.assertTrue(verify_typography(summary, capture(sample(11)), capture(sample(12))))
        changed = episode(layout="raised-12", actual_size=11)
        changed["task"] = summary["task"]
        changed["treatment"].update(qualified=False, reason="requested-placement-absent")
        self.assertFalse(verify_typography(changed, capture(sample(11)), capture(sample(11))))
