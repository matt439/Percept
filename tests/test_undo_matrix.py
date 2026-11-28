from copy import deepcopy
import unittest

from percept.matrix import evaluate_pair, rendering_verified


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def enlarged_proof():
    viewport = dict(width=393, height=852, dpr=2)
    default_labels = {
        "apply": dict(font_css_px=15, bounds=box(150, 809, 92, 18), lines=1, clipped=False),
        "slots": dict(font_css_px=16, bounds=box(16, 424, 356, 43), lines=2, clipped=False),
        "explanation": dict(font_css_px=16, bounds=box(16, 201, 335, 91), lines=4, clipped=False),
    }
    enlarged_labels = {
        "apply": dict(font_css_px=18.75, bounds=box(139, 806, 115, 23), lines=1, clipped=False),
        "slots": dict(font_css_px=20, bounds=box(69, 556, 121, 24), lines=1, clipped=False),
        "explanation": dict(font_css_px=20, bounds=box(16, 226, 357, 144), lines=5, clipped=False),
    }
    return dict(name="enlarged", scale=1.25, qualified=True,
                default=dict(viewport=viewport, root_font_css_px=16, labels=default_labels),
                actual=dict(viewport=dict(viewport), root_font_css_px=20, labels=enlarged_labels))


class RowUndoMatrixTest(unittest.TestCase):
    def setUp(self):
        before = box(16, 744, 95, 44)
        after = box(282, 630, 95, 44)
        treatment = dict(before=before, after=after, row=box(16, 622, 361, 202),
                         anchor=box(16, 630, 258, 44), adjacent=True)
        shared = dict(qualified=True, rendering="enlarged", rendering_evidence=enlarged_proof(),
                      start_sha256="a" * 64, applied=True, success=True)
        self.native = dict(shared, layout="native", undo_box=before, looks_before_undo=15)
        self.row = dict(shared, layout="row-undo", undo_box=after, undo_treatment=treatment, looks_before_undo=12)

    def test_row_placement_and_matched_rendering_qualify(self):
        pair = evaluate_pair(self.native, self.row)
        self.assertTrue(pair["comparable"])
        self.assertEqual(-3, pair["observed_look_delta"])

        censored = dict(self.row, success=False, looks_before_undo=None)
        pair = evaluate_pair(self.native, censored)
        self.assertTrue(pair["comparable"])
        self.assertIsNone(pair["observed_look_delta"])

    def test_mismatched_preview_and_ineffective_rendering_are_inconclusive(self):
        different_preview = dict(self.row, start_sha256="b" * 64)
        pair = evaluate_pair(self.native, different_preview)
        self.assertTrue(pair["manipulation_verified"])
        self.assertFalse(pair["conditions_match"])
        self.assertIsNone(pair["observed_look_delta"])

        proof = enlarged_proof()
        proof["actual"]["labels"]["explanation"]["font_css_px"] = 16
        self.assertFalse(rendering_verified(proof, "enlarged"))
        pair = evaluate_pair(dict(self.native, rendering_evidence=proof), dict(self.row, rendering_evidence=proof))
        self.assertFalse(pair["comparable"])
        self.assertIsNone(pair["observed_look_delta"])

    def test_adjacency_flag_alone_does_not_verify_geometry(self):
        wrong_gap = deepcopy(self.row)
        wrong_gap["undo_treatment"]["anchor"]["width"] = 238
        pair = evaluate_pair(self.native, wrong_gap)
        self.assertFalse(pair["manipulation_verified"])
        self.assertFalse(pair["comparable"])
        self.assertIsNone(pair["observed_look_delta"])
