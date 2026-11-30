import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.decklab import PIN, SUITE
from percept.demo import BASELINE, Synthetic, run
from percept.suite_matrix import compare, input_hashes, read_episode
from percept.suite_tasks import plan_cases


class SuiteMatrixTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.spec = plan_cases(["csv-guidance"], profile="full", rendering="default")[0]
        self.trace = run(Synthetic("near"), BASELINE, full_view=True)
        self.trace["evaluation"] = dict.fromkeys((*self.spec.task.completion_checks, "verified_success"), False)
        self.start = dict(width=400, height=640, dpr=1)
        self.original = dict(x=20, y=300, width=80, height=40)
        self.capture = dict(self.start, scope="main", controls=[dict(bounds=self.original, disabled=False)],
                            text=[dict(font_css_px=16, words=[dict(text="Collection", box=self.original)])])

    def episode(self, name, layout, *, broken=False, cleanup=True, source=PIN, with_trace=True):
        directory = self.root / name
        evidence = directory / SUITE
        evidence.mkdir(parents=True)
        envelope = dict(completed=True, interrupted=False, source_changed_during_run=False,
                        source=dict(pinned_archive_commit=source, digest="a" * 64),
                        cleanup=dict(complete=cleanup, browsers_closed=True, fixture_temporary_data_removed=True))
        sample = dict(viewport=self.start, root_font_css_px=16, labels=dict(target=dict(font_css_px=14)))
        moved = layout != "native" and not broken
        proof = dict(layout=layout, before=self.original, after=dict(self.original, y=100 if moved else 300),
                     qualified=not broken, reason="requested-placement-absent" if broken else None)
        case = dict(completed=True, task=self.spec.task.id, layout=layout, browser_version="1",
                    playwright_core_version="1", treatment=proof,
                    cleanup=dict(contexts_closed=True, controls_restored=True, browser_closed=True),
                    milestones=dict(self.spec.task.fixture_checks, no_persistent_write_requested=True),
                    rendering=dict(default=sample, actual=sample, scale=1, qualified=True, name="default"),
                    policy=dict(profile="full", scan_strategy="coverage", evaluation=self.trace["evaluation"],
                                metrics=self.trace["metrics"]))
        files = {directory / "run.json": envelope, evidence / "summary.json": case,
                 evidence / "suite-start.json": self.capture}
        if with_trace:
            files[evidence / "policy-trace.json"] = self.trace
        for file, contents in files.items():
            file.write_text(json.dumps(contents), encoding="utf-8")
        return read_episode(directory, name, self.spec, layout, int(broken))

    def test_censored_pair_stays_comparable_and_reports_verified_misses(self):
        baseline = self.episode("native", "native")
        candidate = self.episode("moved", self.spec.candidate)
        pair = compare(self.spec, baseline, candidate, stable=True)
        self.assertTrue(pair["comparable"], pair["reasons"])
        self.assertEqual("unchanged", pair["outcome"])
        self.assertIs(candidate["verified_success"], False)
        self.assertEqual(dict(x=0, y=-200), candidate["displacement_css_px"])
        self.assertIsNone(pair["observed_look_delta"])
        self.assertIsNone(compare(self.spec, dict(baseline, first_read_looks=1), candidate, True)["observed_look_delta"])
        self.assertEqual(2, compare(self.spec, dict(baseline, first_read_looks=0),
                                    dict(candidate, first_read_looks=2), True)["observed_look_delta"])
        for override in (dict(start_sha256="b" * 64), dict(original_box=dict(self.original, width=75))):
            self.assertFalse(compare(self.spec, baseline, dict(candidate, **override), True)["comparable"])
        self.assertFalse(compare(self.spec, baseline, candidate, False)["comparable"])

    def test_broken_fixture_requires_intended_measurement_and_intact_cleanup(self):
        self.spec = plan_cases(["broken-fixture"])[0]
        baseline = self.episode("native", "native")
        omitted = self.episode("omitted", self.spec.candidate, broken=True)
        pair = compare(self.spec, baseline, omitted, True)
        self.assertTrue(pair["control_expectation_met"], pair["reasons"])
        self.assertFalse(pair["comparable"])
        self.assertFalse(omitted["fixture_qualified"])
        self.assertIs(omitted["verified_success"], False)
        aborted = self.episode("aborted", self.spec.candidate, broken=True, cleanup=False)
        for bad in (aborted, dict(omitted, expected_treatment_missing=False), dict(omitted, returncode=2)):
            self.assertFalse(compare(self.spec, baseline, bad, True)["control_expectation_met"])

    def test_unchanged_control_requires_geometry_trace_and_independent_verdict(self):
        self.spec = plan_cases(["unchanged-control"])[0]
        baseline = self.episode("original", "native")
        repeat = self.episode("repeat", "native")
        self.assertTrue(compare(self.spec, baseline, repeat, True)["control_expectation_met"])
        for key in ("evaluation_sha256", "projected_trace_sha256"):
            pair = compare(self.spec, baseline, dict(repeat, **{key: "different"}), True)
            self.assertFalse(pair["control_expectation_met"])
            self.assertFalse(pair["comparable"])

    def test_missing_policy_and_bad_pin_are_independent_of_each_other(self):
        no_trace = self.episode("unrecorded", "native", with_trace=False)
        self.assertTrue(no_trace["fixture_qualified"])
        self.assertFalse(no_trace["policy_valid"])
        self.assertIsNone(no_trace["verified_success"])
        bad_pin = self.episode("bad-pin", "native", source="b" * 40)
        self.assertFalse(bad_pin["fixture_qualified"])
        self.assertTrue(bad_pin["policy_valid"])
        self.assertIsNotNone(bad_pin["trace_sha256"])

    def test_unmeasured_enlargement_and_altered_start_are_inconclusive(self):
        baseline = self.episode("native", "native")
        self.episode("moved", self.spec.candidate)
        directory = self.root / "moved"
        start = directory / SUITE / "suite-start.json"
        start.write_text(json.dumps(dict(self.capture, controls=[dict(bounds=self.original, disabled=True)])), encoding="utf-8")
        moved = read_episode(directory, "moved", self.spec, self.spec.candidate, 0)
        self.assertTrue(moved["fixture_qualified"])
        self.assertFalse(compare(self.spec, baseline, moved, True)["comparable"])

        enlarged = plan_cases(["csv-guidance"], profile="full", rendering="enlarged")[0]
        summary = directory / SUITE / "summary.json"
        case = json.loads(summary.read_bytes())
        # Changing the requested label and scale leaves the measured fonts at 100%.
        case["rendering"].update(name="enlarged", scale=1.25)
        summary.write_text(json.dumps(case), encoding="utf-8")
        moved = read_episode(directory, "moved", enlarged, enlarged.candidate, 0)
        self.assertFalse(moved["fixture_qualified"])
        self.assertIsNone(moved["start_sha256"])
        self.assertTrue(moved["policy_valid"])

    def test_immediate_placement_matches_native_capture_while_allowing_different_first_reading(self):
        task = replace(self.spec.task, treatment_at_start=True)
        self.spec = replace(self.spec, scenario=replace(self.spec.scenario, task=task))
        baseline = self.episode("native", "native")
        initial = self.trace["trace"][0]["view"]
        initial["budgets"]["read_words_remaining"] -= 1
        moved = self.episode("moved", self.spec.candidate)
        self.assertTrue(compare(self.spec, baseline, moved, True)["comparable"])
        initial["fixation_css_px"]["x"] += 1
        elsewhere = self.episode("elsewhere", self.spec.candidate)
        self.assertFalse(compare(self.spec, baseline, elsewhere, True)["comparable"])

    def test_history_records_configured_budgets_and_checks_actual_limit(self):
        self.episode("native", "native")
        root = self.root / "native"
        row = read_episode(root, "native", self.spec, "native", 0, input_sha256=input_hashes(),
                           toolchain={"python": "3.12"})
        configured = row["history_inputs"]["budgets"]
        self.assertEqual(40, configured["run"]["max_looks"])
        self.assertIn("max_words_per_look", configured["reading"])
        self.assertIn("max_items", configured["memory"])
        self.assertEqual("a" * 64, row["history_inputs"]["application_source"])
        self.assertFalse(read_episode(root, "native", self.spec, "native", 0, max_looks=10)["policy_valid"])

    def test_incomplete_start_or_missing_workflow_guard_blocks_fixture_qualification(self):
        self.episode("native", "native")
        directory = self.root / "native"
        summary = directory / SUITE / "summary.json"
        case = json.loads(summary.read_bytes())
        del case["milestones"]["file_picker_opened"]
        summary.write_text(json.dumps(case), encoding="utf-8")
        (directory / SUITE / "suite-start.json").write_text(json.dumps(self.start), encoding="utf-8")
        row = read_episode(directory, "native", self.spec, "native", 0)
        self.assertFalse(row["fixture_intact"])
        self.assertFalse(row["fixture_qualified"])
        self.assertIsNone(row["start_sha256"])
        self.assertTrue(row["policy_valid"])
        self.assertIn("Missing or incomplete pre-treatment browser capture.", row["evidence_errors"])

    def test_complete_stop_requires_workflow_specific_evidence_for_a_pass(self):
        self.trace["evaluation"] = dict.fromkeys((*self.spec.task.completion_checks, "verified_success"), True)
        original = self.episode("unsupported", "native")
        self.assertTrue(original["fixture_qualified"])
        self.assertFalse(original["policy_valid"])
        self.assertIsNone(original["verified_success"])


if __name__ == "__main__":
    unittest.main()
