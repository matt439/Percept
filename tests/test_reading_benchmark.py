from copy import deepcopy
import json
import unittest

from percept.reading_benchmark import clipping_comparison, qualify_clipping


def scene(*, clipped=False):
    # Rounded 125% CSS-pixel ranges. The clip edge at x=172 cuts through
    # "slots" *after* its centre, so a successful centre hit cannot admit it.
    words = (("98", 68, 22), ("open", 95, 45), ("slots", 146, 40),
             ("(38", 192, 27), ("lands,", 225, 51), ("60", 281, 22),
             ("spells).", 308, 59))
    right = 172 if clipped else 368
    ranges, admitted = [], []
    for index, (text, x, width) in enumerate(words):
        box = dict(x=x, y=551, width=width, height=27)
        visible = dict(box, width=max(0, min(x + width, right) - x))
        ranges.append(dict(text=text, box=box, visible_box=visible))
        if visible == box:
            admitted.append(dict(text=text, box=box.copy(), source_index=index))
    capture = dict(width=393, height=852, dpr=2, scope="main", controls=[],
                   text=[dict(source_node=17, font_css_px=20, words=admitted)])
    geometry = dict(overflow_x="clip" if clipped else "visible",
                    clip_bounds=dict(x=68, y=540, width=right - 68, height=45), words=ranges)
    return dict(capture=capture, geometry=geometry, default_root_css_px=16, enlarged_root_css_px=20)


class ClippedStatusBenchmarkTest(unittest.TestCase):
    def setUp(self):
        self.scenes = dict(phrase=scene(), clipped=scene(clipped=True), restored=scene())

    def test_restoration_reproduces_each_profiles_intact_reading(self):
        report, traces = clipping_comparison(self.scenes)
        self.assertTrue(all(report["qualification"].values()), report["qualification"])
        self.assertEqual({"reference": True, "narrow": True, "full-structured": True}, report["reversal"])
        public_steps = json.dumps(traces)
        for private in ("source_index", "source_node", "clip_bounds", "visible_box"):
            self.assertNotIn(private, public_steps)
        for profile in ("reference", "narrow", "full-structured"):
            with self.subTest(profile=profile):
                intact, clipped, restored = (report["trials"][variant][profile]
                                             for variant in ("intact", "clipped", "restored"))
                for trial in (intact, clipped, restored):
                    self.assertTrue(all(trial["checks"].values()), trial["checks"])
                self.assertIsNone(clipped["evaluation"]["answer"])
                self.assertFalse(clipped["evaluation"]["observed_phrase_supported"])
                self.assertFalse(any("slots" in chunk for view in clipped["observed_chunks"] for chunk in view))
                self.assertEqual(intact["observed_chunks"], restored["observed_chunks"])
                if profile == "narrow":
                    self.assertIsNone(intact["evaluation"]["answer"])
                    fragments = [chunk for view in intact["observed_chunks"] for chunk in view]
                    self.assertIn("98 open", fragments)
                    self.assertTrue(any("slots" in chunk for chunk in fragments))
                    self.assertFalse(any("open slots" in chunk for chunk in fragments))
                else:
                    self.assertEqual(98, intact["evaluation"]["answer"])
                    self.assertTrue(intact["evaluation"]["observed_phrase_supported"])

    def test_partially_visible_word_in_capture_invalidates_the_fixture(self):
        self.scenes["clipped"]["capture"]["text"][0]["words"].append(
            deepcopy(self.scenes["phrase"]["capture"]["text"][0]["words"][2]))
        self.assertFalse(all(qualify_clipping(self.scenes).values()))

    def test_visibility_report_needs_a_clip_edge_inside_the_word(self):
        self.scenes["clipped"]["geometry"]["clip_bounds"] = self.scenes["phrase"]["geometry"]["clip_bounds"]
        self.assertFalse(all(qualify_clipping(self.scenes).values()))

    def test_missing_reversal_does_not_qualify(self):
        del self.scenes["restored"]
        self.assertFalse(qualify_clipping(self.scenes)["required_scenes"])

    def test_unrestored_clip_or_shifted_word_ranges_invalidate_reversal(self):
        self.scenes["restored"] = deepcopy(self.scenes["clipped"])
        self.assertFalse(all(qualify_clipping(self.scenes).values()))
        restored = self.scenes["restored"] = scene()
        word = restored["geometry"]["words"][1]
        word["box"]["x"] += 1
        word["visible_box"]["x"] += 1
        restored["capture"]["text"][0]["words"][1]["box"]["x"] += 1
        self.assertFalse(all(qualify_clipping(self.scenes).values()))

    def test_restoring_answer_without_support_does_not_restore_verdict(self):
        self.scenes["restored"]["capture"]["text"][0]["words"][2]["source_index"] = 22
        report, _ = clipping_comparison(self.scenes)
        for profile in ("reference", "full-structured"):
            with self.subTest(profile=profile):
                restored = report["trials"]["restored"][profile]["evaluation"]
                self.assertEqual(98, restored["answer"])
                self.assertFalse(restored["observed_phrase_supported"])
                self.assertFalse(report["reversal"][profile])


if __name__ == "__main__":
    unittest.main()
