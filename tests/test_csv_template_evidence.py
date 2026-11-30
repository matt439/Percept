import unittest
from copy import deepcopy

from percept.csv_template_evidence import (
    csv_template_advice, csv_template_evidence, csv_template_fixture, render_template_geometry,
)


def fixture(requested="beside", actual="beside"):
    def box(x, y, width, height):
        return dict(x=x, y=y, width=width, height=height)

    def sample(mode):
        width = 300 if mode == "below" else 180
        return dict(guide=box(20, 200, width, 80), first_line=box(20, 201, 100, 16),
                    template=box(20, 290, 120, 32) if mode == "below" else box(212, 200, 100, 56),
                    guide_lines=4 if mode == "below" else 6, template_lines=1 if mode == "below" else 2,
                    guide_clipped_words=["private"], template_clipped_words=[], protected_field_on_one_line=True)

    below, row = sample("below"), sample(actual)
    layout, qualified = f"entry-template-{requested}", actual == requested
    placement = dict(mode=actual, qualified=qualified, same_button=True, protected_text=True,
                     wording_unchanged=True, entry_verified=True, below=below, actual=row)
    proof = dict(layout=layout, qualified=qualified, before=below["template"], after=row["template"],
                 template_placement=placement, reason=None if qualified else "requested-placement-absent")
    labels = {key: dict(bounds=row[key], lines=row[f"{key}_lines"]) for key in ("template", "guide")}
    return dict(layout=layout, treatment=proof, rendering=dict(actual=dict(labels=labels)))


def pairs():
    result = []
    for index, profile in enumerate(("full", "reference", "narrow"), 1):
        milestones = [dict(label=name, verified=True, steps=[2]) for name in
                      ("Set code supported by observed words", "Collector number supported by observed words")]
        run = dict(milestones=milestones)
        result.append((index, dict(task="csv-template", profile=profile, rendering="default", control=None,
                                   comparable=True, baseline=run, candidate_run=deepcopy(run),
                                   outcome="gained" if profile == "narrow" else "unchanged")))
    return result


class CsvTemplateEvidenceTest(unittest.TestCase):
    def test_valid_below_beside_and_independently_measured_omission(self):
        for requested, actual in (("below", "below"), ("beside", "beside"), ("beside", "below")):
            with self.subTest(requested=requested, actual=actual):
                case = fixture(requested, actual)
                self.assertTrue(csv_template_fixture(case, None))
                data = csv_template_evidence({"trace": []}, {}, case)["csv_template_geometry"]
                self.assertEqual(actual, data["mode"])
                self.assertEqual(1, data["actual"]["guide_clipped_words"])
                self.assertNotIn("private", str(data))
                self.assertIn("Clipped words", render_template_geometry(data))

    def test_contradictory_geometry_identity_or_protected_field_fails(self):
        changes = (
            lambda p: p["actual"]["first_line"].update(y=272),
            lambda p: p["below"]["template"].update(y=232),
            lambda p: p.update(mode="below"),
            lambda p: p.update(same_button=False),
            lambda p: p.update(wording_unchanged=False),
            lambda p: p["actual"].update(protected_field_on_one_line=False),
            lambda p: p["actual"].update(template_clipped_words=None),
            lambda p: p["actual"].update(guide_lines=0),
        )
        for change in changes:
            with self.subTest(change=change):
                case = fixture()
                change(case["treatment"]["template_placement"])
                self.assertFalse(csv_template_fixture(case, None))
        case = fixture("beside", "below")
        case["treatment"]["qualified"] = True
        self.assertFalse(csv_template_fixture(case, None))

    def test_move_requires_a_gain_with_all_fields_and_completions_preserved(self):
        measured = pairs()
        self.assertIn("Move the button", csv_template_advice(measured))
        measured[0][1]["candidate_run"]["milestones"][0].update(verified=False, steps=[])
        self.assertIn("loses cited printing-field evidence", csv_template_advice(measured))
        measured[1][1]["outcome"] = "lost"
        self.assertIn("loses verified guidance", csv_template_advice(measured))
        tied = pairs()
        tied[2][1]["outcome"] = "unchanged"
        self.assertIn("gained no verified guidance", csv_template_advice(tied))

    def test_accepted_partial_field_without_a_projected_citation_cannot_support_advice(self):
        trace = {"trace": []}
        with self.assertRaisesRegex(ValueError, "projected citation"):
            csv_template_evidence(trace, {"set_code_supported": True}, fixture())

    def test_diagnostic_partial_duplicate_and_unqualified_comparisons_cannot_recommend_a_move(self):
        measured = pairs()
        for key, value in (("task", "csv-guidance-sheet"), ("profile", "reference"),
                           ("control", "broken"), ("comparable", False), ("rendering", "enlarged")):
            with self.subTest(key=key):
                changed = deepcopy(measured)
                changed[0][1][key] = value
                self.assertIn("requires all three qualified profiles", csv_template_advice(changed))
        self.assertIn("requires all three qualified profiles", csv_template_advice(measured[1:]))


if __name__ == "__main__":
    unittest.main()
