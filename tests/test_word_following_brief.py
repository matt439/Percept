import unittest

from percept.undo_placement_brief import PATHS
from percept.word_following_brief import CURRENT, PROPOSED, _reader_cell, _reader_decision, placement_eligible, write_brief


def paths():
    def arm(applied):
        return dict(count_citations=[dict(step=4)] if applied else [], apply_step=7 if applied else None), []

    return [dict(profile=p, search=s, **{CURRENT: arm(p != "narrow"), PROPOSED: arm(True)})
            for p, s in PATHS]


class WordFollowingBriefTests(unittest.TestCase):
    def test_placement_requires_verified_count_and_apply_on_all_paths_and_matched_controls(self):
        pairs = paths()
        self.assertTrue(placement_eligible(pairs))
        for p in pairs:
            for reader in (CURRENT, PROPOSED):
                if reader == CURRENT and p["profile"] == "narrow":
                    continue
                for field, empty in (("count_citations", []), ("apply_step", None)):
                    with self.subTest(profile=p["profile"], search=p["search"], reader=reader, field=field):
                        row = p[reader][0]
                        saved = row[field]
                        row[field] = empty
                        self.assertFalse(placement_eligible(pairs))
                        row[field] = saved
        with self.assertRaisesRegex(ValueError, "both searches"):
            placement_eligible(pairs[:-1] + [pairs[0]])
        with self.assertRaisesRegex(ValueError, "placement comparison"):
            write_brief("unused", pairs, placement=None)

    def test_reader_decision_distinguishes_an_unverified_count_from_a_missed_click(self):
        pairs = paths()
        narrow = [p for p in pairs if p["profile"] == "narrow"]
        narrow[0][PROPOSED][0]["apply_step"] = None
        narrow[1][PROPOSED][0]["count_citations"] = []
        status, advice = _reader_decision(pairs)
        self.assertEqual("prerequisite", status)
        self.assertIn("Narrow outward verified the count but stopped before Apply", advice)
        self.assertIn("Narrow top-to-bottom applied the draft without a verified count", advice)

    def test_rejected_claim_links_the_submission_and_observed_fragments(self):
        run = dict(replay="replay/reader.html", end_step=30, count_citations=[], partial_readings=[],
                   assessed=False, apply_step=None, looks_remaining_at_stop=0,
                   rejected_claims=[dict(value=23, reason="Unrelated <labels>",
                                         citations=[dict(step=12, chunks=["open"]), dict(step=14, chunks=["slots"])])])
        cell = _reader_cell(run)
        for n in (12, 14, 30):
            self.assertIn(f'href="replay/reader.html#step-{n}"', cell)
        self.assertIn("Rejected answer 23", cell)
        self.assertIn("Unrelated &lt;labels&gt;", cell)
        self.assertNotIn("Count verified", cell)


if __name__ == "__main__":
    unittest.main()
