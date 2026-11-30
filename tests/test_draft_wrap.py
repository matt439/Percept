import unittest
from unittest.mock import patch

from percept.draft_wrap import decision_findings, qualified_route_preview, recommendation, status_words


class DraftWrapEvidenceTests(unittest.TestCase):
    def test_reflow_is_an_outcome_at_the_second_width_and_padding_is_still_required(self):
        # This synthetic status folds after "98". The frozen treatment is identical.
        def sample(points, padding):
            words = [dict(text=text, x=x, y=y, width=20, height=24)
                     for text, (x, y) in zip(("98", "open", "slots"), points)]
            measured = dict(font="20px test", font_css_px=20, words=words,
                            padding_inline_css_px=padding, padding_inline_end_css_px=padding,
                            content_width_css_px=343 - 2 * padding)
            scene = dict(width=375, height=852, dpr=2, text=[dict(source_node=5, words=[
                dict(text=w["text"], source_index=i, box={k: w[k] for k in ("x", "y", "width", "height")})
                for i, w in enumerate(words)])])
            return measured, scene

        before, original = sample([(140, 40), (170, 40), (200, 40)], 0)
        after, capture = sample([(200, 40), (76, 70), (106, 70)], 60)
        proof = dict(layout="after-open", original=before, actual=after, qualified=True)
        summary = dict(draft_wrap={"preview": proof, "route-proof-native-preview": proof},
                       treatment=dict(route_probes={"native": {}}))
        files = {"draft-wrap-original.json": original, "preview.json": capture,
                 "route-proof-native-preview.json": capture, "summary.json": summary}
        with patch("percept.draft_wrap.read", side_effect=lambda directory, name: files[name]):
            result = qualified_route_preview(".", 375)
            self.assertEqual(["98", "open slots"], result["actual_lines"])
            after["padding_inline_end_css_px"] = 0
            with self.assertRaisesRegex(ValueError, "padding"):
                qualified_route_preview(".", 375)
            after["padding_inline_end_css_px"] = 60
            original["width"] = capture["width"] = 393
            with self.assertRaisesRegex(ValueError, "status lines"):
                qualified_route_preview(".", 393)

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
