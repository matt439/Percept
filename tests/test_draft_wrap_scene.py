import unittest
from copy import deepcopy

from percept.draft_wrap_scene import qualify, trial


def record(count, wrapped, separate=False):
    positions = [(244, 551, 22), (271, 551, 45), (20, 577, 40) if wrapped else (322, 551, 40)]
    words = [dict(text=text, box=dict(x=x, y=y, width=width, height=27))
             for text, (x, y, width) in zip((str(count), "open", "slots"), positions)]
    geometry = dict(words=words, width=310 if wrapped else 350, left=20, font="20px Segoe UI",
                    root_px=20, status_count=2 if separate else 1)
    groups = (words[:2], words[2:]) if wrapped or separate else (words,)
    rows = []
    for row, group in enumerate(groups):
        start = 0 if separate or row == 0 else 2
        rows.append(dict(source_node=row if separate else 0, font_css_px=20,
                         words=[dict(**w, source_index=i) for i, w in enumerate(group, start)]))
    return dict(default_root_px=16, geometry=geometry,
                capture=dict(width=393, height=852, dpr=2, controls=[], text=rows))


class DraftWrapSceneTests(unittest.TestCase):
    def test_geometry_checks_require_measured_break_and_restoration(self):
        native, wrapped = record(98, False), record(98, True)
        records = dict(native=native, wrapped=wrapped, restored=deepcopy(native))
        self.assertTrue(all(qualify(records, "draft-count").values()))
        records["restored"] = wrapped
        self.assertFalse(qualify(records, "draft-count")["restored_positions_and_capture"])
        records["wrapped"] = native
        self.assertFalse(qualify(records, "draft-count")["wrapped_line_break"])

    def test_changed_count_and_qualifier_must_belong_to_one_status(self):
        for separate in (False, True):
            with self.subTest(separate=separate):
                capture = record(47, True, separate)["capture"]
                result, _ = trial(capture, 47, "narrow")
                self.assertTrue(all(result["checks"].values()))
                self.assertEqual([{"step": 2, "chunks": ["47 open"]}, {"step": 3, "chunks": ["slots"]}],
                                 result["citations"])
                self.assertEqual(result["evaluation"]["answer"], 47)
                self.assertEqual(result["evaluation"]["answer_verdict"], "unsupported" if separate else "verified")

    def test_widening_the_status_preserves_reference_but_loses_the_narrow_reading(self):
        capture = record(47, False)["capture"]
        for mode, expected in (("reference", "verified"), ("narrow", "unanswered"), ("full-structured", "verified")):
            with self.subTest(mode=mode):
                result, _ = trial(capture, 47, mode)
                self.assertEqual(result["evaluation"]["answer_verdict"], expected)
                self.assertTrue(all(result["checks"].values()))


if __name__ == "__main__":
    unittest.main()
