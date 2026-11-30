import unittest

from percept.draft_wrap import decision_findings, recommendation, status_words


class DraftWrapEvidenceTests(unittest.TestCase):
    def test_word_geometry_must_match_three_consecutive_words_in_one_status(self):
        words = [dict(text=text, x=x, y=y, width=20, height=24)
                 for text, x, y in (("98", 223, 556), ("open", 252, 556), ("slots", 76, 586))]
        visible = [dict(text=w["text"], source_index=i, box={k: w[k] for k in ("x", "y", "width", "height")})
                   for i, w in enumerate(words, 8)]
        capture = {"text": [dict(source_node=5, words=visible[:2]), dict(source_node=5, words=visible[2:])]}
        self.assertEqual(words, status_words(capture, {"words": words}))
        capture["text"][1]["source_node"] = 6
        with self.assertRaises(ValueError):
            status_words(capture, {"words": words})
        capture["text"][1]["source_node"] = 5
        visible[2]["box"]["x"] += 1
        with self.assertRaises(ValueError):
            status_words(capture, {"words": words})

    def test_preserve_required_paths_when_choosing_the_wrap(self):
        def pair(profile, before, after, qualified=True):
            return dict(profile=profile, qualified=qualified, runs=[
                dict(count_steps=[2] if found else [], apply_steps=[3] if found else []) for found in (before, after)])

        gain = pair("narrow", False, True)
        self.assertIn("Use the shorter", recommendation([gain, pair("reference", True, True)]))
        self.assertIn("lost a working", recommendation([gain, pair("reference", True, False)]))
        self.assertIn("gained no narrow", recommendation([pair("narrow", False, False)]))
        self.assertIn("Inconclusive", recommendation([gain, pair("full", True, True, False)]))

    def test_decision_links_both_sides_of_the_lost_path(self):
        def arm(name, worked):
            return dict(directory=name, looks=20 if worked else 40, end_step=23 if worked else 41,
                        count_steps=[13, 14] if worked else [], apply_steps=[16] if worked else [])

        pairs = [dict(profile="narrow", qualified=True, runs=[arm("n1", False), arm("n2", False)]),
                 dict(profile="reference", qualified=True, runs=[arm("r1", True), arm("r2", False)])]
        links = [(row["trace"], row["step"]) for row in decision_findings(pairs, recommendation(pairs))]
        self.assertEqual([(["r1"], 16), (["r2"], 41)], links)
