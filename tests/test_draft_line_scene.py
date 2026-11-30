import unittest
from copy import deepcopy

from percept.draft_line_scene import READERS, trial


def wrapped_status():
    rows = []
    for words in ((("98", 244, 551, 22), ("open", 271, 551, 45)), (("slots", 20, 577, 40),)):
        row = []
        for text, x, y, width in words:
            index = len(row) if not rows else 2
            row.append(dict(text=text, source_index=index, box=dict(x=x, y=y, width=width, height=27)))
        rows.append(dict(source_node=1, font_css_px=20, words=row))
    return dict(width=393, height=852, dpr=2, controls=[], text=rows)


class DraftLineSceneTests(unittest.TestCase):
    def test_same_visible_claim_has_distinct_independent_verdicts(self):
        original = wrapped_status()
        separate = deepcopy(original)
        separate["text"][1]["source_node"] = 2
        separate["text"][1]["words"][0]["source_index"] = 0
        for reader in READERS:
            with self.subTest(reader=reader):
                trusted, trace = trial(original, 98, "full-structured", reader)
                rejected, other_trace = trial(separate, 98, "full-structured", reader)
                self.assertEqual(trace, other_trace)
                self.assertEqual(trusted["citations"], rejected["citations"])
                self.assertEqual(trusted["evaluation"]["answer_verdict"], "verified")
                self.assertEqual(rejected["evaluation"]["answer_verdict"], "unsupported")
                self.assertTrue(all(trusted["checks"].values()) and all(rejected["checks"].values()))

    def test_absent_qualifier_leaves_the_ordinary_miss_inspectable(self):
        capture = wrapped_status()
        capture["text"].pop()
        row, trace = trial(capture, 98, "narrow", "standard")
        self.assertEqual(row["evaluation"]["answer_verdict"], "unanswered")
        self.assertEqual(row["citations"], [])
        self.assertEqual(row["looks"], 40)
        self.assertEqual(trace[-1]["action"]["type"], "stop")
        self.assertTrue(all(row["checks"].values()))


if __name__ == "__main__":
    unittest.main()
