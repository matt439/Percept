import unittest
from copy import deepcopy

from percept.split_count_scene import expected_verdict, qualify


def split_record(separate=False):
    words = []
    for token, x, y, width in (("98", 314, 424, 18), ("open", 16, 448, 35), ("slots", 56, 448, 30)):
        index = len(words)
        source = int(separate and index > 0)
        words.append(dict(text=token, box=dict(x=x, y=y, width=width, height=19), source=source, index=index-source))
    rows = [dict(source_node=line[0]["source"], font_css_px=16,
                 words=[dict(text=w["text"], box=w["box"], source_index=w["index"]) for w in line])
            for line in (words[:1], words[1:])]
    return dict(geometry=dict(words=words, sources=2 if separate else 1, root_font_css_px=16, line_height=24),
                capture=dict(width=375, height=852, dpr=2, controls=[], text=rows))


class SplitCountSceneTests(unittest.TestCase):
    def test_same_geometry_requires_the_declared_qualifier_source(self):
        positive = split_record()
        unrelated = split_record(separate=True)
        self.assertTrue(all(qualify(positive, "split").values()))
        self.assertTrue(all(qualify(unrelated, "unrelated-labels").values()))
        self.assertFalse(qualify(positive, "unrelated-labels")["measured_sources"])
        self.assertFalse(qualify(unrelated, "split")["measured_sources"])

    def test_capture_and_line_break_checked_independently(self):
        record = split_record()
        altered = deepcopy(record)
        altered["capture"]["text"][0]["words"][0]["source_index"] = 3
        self.assertFalse(qualify(altered, "split")["capture_matches_independent_ranges"])
        altered = deepcopy(record)
        altered["geometry"]["line_height"] = 32
        self.assertFalse(qualify(altered, "split")["line_break"])

    def test_full_must_exercise_the_positive_and_false_claim(self):
        for case, verdict in (("split", "verified"), ("second-count", "verified"), ("unrelated-labels", "unsupported")):
            with self.subTest(case=case):
                self.assertTrue(expected_verdict(case, "full-structured", "split-count", verdict))
                self.assertFalse(expected_verdict(case, "full-structured", "split-count", "unanswered"))
                self.assertTrue(expected_verdict(case, "narrow", "split-count", "unanswered"))
        self.assertFalse(expected_verdict("unrelated-labels", "reference", "split-count", "verified"))
        self.assertFalse(expected_verdict("missing-qualifier", "reference", "split-count", "unsupported"))


if __name__ == "__main__":
    unittest.main()
