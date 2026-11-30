from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.csv_wrap import _condition, _field_projection, _plan, _wrap_valid, main


def geometry(together):
    def box(y):
        return dict(x=0, y=y, width=60, height=10)

    lines = (["set code,", "collector number"] if together else ["set code, collector", "number"])
    return dict(words={key: box(12 if key == "number" or (together and key == "collector") else 0)
                       for key in ("set", "code", "collector", "number")},
                guide=box(0), template=box(30), guide_lines=2,
                lines=[dict(**box(index * 12), text=text) for index, text in enumerate(lines)])


def episode(mode, success, reached=True):
    natural = geometry(False)
    proof = dict(qualified=True, mode=mode, natural=natural, original_text="set code, collector number",
                 actual=geometry(mode == "together"), actual_text="set code, collector number")
    if mode == "together":
        proof["actual_text"] = proof["actual_text"].replace("collector number", "collector\xa0number")
    if mode == "restored":
        proof["treatment_before_restore"] = geometry(True)
    return dict(field_wrap=proof, fixture_qualified=True, policy_valid=True, empty_collection_verified=True,
                evidence_errors=[], start_sha256="start", history_inputs={"toolchain": "one"},
                treatment_reached=reached, verified_success=success, milestones=[],
                first_read_step=3 if reached else None, first_read_looks=0 if reached else None,
                evaluation_sha256=str(success))


class CsvWrapTest(unittest.TestCase):
    def test_selection_is_a_fresh_reversible_triple_per_condition(self):
        plan = _plan()
        self.assertEqual(18, len({row["directory"] for row in plan}))
        for profile in ("full", "reference", "narrow"):
            for rendering in ("default", "enlarged"):
                self.assertEqual(["entry-guidance", "entry-field-together", "entry-wrap-restored"],
                                 [row["layout"] for row in plan if row["profile"] == profile and row["rendering"] == rendering])

    def test_only_the_collector_separator_changes_and_the_prior_treatment_is_witnessed(self):
        proof = episode("together", True)["field_wrap"]
        self.assertTrue(_wrap_valid(proof, "entry-field-together"))
        proof["actual_text"] = proof["original_text"]
        self.assertFalse(_wrap_valid(proof, "entry-field-together"))
        proof = episode("restored", False)["field_wrap"]
        self.assertTrue(_wrap_valid(proof, "entry-wrap-restored"))
        proof["treatment_before_restore"]["words"]["collector"]["y"] = 0
        self.assertFalse(_wrap_valid(proof, "entry-wrap-restored"))

    def test_reordered_or_missing_words_in_line_measurements_fail(self):
        proof = episode("natural", False)["field_wrap"]
        proof["actual"]["lines"].reverse()
        self.assertFalse(_wrap_valid(proof, "entry-guidance"))
        proof = episode("natural", False)["field_wrap"]
        del proof["actual"]["words"]["code"]
        self.assertFalse(_wrap_valid(proof, "entry-guidance"))

    def test_success_requires_matching_geometry_original_verdict_and_empty_collection(self):
        rows = [episode("natural", False), episode("together", True), episode("restored", False)]
        def compare(episodes):
            return _condition("full", "default", episodes, True)
        self.assertIn("Keep collector number together", compare(rows)["decision"])
        for index, key, value in [(2, "evaluation_sha256", "wrong"), (1, "empty_collection_verified", False),
                                  (1, "history_inputs", {}), (0, "start_sha256", None)]:
            with self.subTest(key):
                changed = deepcopy(rows)
                changed[index][key] = value
                self.assertFalse(compare(changed)["qualified"])
        rows[1]["field_wrap"]["natural"]["template"]["y"] += 8
        self.assertFalse(compare(rows)["qualified"])

    def test_pre_sheet_miss_and_missing_first_read_leave_the_question_open(self):
        rows = [episode("natural", False, False), episode("together", True), episode("restored", False, False)]
        result = _condition("narrow", "enlarged", rows, True)
        self.assertTrue(result["qualified"])
        self.assertIn("before opening", result["decision"])
        self.assertIsNone(result["first_template_looks_delta"])

    def test_missing_policy_records_leave_a_reportable_unqualified_comparison(self):
        rows = [episode("natural", False), episode("together", False), episode("restored", False)]
        for row in rows:
            row["policy_valid"] = False
            row.pop("evaluation_sha256")
        result = _condition("full", "default", rows, True)
        self.assertFalse(result["qualified"])
        self.assertIn("inconclusive", result["decision"])

    def test_evidence_for_split_words_requires_both_projected_fragments_in_one_view(self):
        def step(*chunks):
            return {"view": {"observed_regions": [{"perceived_affordance":"text_block", "observed_text_chunks":[chunk]}
                                                 for chunk in chunks]}}
        self.assertIsNone(_field_projection([step("number and finish."), step("set code, collector")]))
        self.assertEqual(2, _field_projection([step("number"), step("set code, collector", "number and finish.")]))
        self.assertEqual(1, _field_projection([step("collector number and finish.")]))

    def test_replay_checks_saved_json_with_runtime_font_measurements(self):
        matrix = {"fonts": {"guide": (16, 20)}}
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "matrix.json").write_text(json.dumps(matrix), encoding="utf-8")
            with patch("percept.csv_wrap._collect", return_value=(matrix, {})), \
                    patch("percept.csv_wrap._export", return_value=0) as export:
                self.assertEqual(0, main(["replay", str(root), "--output", str(root / "report")]))
                export.assert_called_once_with(matrix, {}, root / "report")


if __name__ == "__main__":
    unittest.main()
