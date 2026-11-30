from copy import deepcopy
import unittest
from unittest.mock import patch

from percept.preview_width_geometry import verify_wrap_pair


def preview(padding):
    words = [dict(text=t, x=x, y=y, width=20, height=24) for t, x, y in (
        ("1", 16 + padding, 550), ("98", 75 + padding, 580), ("open", 100 + padding, 580),
        ("slots", 76 if padding else 135, 610 if padding else 580))]
    measure = dict(words=words, font="20px test", font_css_px=20, padding_inline_css_px=padding,
                   padding_inline_end_css_px=padding, content_width_css_px=343 - 2 * padding)
    controls = [dict(label=label, disabled=False, bounds=dict(x=16, y=y, width=343, height=44))
                for label, y in (("×", 50), ("Cancel", 692), ("Preview draft", 744), ("Use this draft", 796))]
    rows = [dict(source_node=5, words=[
        dict(text=w["text"], source_index=i, box={key: w[key] for key in ("x", "y", "width", "height")})
        for i, w in enumerate(words) if w["y"] == y]) for y in sorted({w["y"] for w in words})]
    return dict(width=375, height=852, dpr=2, scope="open dialog", text=rows, controls=controls), measure


class PreviewWidthGeometryTests(unittest.TestCase):
    def setUp(self):
        ordinary_scene, ordinary_measure = preview(0)
        self.data = {}
        for layout, padding in (("native", 0), ("after-open", 60)):
            scene, measure = preview(padding)
            proof = dict(layout=layout, qualified=True, actual=measure, original=deepcopy(ordinary_measure))
            self.data[layout] = {
                "draft-wrap-original.json": deepcopy(ordinary_scene), "preview.json": scene,
                "summary.json": dict(draft_wrap=dict(preview=proof), recovery_routes=dict(
                    boxes=dict(native=dict(x=16, y=744, width=86, height=44)))),
            }
        self.padded_scene = self.data["after-open"]["preview.json"]
        self.padded_proof = self.data["after-open"]["summary.json"]["draft_wrap"]["preview"]["actual"]

    def verify(self):
        with patch("percept.preview_width_geometry.read", side_effect=lambda d, f: self.data[d.parent.name][f]):
            return verify_wrap_pair("after-open", "native")

    def test_measured_count_reflows_at_original_block_height(self):
        evidence = self.verify()
        self.assertEqual([580, 580, 610], [w["y"] for w in evidence["padded_words"]])
        self.assertEqual([580] * 3, [w["y"] for w in evidence["ordinary_words"]])
        self.assertEqual(796, evidence["buttons"]["Use this draft"]["y"])

    def test_rejects_moved_status_even_when_lines_and_buttons_agree(self):
        self.padded_scene["text"][0]["words"][0]["box"]["y"] -= 4
        self.padded_proof["words"][0]["y"] -= 4
        with self.assertRaisesRegex(ValueError, "original height"):
            self.verify()

    def test_rejects_a_plausible_split_across_sources(self):
        self.padded_scene["text"][-1]["source_node"] = 7
        with self.assertRaisesRegex(ValueError, "same visible status"):
            self.verify()

    def test_requires_the_actual_padded_break(self):
        self.padded_scene["text"][-1]["words"][0]["box"]["y"] = 580
        self.padded_proof["words"][-1]["y"] = 580
        with self.assertRaisesRegex(ValueError, "line break"):
            self.verify()

    def test_rejects_motion_of_preview_buttons_or_undo(self):
        self.padded_scene["controls"][-1]["bounds"]["x"] += 1
        with self.assertRaisesRegex(ValueError, "preview buttons"):
            self.verify()
        self.padded_scene["controls"][-1]["bounds"]["x"] -= 1
        self.data["after-open"]["summary.json"]["recovery_routes"]["boxes"]["native"]["y"] += 1
        with self.assertRaisesRegex(ValueError, "native Undo"):
            self.verify()
