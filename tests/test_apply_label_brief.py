import unittest

from percept.apply_label_brief import _cell, _decision
from percept.undo_placement_brief import PATHS


class ApplyLabelBriefTests(unittest.TestCase):
    def test_choice_uses_count_and_independent_draft_change_on_both_searches(self):
        def arm(applied):
            return dict(count_citations=[{"step": 1}], label_evidence={"draft_changed": applied})

        pairs = [dict(profile=profile, search=search, ordinary=arm(profile != "narrow"), short=arm(True))
                 for profile, search in PATHS]
        self.assertEqual("use-short", _decision(pairs)[0])
        for pair in pairs:
            for key in ("count", "change"):
                with self.subTest(profile=pair["profile"], search=pair["search"], missing=key):
                    pair["short"] = arm(key == "count")
                    if key == "count":
                        pair["short"]["count_citations"] = []
                    expected = "partial-gain" if pair["profile"] == "narrow" else "inconclusive"
                    self.assertEqual(expected, _decision(pairs)[0])
                    pair["short"] = arm(True)

    def test_partial_button_words_link_to_the_missed_click_and_final_budget(self):
        run = dict(replay="replay/example.html", end_step=41, assessed=False, looks_remaining_at_stop=0,
                   count_citations=[dict(step=40, chunks=["slots"])], label_evidence=dict(
                       observations=[dict(step=41, chunks=["this"])], first_read_step=None,
                       click=None, draft_changed=False))
        html = _cell(run)
        self.assertIn('href="replay/example.html#step-41">“this”', html)
        self.assertIn("No Apply click", html)
        self.assertIn("Draft unchanged", html)
        self.assertIn("Stopped with 0 looks left", html)

    def test_word_read_click_recipient_and_draft_change_are_shown_separately(self):
        run = dict(replay="replay/example.html", assessed=True, looks_remaining_at_apply=0,
                   count_citations=[dict(step=40, chunks=["slots"])], decisive_step=42, outcome="Undo unread",
                   label_evidence=dict(observations=[dict(step=41, chunks=["Apply"])], first_read_step=41,
                                       click=dict(step=41, recipient="draft-apply"), draft_changed=True))
        html = _cell(run)
        self.assertIn('href="replay/example.html#step-41">“Apply”', html)
        self.assertIn('href="replay/example.html#step-41">Click reached the draft button', html)
        self.assertIn("Draft change verified · 0 looks left at Apply", html)
        self.assertIn('href="replay/example.html#step-42">Undo unread', html)


if __name__ == "__main__":
    unittest.main()
