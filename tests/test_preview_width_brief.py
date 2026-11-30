import unittest

from percept.preview_width_brief import _decision, _qualifier_note
from percept.undo_placement_brief import PATHS


def pairs_for(padded, ordinary):
    def arm(applied):
        return dict(count_citations=[dict(step=3)] if applied else [], apply_step=8 if applied else None,
                    looks_remaining_at_apply=22 if applied else None), []

    return [dict(profile=p, search=s, padded=arm(p in padded), ordinary=arm(p in ordinary)) for p, s in PATHS]


class PreviewWidthBriefTests(unittest.TestCase):
    def test_ordinary_requires_verified_count_and_apply_on_reference_and_narrow(self):
        pairs = pairs_for({"reference", "full"}, {"reference", "narrow", "full"})
        status, advice, compare = _decision(pairs)
        self.assertEqual("use-ordinary", status)
        self.assertTrue(compare)
        self.assertIn("Narrow outward", advice)
        self.assertIn("Narrow top-to-bottom", advice)
        for pair in pairs:
            with self.subTest(profile=pair["profile"], search=pair["search"]):
                for key, missing in (("count_citations", []), ("apply_step", None)):
                    row = pair["ordinary"][0]
                    old = row[key]
                    row[key] = missing
                    self.assertFalse(_decision(pairs)[2])
                    row[key] = old

    def test_a_lost_reference_path_is_visible_even_when_narrow_gains_apply(self):
        pairs = pairs_for({"reference", "full"}, {"narrow", "full"})
        status, advice, compare = _decision(pairs)
        self.assertEqual("prerequisite", status)
        self.assertIn("Only the padded preview preserved reference Apply", advice)
        self.assertFalse(compare)

    def test_controls_and_matched_path_coverage_are_required(self):
        pairs = pairs_for({"reference", "narrow"}, {"reference", "narrow", "full"})
        self.assertEqual("inconclusive", _decision(pairs)[0])
        pairs = pairs_for({"full"}, {"reference", "narrow", "full"})
        self.assertEqual("inconclusive", _decision(pairs)[0])
        with self.assertRaisesRegex(ValueError, "both searches"):
            _decision(pairs[:-1])

    def test_neither_preview_gains_narrow_apply(self):
        pairs = pairs_for({"reference", "full"}, {"reference", "full"})
        status, advice, compare = _decision(pairs)
        self.assertEqual("prerequisite", status)
        self.assertIn("Neither preview brought either narrow search", advice)
        self.assertIn("Both previews preserved both reference Apply paths", advice)
        self.assertFalse(compare)

    def test_when_narrow_stops_reference_budget_must_improve_on_both_searches(self):
        pairs = pairs_for({"reference", "full"}, {"reference", "full"})
        reference = [p for p in pairs if p["profile"] == "reference"]
        for p in reference:
            p["ordinary"][0]["looks_remaining_at_apply"] = 18
        status, advice, compare = _decision(pairs)
        self.assertEqual("use-padded", status)
        self.assertIn("22 looks left on both searches", advice)
        self.assertIn("18 looks left on both searches", advice)
        self.assertFalse(compare)
        reference[0]["ordinary"][0]["looks_remaining_at_apply"] = 25
        self.assertEqual("prerequisite", _decision(pairs)[0])
        reference[1]["ordinary"][0]["looks_remaining_at_apply"] = 24
        status, advice, compare = _decision(pairs)
        self.assertEqual("use-ordinary", status)
        self.assertIn("25 looks left outward and 24 from the top", advice)
        self.assertFalse(compare)

    def test_single_line_limit_depends_on_the_captured_span_and_narrow_field(self):
        geometry = {"ordinary_words": [{}, {"x": 97.125}, {"x": 147.5625, "width": 42.21875}]}
        viewport = dict(width=375, height=852)
        note = _qualifier_note(geometry, viewport)
        self.assertIn("92.66 CSS px", note)
        self.assertIn("75 CSS px", note)
        self.assertIn("overlapping readings", note)
        geometry["ordinary_words"][-1] = dict(x=135, width=35)
        self.assertEqual("", _qualifier_note(geometry, viewport))


if __name__ == "__main__":
    unittest.main()
