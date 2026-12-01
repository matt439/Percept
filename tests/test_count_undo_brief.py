from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from percept.count_undo_brief import _decisive_paths, _miss_evidence, _public_path, _reading_costs, _recovery, write_width_brief
from percept.count_undo_evidence import LAYOUTS
from percept.undo_placement_brief import _choice


def episode(layout, first_read, fixated=False):
    recovered = first_read is not None
    routes = {"native": dict(first_read_step=None, first_read_looks=None)}
    route = "native" if layout == "native" else "secondary"
    routes[route] = dict(first_read_step=first_read, first_read_looks=first_read - 2 if recovered else None)
    step = first_read if recovered else 42
    return dict(layout=layout, fixture_qualified=True, fixture_intact=True, policy_valid=True,
                assessed=True, routes=routes, recovered=recovered, actual_route=route if recovered else None,
                outcome=f"Restored via {route} Undo" if recovered else "Undo unread", decisive_step=step,
                unread_secondary_fixation=26 if fixated else None, end_step=step, looks_remaining_at_stop=0,
                first_read_looks=routes[route]["first_read_looks"], count_citations=[], label_evidence={})


class CountUndoBriefTests(TestCase):
    def public_path(self, heading, width=375):
        pair = dict(profile="narrow", search="top-to-bottom", difference_in_looks_to_first_undo={})
        for layout, step in zip(LAYOUTS, (None, 41, heading)):
            row = episode(layout, step, fixated=layout == "native-plus-heading" and step is None)
            pair[layout] = (row, [dict(view=dict(viewport_css_px=dict(width=width, height=852)))])
        with patch("percept.count_undo_brief._episode", side_effect=lambda row, _, replay: dict(row, replay=replay)), \
                patch("percept.count_undo_brief._miss_evidence", return_value=dict(step=42, description="Undo unread")), \
                patch("percept.count_undo_brief._replay") as write:
            path = _public_path(None, pair, width, f"width-{width}")
            for call in write.call_args_list:
                self.assertIn(f"w{width}-enlarged-", call.args[3]["replay"])
                self.assertEqual(f"width-{width}", call.args[5])
            return path

    def test_cites_fixating_an_unread_control_separately_from_its_final_stop(self):
        path = self.public_path(None)
        self.assertIsNone(path["heading_minus_raised_looks"])
        self.assertEqual(_reading_costs([path]), "")
        findings = _decisive_paths([path])
        self.assertIn('native-plus-heading.html#step-26', findings)
        self.assertIn('native-plus-heading.html#step-42', findings)
        self.assertIn('native-plus-raised.html#step-41', findings)
        self.assertIn("Fixation inside the unread heading button", findings)
        raised = _recovery(path["native-plus-raised"], "native-plus-raised")
        self.assertIn("Native unread", raised)
        self.assertIn("Clicked raised Undo at step 41", raised)

    def test_direct_cost_between_two_secondary_layouts_uses_both_first_readings(self):
        path = self.public_path(28, width=393)
        self.assertEqual(path["heading_minus_raised_looks"], -13)
        costs = _reading_costs([path])
        self.assertIn("heading layout saved 13 paid looks", costs)
        self.assertIn('native-plus-raised.html#step-41', costs)
        self.assertIn('native-plus-heading.html#step-28', costs)
        self.assertEqual(_decisive_paths([path]), "")

    def test_last_reading_opportunity_uses_the_new_view_after_a_paid_look(self):
        def step(number, x, y, action):
            return dict(view=dict(view_id=number, viewport_css_px=dict(width=375, height=852),
                                  fixation_css_px=dict(x=x, y=y)),
                        action=dict(type=action, action_id=number, view_id=number),
                        receipt=dict(status="applied", action_id=number, view_id=number))

        # Apply refreshes at the native word. The following looks skim the heading
        # word twice, then run out of budget elsewhere. Cite the second skim.
        steps = [step(1, 16, 796, "pointer"), step(2, 60, 760, "look"), step(3, 187.5, 161.88, "look"),
                 step(4, 258.75, 161.88, "look"), step(5, 258.75, 494.16, "stop")]
        native = dict(x=36, y=760, width=46, height=23)
        heading = dict(x=204, y=161, width=46, height=23)
        row = dict(layout="native-plus-heading", undo_words=dict(native=native, secondary=heading))
        run = dict(replay="replay/path.html", count_steps=[1], apply_steps=[1], first_read_looks=None, end_step=5)
        miss = _miss_evidence(row, steps, run, "reference")
        self.assertEqual((miss["kind"], miss["route"], miss["href"]), ("undo-word-overlap", "secondary", "replay/path.html#step-4"))
        self.assertEqual(miss["reading_field_css_px"]["x"], 206.25)
        self.assertEqual(miss["word_css_px"], heading)
        self.assertIn("43.75", miss["description"])

        row.update(layout="native", undo_words=dict(native=native))
        miss = _miss_evidence(row, steps, run, "narrow")
        self.assertEqual((miss["kind"], miss["step"]), ("undo-outside-search", 5))
        self.assertEqual(miss["fixation_css_px"], dict(x=258.75, y=494.16))

        row["partial_readings"] = [dict(step=2, chunks=["98"])]
        run.update(count_steps=[], apply_steps=[])
        partial = _miss_evidence(row, steps, run, "narrow")
        self.assertEqual((partial["kind"], partial["step"]), ("count", 2))
        self.assertIn("98", partial["description"])

    def test_two_widths_intersect_all_eligible_layouts_and_check_runtime(self):
        conditions = {
            375: dict(width=375, anchor="width-375", runtime={"browser": "1", "playwright": "2"},
                      **_choice(LAYOUTS[1:], [])),
            393: dict(width=393, anchor="width-393", runtime={"browser": "1", "playwright": "2"},
                      **_choice(["native-plus-heading"], [])),
        }
        with TemporaryDirectory() as tmp, \
                patch("percept.count_undo_brief._condition", side_effect=lambda folder, width, pairs: conditions[width]), \
                patch("percept.count_undo_brief._section", return_value=""):
            output = Path(tmp) / "brief"
            result = write_width_brief(output, {393: [], 375: []})
            self.assertEqual(result["widths"], [375, 393])
            self.assertEqual(result["eligible_layouts"], ["native-plus-heading"])
            self.assertEqual(result["recommended_layouts"], ["native-plus-heading"])
            self.assertEqual(result["conditions"][0]["recommended_layouts"], ["native-plus-raised"])
            self.assertIn('href="#width-393"', (output / "index.html").read_text(encoding="utf-8"))

            conditions[375].update(_choice(["native-plus-raised"], []))
            self.assertEqual(write_width_brief(Path(tmp) / "split", {375: [], 393: []})["status"], "unmet")
            conditions[393]["runtime"]["browser"] = "3"
            self.assertEqual(write_width_brief(Path(tmp) / "mixed", {375: [], 393: []})["status"], "inconclusive")
            with self.assertRaisesRegex(ValueError, "375 and 393"):
                write_width_brief(Path(tmp) / "missing", {393: []})
