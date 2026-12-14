from copy import deepcopy
import unittest

from percept.auradream_caption_search_evidence import SEARCH_ORDERS, _row_steps, caption_search_decision


def box(x, width):
    return dict(x=x, y=50, width=width, height=12)


def row_view(follow=True):
    harbour = dict(observed_text_chunks=["Harbour"], bounds_css_px=box(10, 50), geometry_quality="rounded",
                   reading_availability="readable_now", perceived_affordance="text_block")
    neighbour = dict(harbour, observed_text_chunks=None, bounds_css_px=box(90, 20), reading_availability="look_again")
    view = dict(view_id="v2", observed_regions=[harbour, neighbour], geometry_grid_css_px=4,
                budgets=dict(looks_remaining=23))
    point = dict(x=100 if follow else 5, y=56)
    action = dict(type="look", point_css_px=point, action_id="a2", view_id="v2")
    receipt = dict(status="applied", action_id="a2", view_id="v2", new_view_id="v3")
    steps = [{}, dict(view=view, action=action, receipt=receipt),
             dict(view=dict(view_id="v3", fixation_css_px=point, budgets=dict(looks_remaining=22)))]
    samples = [dict(caption="Harbour", word=box(12, 42)), dict(caption="Lighthouse", word=box(92, 65))]
    return steps, samples


def measured_pairs():
    pairs = []
    for scenario in SEARCH_ORDERS:
        first = scenario == "gallery-caption-search"
        for strategy in ("coverage", "caption-row"):
            restored = first or strategy == "caption-row"
            row = dict(layout="caption-below", budgets=dict(looks_remaining=40), seed=0, start_sha256=scenario,
                       original_box=box(35, 55), displacement_css_px=dict(x=0, y=0),
                       history_inputs=dict(rendering=dict(name="default", scale=1, viewport=dict(width=960, height=720))),
                       bin_entry_step=5, first_read_step=(18 if first else 19) if restored else None,
                       first_read_looks=16 if restored else None, verified_success=restored,
                       row_cue_step=None if first else 18, row_look_step=18 if restored and not first else None,
                       first_selection=dict(image="Lighthouse", route="thumbnail", step=20) if restored else None,
                       final_images=dict(gallery=["Lighthouse"] if restored else [],
                                         bin=["Harbour"] if restored else ["Harbour", "Lighthouse"]),
                       restore_step=23 if restored else None, terminal_step=24 if restored else 42)
            action = dict(deepcopy(row), layout="caption-action")
            if restored:
                action["first_selection"].update(route="caption", step=row["first_read_step"])
            pairs.append((len(pairs) + 1, dict(scenario=scenario, profile="reference", comparable=True,
                                               scan_strategy=strategy, baseline=row, candidate_run=action)))
    return pairs


class CaptionSearchEvidenceTest(unittest.TestCase):
    def test_unread_neighbour_and_paid_look_have_separate_witnesses(self):
        for followed in (False, True):
            steps, samples = row_view(followed)
            self.assertEqual((2, 2 if followed else None), _row_steps(steps, 1, 3, samples))
        steps[2]["view"]["budgets"]["looks_remaining"] = 23
        with self.assertRaisesRegex(ValueError, "charged"):
            _row_steps(steps, 1, 3, samples)

    def test_unrelated_geometry_and_already_read_regions_are_not_evidence(self):
        for changed in (dict(bounds_css_px=box(175, 30)),
                        dict(observed_text_chunks=["Lighthouse"], reading_availability="readable_now"),
                        dict(geometry_quality="uncertain")):
            with self.subTest(changed=changed):
                steps, samples = row_view()
                steps[1]["view"]["observed_regions"][1].update(changed)
                self.assertEqual((None, None), _row_steps(steps, 1, 3, samples))

    def test_matched_gain_and_preservation_on_both_layouts_links_to_actual_searches(self):
        html = caption_search_decision(measured_pairs())
        self.assertIn("Use the caption-row search for this task on both layouts", html)
        for side in ("baseline", "candidate"):
            self.assertIn(f'href="#pair-3-{side}-18">Read Harbour', html)
            self.assertIn(f'href="#pair-4-{side}-18">Looked at the unread neighbour', html)
            self.assertIn(f'href="#pair-4-{side}-19">Read Lighthouse', html)
        self.assertIn('href="#pair-4-candidate-19">First opened Lighthouse via caption', html)

    def test_second_image_gain_requires_preservation_and_direct_read_after_the_look(self):
        for change in (dict(verified_success=False), dict(first_selection=dict(image="Harbour", route="caption", step=19))):
            pairs = measured_pairs()
            pairs[1][1]["baseline"].update(change)
            self.assertIn("clickable name layout gained", caption_search_decision(pairs))
        pairs = measured_pairs()
        for field in ("baseline", "candidate_run"):
            pairs[-1][1][field]["row_look_step"] = 17
        self.assertIn("did not demonstrate", caption_search_decision(pairs))

    def test_subsets_unqualified_layouts_or_mismatched_conditions_block_advice(self):
        def short_budget(pairs):
            for _, p in pairs:
                for field in ("baseline", "candidate_run"):
                    p[field]["budgets"]["looks_remaining"] = 30

        def changed_viewport(pairs):
            for _, p in pairs:
                for field in ("baseline", "candidate_run"):
                    p[field]["history_inputs"]["rendering"]["viewport"]["width"] = 375

        for change in (lambda p: p.pop(), lambda p: p[-1][1].update(comparable=False),
                       lambda p: p[-1][1]["baseline"].update(start_sha256="changed"), short_budget, changed_viewport):
            pairs = measured_pairs()
            change(pairs)
            self.assertIn("needs matched, qualified 40-look comparisons", caption_search_decision(pairs))
