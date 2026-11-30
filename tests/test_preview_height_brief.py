import unittest

from percept.preview_height_brief import _cell, compare_recovery
from percept.undo_placement_brief import PATHS


class PreviewHeightBriefTests(unittest.TestCase):
    def test_comparing_recovery_requires_a_narrow_gain_and_preserved_reference_and_full_apply(self):
        def arm(applied):
            return (dict(count_citations=[dict(step=6)] if applied else [],
                         apply_step=8 if applied else None), [])

        pairs = [dict(profile=p, search=s, baseline=arm(p != "narrow"), higher=arm(True)) for p, s in PATHS]
        self.assertTrue(compare_recovery(pairs))
        for pair in pairs:
            with self.subTest(profile=pair["profile"], search=pair["search"]):
                for field, missing in (("count_citations", []), ("apply_step", None)):
                    row = pair["higher"][0]
                    before = row[field]
                    row[field] = missing
                    self.assertFalse(compare_recovery(pairs))
                    row[field] = before
                if pair["profile"] != "narrow":
                    pair["baseline"] = arm(False)
                    self.assertFalse(compare_recovery(pairs))
                    pair["baseline"] = arm(True)
        for pair in pairs:
            pair["baseline"] = arm(True)
        self.assertFalse(compare_recovery(pairs))
        with self.assertRaisesRegex(ValueError, "both searches"):
            compare_recovery(pairs[:-1])

    def test_partial_reading_and_zero_remaining_looks_link_to_the_observed_steps(self):
        cell = _cell(dict(replay="replay/higher.html", count_citations=[], apply_step=None, end_step=41,
                          looks_remaining_at_stop=0, partial_readings=[dict(step=37, chunks=["98 <slots>"])]))
        self.assertIn('replay/higher.html#step-37', cell)
        self.assertIn('98 &lt;slots&gt;', cell)
        self.assertIn('replay/higher.html#step-41', cell)
        self.assertIn("Partial reading", cell)
        self.assertIn("0 looks left", cell)
        self.assertNotIn("Count verified", cell)

    def test_verified_apply_reports_the_budget_at_the_click(self):
        cell = _cell(dict(replay="replay/baseline.html", count_citations=[
            dict(step=15, chunks=["98 open"]), dict(step=17, chunks=["slots"])],
            apply_step=19, looks_remaining_at_apply=22, looks_remaining_at_stop=0))
        for step in (15, 17, 19):
            self.assertIn(f"replay/baseline.html#step-{step}", cell)
        self.assertIn("Count verified", cell)
        self.assertIn("22 looks left", cell)
        self.assertNotIn("0 looks left", cell)
