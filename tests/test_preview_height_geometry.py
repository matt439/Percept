from copy import deepcopy
import unittest
from unittest.mock import patch

from percept.preview_height_geometry import verify_preview_pair


def preview(y, raised):
    def box(x, y):
        return dict(x=x, y=y, width=20, height=20)

    def segment(source, *words):
        return dict(source_node=source, words=[dict(text=text, box=box(x, y), source_index=index)
                    for index, text, x, y in words])

    rows = [segment(2, (0, "Marwyn,", 16, 60)), segment(3, (0, "Picks", 16, 190 if raised else 100)),
            segment(5, (8, "98", 200, y), (9, "open", 230, y)), segment(5, (10, "slots", 76, y + 30))]
    controls = [dict(label=label, disabled=False, bounds=box(16, h)) for label, h in
                (("×", 50), ("Cancel", 692), ("Preview draft", 744), ("Use this draft", 796))]
    capture = dict(width=375, height=852, dpr=2, scope="open dialog", text=rows, controls=controls)
    words = [dict(text=word["text"], **word["box"]) for row in rows[2:] for word in row["words"]]
    sample = dict(words=words, font="20px test", font_css_px=20, padding_inline_css_px=60,
                  padding_inline_end_css_px=60, content_width_css_px=223)
    return capture, sample


class PreviewHeightGeometryTests(unittest.TestCase):
    def setUp(self):
        baseline, measured = preview(550, False)
        higher, moved = preview(110, True)
        self.files = {}
        for name, scene, sample in (("baseline", baseline, measured), ("higher", higher, moved)):
            proof = dict(layout="after-open" if name == "baseline" else "after-open-high", qualified=True,
                         original={"font_css_px": 20}, actual=sample)
            if name == "higher":
                ranges = [dict(text=b["label"], **b["bounds"]) for b in scene["controls"]]
                proof.update(wrapped=deepcopy(measured), buttons_before=ranges, buttons_after=deepcopy(ranges))
            self.files[name] = {"preview.json": scene, "draft-wrap-original.json": deepcopy(baseline),
                                "summary.json": dict(draft_wrap={"preview": proof},
                                recovery_routes={"boxes": {"native": dict(x=16, y=744, width=85, height=44)}})}

    def verify(self):
        with patch("percept.preview_height_geometry.read", side_effect=lambda d, f: self.files[d.parent.name][f]):
            return verify_preview_pair("baseline", "higher")

    def test_qualified_translation_reports_words_and_fixed_button_boxes(self):
        result = self.verify()
        self.assertEqual(440, result["upward_css_px"])
        self.assertEqual([110, 110, 140], [word["y"] for word in result["higher_words"]])
        self.assertEqual(796, result["buttons"]["Use this draft"]["y"])

    def test_tampered_wrapped_baseline_is_rejected(self):
        self.files["higher"]["summary.json"]["draft_wrap"]["preview"]["wrapped"]["words"][1]["x"] += 1
        with self.assertRaisesRegex(ValueError, "same enlarged, wrapped preview"):
            self.verify()

    def test_plausible_word_positions_from_separate_sources_are_rejected(self):
        self.files["higher"]["preview.json"]["text"][-1]["source_node"] += 1
        with self.assertRaisesRegex(ValueError, "same visible status"):
            self.verify()

    def test_preview_button_motion_and_missing_anchor_are_rejected(self):
        capture = self.files["higher"]["preview.json"]
        capture["controls"][-1]["bounds"]["y"] += 1
        with self.assertRaisesRegex(ValueError, "ordinary preview buttons"):
            self.verify()
        capture["controls"][-1]["bounds"]["y"] -= 1
        capture["text"][1]["words"][0]["box"]["y"] = 120
        with self.assertRaisesRegex(ValueError, "between the commander heading"):
            self.verify()

    def test_rewrapped_qualifier_is_rejected_even_if_visible_and_higher(self):
        self.files["higher"]["preview.json"]["text"][-1]["words"][0]["box"]["y"] = 110
        self.files["higher"]["summary.json"]["draft_wrap"]["preview"]["actual"]["words"][-1]["y"] = 110
        with self.assertRaisesRegex(ValueError, "single displacement"):
            self.verify()
