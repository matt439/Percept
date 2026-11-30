from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.undo_placement_brief import CONDITIONS, LAYOUT_NAMES, PATHS, _choice, _condition, _section, write_brief


class PlacementBriefTests(unittest.TestCase):
    def test_all_four_conditions_can_share_a_design_they_do_not_each_prefer(self):
        # Default keeps the existing raised button on a tie. Only the heading
        # works at enlarged text. The heading still meets both requirements.
        results = []
        for width, rendering in CONDITIONS:
            layouts = ["native-plus-heading"]
            if rendering == "default":
                layouts.append("native-plus-raised")
            choice = _choice(layouts, [])
            self.assertEqual(choice["recommended_layouts"], [
                "native-plus-raised" if rendering == "default" else "native-plus-heading"])
            results.append(dict(width=width, rendering=rendering, anchor=f"c{width}-{rendering}",
                                runtime=dict(browser="158", playwright="1.65"), **choice))
        with TemporaryDirectory() as tmp, patch("percept.undo_placement_brief._condition",
                side_effect=lambda folder, summary: summary), patch("percept.undo_placement_brief._section", return_value=""):
            result = write_brief(Path(tmp) / "result", results)
            self.assertEqual(result["combined"]["recommended_layouts"], ["native-plus-heading"])
            results[-1]["runtime"] = dict(browser="157", playwright="1.65")
            changed = write_brief(Path(tmp) / "mixed", results)
            self.assertEqual(changed["combined"]["status"], "inconclusive")

    def test_missing_condition_or_failed_control_withholds_cross_condition_choice(self):
        self.assertEqual(_choice(LAYOUT_NAMES, ["An authoring control failed."])["recommended_layouts"], [])
        with TemporaryDirectory() as tmp:
            self.assertEqual(write_brief(Path(tmp) / "empty", [])["combined"]["status"], "inconclusive")

    def test_each_new_placement_is_returned_in_a_qualified_tie(self):
        layouts = ["native-plus-row", "native-plus-heading"]
        self.assertCountEqual(_choice(layouts, [])["recommended_layouts"], layouts)
        self.assertEqual(_choice(["native", *layouts], [])["recommended_layouts"], ["native"])
        self.assertEqual(_choice([], [])["status"], "unmet")

    def test_authoring_controls_qualify_when_even_full_view_stops_before_apply(self):
        traces, pairs = {}, []
        fragments = ["1 of 99 cards outside the command zone. 98", "open slots (38 lands, 60 spells)."]

        def row(profile, search, layout, control=None):
            directory = f"{profile}-{search}-{layout}-{control}"
            traces[directory] = [dict(view=dict(viewport_css_px=dict(width=375, height=852),
                                                observed_regions=[dict(observed_text_chunks=fragments)]))]
            routes = {"native": dict(first_read_step=None)}
            if layout != "native" and control != "broken":
                routes["secondary"] = dict(first_read_step=None)
            return dict(directory=directory, layout=layout, browser_version="158", playwright_version="1.65",
                        fixture_intact=True, fixture_qualified=control != "broken", expected_treatment_missing=control == "broken",
                        policy_valid=True, policy_passed=False, actual_route=None, routes=routes, first_read_looks=None,
                        assessed=False, recovered=False, reached=False, count_steps=[], apply_steps=[], end_step=41,
                        decisive_step=41, outcome="No supported count")

        def pair(profile, search, layout, control=None):
            return dict(profile=profile, scan_strategy=search, candidate=layout, control=control, rendering="default",
                        matched_search_through_apply=True, comparable=control != "broken", observed_look_delta=None,
                        control_expectation_met=True if control else None, baseline=row(profile, search, "native"),
                        candidate_run=row(profile, search, layout, control))

        for profile, search in PATHS:
            pairs.extend(pair(profile, search, layout) for layout in LAYOUT_NAMES if layout != "native")
        pairs.extend((pair("full", "coverage", "native", "unchanged"),
                      pair("full", "coverage", "native-plus-heading", "broken")))
        summary = dict(width=375, rendering="default", reader="standard", pairs=pairs, traces=traces, stable_inputs=True)
        with patch("percept.undo_placement_brief._episode",
                   side_effect=lambda row, steps, dst: dict(row, replay=dst)), patch(
                "percept.undo_placement_brief._replay"), patch("percept.undo_placement_brief._same_search", return_value=True):
            result = _condition(None, summary)
            self.assertEqual(result["status"], "prerequisite")
            self.assertFalse(result["full_control_passed"])
            self.assertEqual(result["ruled_out_after_apply"], [])
            self.assertEqual((result["qualified_fixtures"], result["intact_fixtures"]), (25, 26))
            self.assertTrue(all(c["met"] for c in result["controls"].values()))
            page = _section(result)
            self.assertIn("baseline policy missed", page)
            self.assertIn("candidate fixture failed placement qualification, policy missed", page)
            self.assertIn("Full structured recovery checks missed.", page)
            for fragment in fragments:
                self.assertIn(fragment, page)
            for step in (1, 41):
                self.assertIn(f'w375-default-full-coverage-native.html#step-{step}', page)
            pairs[-1]["candidate_run"]["expected_treatment_missing"] = False
            invalid = _condition(None, summary)
            self.assertFalse(invalid["controls"]["broken"]["met"])
            self.assertEqual(invalid["status"], "inconclusive")

    def test_qualified_post_apply_misses_can_rule_out_every_placement_despite_a_preview_miss(self):
        conditions = [dict(width=w, rendering=r, anchor=f"c{w}-{r}", runtime=dict(browser="158", playwright="1.65"),
                           ruled_out_after_apply=[], **_choice([], [])) for w, r in CONDITIONS]
        conditions[1]["ruled_out_after_apply"] = list(LAYOUT_NAMES)
        conditions[2]["status"] = "prerequisite"
        with TemporaryDirectory() as tmp, patch("percept.undo_placement_brief._condition",
                side_effect=lambda _, c: c), patch("percept.undo_placement_brief._section", return_value=""):
            combined = write_brief(Path(tmp) / "report", conditions)["combined"]
            self.assertEqual(combined["status"], "unmet")
            self.assertIn("missed a required recovery after Apply at 393 px · 125% text", combined["recommendation"])
