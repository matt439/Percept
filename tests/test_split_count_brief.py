import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.core import ROOT
from percept.split_count_brief import _compatibility_section, _cost_section, _heading_raised_costs, write_brief
from percept.suite_matrix import _digest
from percept.undo_placement_brief import PATHS, _condition


def native_preview():
    examples = ROOT / "contracts" / "examples"
    def example(name):
        return json.loads((examples / f"{name}.illustrative.json").read_text(encoding="utf-8"))
    view = example("view")
    view["viewport_css_px"]["width"] = 375
    steps = [dict(view=view, action=example("action-stop"), receipt=example("action-result"))]
    row = dict(layout="native", fixture_qualified=True, fixture_intact=True, policy_valid=True,
               projected_trace_sha256=_digest(steps), milestones=[dict(steps=[], verified=False) for _ in range(4)],
               routes={"native": dict(activation_step=None, first_read_step=None, first_read_looks=None)},
               looks=0, first_read_looks=None, verified_success=False, treatment_reached=False,
               original_box=None, displacement_css_px=None)
    return dict(paths=[dict(profile=p, search=s, steps=steps, row=row) for p, s in PATHS])


class SplitCountBriefTests(unittest.TestCase):
    def test_prerequisite_result_cites_every_native_trace_without_inventing_a_placement(self):
        compatibility = dict(matched=True, reader="split-count", episodes=24, steps=53, comparisons=[])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "portable"
            decision = write_brief(folder, None, compatibility, native_preview())
            self.assertEqual(decision["status"], "prerequisite")
            self.assertEqual(decision["recommended_layouts"], [])
            self.assertIsNone(decision["condition"])
            index = (folder / "index.html").read_text(encoding="utf-8")
            self.assertIn("Undo placement remains unassessed", index)
            for p in decision["native_preview"]:
                self.assertTrue(p["fixture_qualified"])
                self.assertFalse(p["policy_passed"])
                self.assertIn(p["href"], index)
                self.assertIn('id="step-1"', (folder / p["replay"]).read_text(encoding="utf-8"))
            self.assertEqual(decision, json.loads((folder / "decision.json").read_text(encoding="utf-8")))

    def test_missing_native_path_and_an_unqualified_native_fixture_abort_the_export(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "result"
            preview = native_preview()
            preview["paths"][0]["row"]["fixture_qualified"] = False
            with self.assertRaisesRegex(ValueError, "qualified 375 px"):
                write_brief(folder, None, {}, preview)
            preview["paths"].pop()
            with self.assertRaisesRegex(ValueError, "six ordinary"):
                write_brief(folder, None, {}, preview)
            self.assertFalse(folder.exists())

    def test_unsupported_count_with_apply_remains_unassessed_and_retains_apply_step(self):
        preview = native_preview()
        row = preview["paths"][0]["row"]
        row["milestones"][1] = dict(steps=[1], verified=True)
        row["treatment_reached"] = True
        compatibility = dict(matched=True, reader="split-count", episodes=24, steps=53, comparisons=[])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "portable"
            decision = write_brief(folder, None, compatibility, preview)
            self.assertIn("verified both the count and Apply", decision["recommendation"])
            self.assertTrue(all(p["reached"] and not p["assessed"] for p in decision["native_preview"]))
            self.assertNotIn("before Apply", (folder / "index.html").read_text(encoding="utf-8"))

    def test_heading_costs_link_first_readings_and_keep_native_costs_unset(self):
        def run(layout, step):
            return dict(recovered=True, first_read_looks=step - 2, replay=f"replay/{layout}.html",
                        routes={"native": dict(first_read_step=None), "secondary": dict(first_read_step=step)})
        path = dict(profile="narrow", search="top-to-bottom",
                    layouts={"native-plus-heading": run("heading", 18), "native-plus-raised": run("raised", 31)},
                    paired_look_deltas={"native-plus-heading": None, "native-plus-raised": None})
        condition = dict(issues=[], paths=[path])
        costs = _heading_raised_costs(condition)
        self.assertEqual(costs[0]["heading_minus_raised"], -13)
        page = _cost_section(costs)
        self.assertIn("Heading saved 13 looks", page)
        self.assertIn('replay/heading.html#step-18">16 paid looks', page)
        self.assertIn('replay/raised.html#step-31">29 paid looks', page)
        self.assertIsNone(path["paired_look_deltas"]["native-plus-heading"])
        path["layouts"]["native-plus-heading"]["recovered"] = False
        self.assertEqual(_heading_raised_costs(condition), [])
        path["layouts"]["native-plus-heading"]["recovered"] = True
        self.assertEqual(_heading_raised_costs(dict(condition, issues=["broken control"])), [])
        raised = path["layouts"]["native-plus-raised"]
        raised.update(first_read_looks=None, end_step=34)
        raised["routes"]["secondary"]["first_read_step"] = None
        unread = _heading_raised_costs(condition)
        self.assertIsNone(unread[0]["heading_minus_raised"])
        self.assertIn('replay/raised.html#step-34">unread', _cost_section(unread))

    def test_compatibility_shows_previous_and_current_independent_outcomes(self):
        case = dict(profile="reference", search="coverage", layout="native", matched=False,
                    changed_fields=["verified_success", "milestones", "routes", "projected_steps"], first_changed_step=5,
                    before=dict(verified_success=True, milestones=[dict(label="Original editor restored", verified=True, steps=[6])],
                                routes={"native": dict(activation_step=6)}),
                    after=dict(verified_success=False, milestones=[dict(label="Original editor restored", verified=False, steps=[])],
                               routes={"native": dict(activation_step=None)}))
        page = _compatibility_section(dict(episodes=24, steps=53, reader="split-count", matched=False, comparisons=[case]))
        self.assertIn("Independent policy verdict · passed → missed", page)
        self.assertIn("Original editor restored · verified at 6 → missed", page)
        self.assertIn("Native Undo activation step · 6 → none", page)

    def test_standard_and_split_count_readers_have_distinct_study_declarations(self):
        base = dict(width=375, rendering="default", reader="split-count")
        with self.assertRaisesRegex(ValueError, "reader"):
            _condition(None, base)
        with self.assertRaisesRegex(ValueError, "reader"):
            _condition(None, dict(base, reader="standard"), expected_reader="split-count")
