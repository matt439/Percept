import unittest

from percept.auradream_caption_report import (
    ROW_PLACEMENT_ORDERS, _action_advice, _action_cell, caption_decision, caption_row_placement_decision,
)


class GalleryCaptionDecisionTest(unittest.TestCase):
    def pairs(self, first, second):
        pairs = []
        for order, result in (("gallery-captions", first), ("gallery-captions-reversed", second)):
            for profile, (native, below) in (("reference", result), ("full", (False, False))):
                pair = {"scenario": order, "profile": profile,
                        "outcome": "unchanged" if native == below else "gained" if below else "lost",
                        "baseline": {"verified_success": native, "first_read_step": 2 if native else None},
                        "candidate_run": {"verified_success": below, "first_read_step": 3 if below else None}}
                pairs.append((len(pairs) + 1, pair))
        return pairs

    def test_gain_without_selective_restoration_in_reverse_order_is_insufficient(self):
        result = caption_decision(self.pairs((False, True), (False, False)))
        self.assertIn("choice remains open", result)
        self.assertIn('href="#pair-1-candidate-3"', result)

    def test_gain_with_other_order_verified_and_all_conditions_present_can_choose(self):
        pairs = self.pairs((False, True), (True, True))
        self.assertIn("Put the captions below", caption_decision(pairs))
        self.assertIn("needs qualified", caption_decision(pairs[:-1]))

    def test_opposing_gains_preserve_the_tradeoff(self):
        self.assertIn("Each caption layout loses", caption_decision(self.pairs((False, True), (True, False))))

    def test_clickable_name_needs_recovery_in_both_orders_for_the_gaining_search(self):
        def adapted(first, second):
            pairs = self.pairs(first, second)
            for _, row in pairs:
                row.update(scenario=row["scenario"].replace("gallery-captions", "gallery-caption-action"),
                           comparable=True)
            return pairs
        self.assertIn("still missed", _action_advice(adapted((False, True), (False, False))))
        self.assertIn("Make the image names clickable", _action_advice(adapted((True, True), (False, True))))
        self.assertIn("needs qualified", _action_advice(adapted((True, True), (False, True))[:-1]))

    def test_missed_bin_and_wrong_first_image_have_distinct_step_citations(self):
        run = dict(verified_success=False, bin_entry_step=None, terminal_step=41,
                   final_images={"gallery": [], "bin": ["Lighthouse", "Harbour"]})
        self.assertIn('href="#pair-2-baseline-41">Stopped before entering Bin', _action_cell(2, "baseline", run))
        run.update(bin_entry_step=5, first_read_step=None, first_selection=dict(image="Harbour", route="caption", step=19),
                   restore_step=None)
        cell = _action_cell(2, "candidate", run)
        self.assertIn('href="#pair-2-candidate-19">First opened Harbour via caption', cell)
        self.assertIn("Lighthouse unread", cell)


class CaptionRowPlacementTest(unittest.TestCase):
    def comparison(self, first=(False, True), second=(False, True)):
        pairs = []
        for number, (order, outcomes) in enumerate(zip(ROW_PLACEMENT_ORDERS, (first, second)), 1):
            pair = dict(scenario=order, profile="reference", scan_strategy="caption-row", rendering="default",
                        comparable=True)
            for key, layout, success in zip(("baseline", "candidate_run"), ("native", "caption-below"), outcomes):
                pair[key] = dict(
                    layout=layout, verified_success=success, start_sha256=order, seed=0, original_box=dict(x=100),
                    history_inputs=dict(rendering=dict(name="default", scale=1, viewport=dict(width=960, height=720))),
                    budgets=dict(looks_remaining=40), bin_entry_step=5, first_read_looks=17 if success else None,
                    first_read_step=19 if success else None, restore_step=23 if success else None,
                    first_selection=dict(image="Lighthouse", route="thumbnail", step=20) if success else None,
                    final_images=dict(gallery=["Lighthouse"] if success else [],
                                      bin=["Harbour"] if success else ["Lighthouse", "Harbour"]),
                    looks=20 if success else 40, terminal_step=24 if success else 42)
            pairs.append((number, pair))
        return pairs

    def test_both_layout_choices_require_gain_and_success_in_both_orders(self):
        for first, second, expected in (
                ((False, True), (True, True), "Put the captions below"),
                ((True, True), (True, False), "Keep the overlaid captions"),
                ((False, True), (True, False), "Each placement restores"),
                ((False, True), (False, False), "still misses the other required order"),
                ((True, True), (False, False), "same selective restoration outcomes")):
            with self.subTest(first=first, second=second):
                self.assertIn(expected, caption_row_placement_decision(self.comparison(first, second)))

    def test_exact_steps_distinguish_reading_click_restoration_and_exhaustion(self):
        html = caption_row_placement_decision(self.comparison())
        for step, label in ((19, "Read Lighthouse after 17 looks"), (20, "First opened Lighthouse via thumbnail"),
                            (23, "Restored only Lighthouse"), (24, "20 looks in total")):
            self.assertIn(f'href="#pair-2-candidate-{step}">{label}', html)
        self.assertIn('href="#pair-2-baseline-42">No image opened', html)
        self.assertIn('href="#pair-2-baseline-42">40 looks in total', html)
        self.assertIn("Gallery · Lighthouse. Bin · Harbour.", html)
        self.assertIn("Gallery · empty. Bin · Lighthouse, Harbour.", html)

    def test_preference_withheld_for_changed_unqualified_or_incomplete_conditions(self):
        def wrong_field(p):
            for field in ("baseline", "candidate_run"):
                p[field]["history_inputs"]["rendering"]["viewport"]["width"] = 375

        def reduced_budget(p):
            for field in ("baseline", "candidate_run"):
                p[field]["budgets"]["looks_remaining"] = 30

        for change in (lambda p: p.update(comparable=False), lambda p: p.update(scan_strategy="coverage"),
                       lambda p: p["candidate_run"].update(start_sha256="another start"), reduced_budget, wrong_field):
            pairs = self.comparison()
            change(pairs[1][1])
            self.assertIn("needs qualified, matched", caption_row_placement_decision(pairs))
        self.assertIn("needs qualified, matched", caption_row_placement_decision(self.comparison()[:1]))
        repeated = self.comparison()[:1] * 2
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            caption_row_placement_decision(repeated)
