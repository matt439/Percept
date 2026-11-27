import unittest

from percept.browser_policy import CoverageScan, DraftPolicy
from percept.matrix import evaluate_pair


class BrowserPolicyTest(unittest.TestCase):
    def test_coarse_cues_cannot_starve_spatial_coverage(self):
        p = CoverageScan([], "thing", "")
        view = {"viewport_css_px": {"width":393,"height":852}}
        local = [(196.5,426)]
        # These keep arriving but must not consume the entire scan budget.
        for i in range(20):
            cues = [(12 + i, 100+i), (22+i, 132+i)]
            p.visited.add(p.choose_look(view, "goal", local, cues, []))
        self.assertTrue(any(x < 80 and y > 700 for x,y in p.visited))
        self.assertTrue(any(x > 300 and y > 700 for x,y in p.visited))
        self.assertTrue(any(y < 180 for x,y in p.visited))
        visited = set(p.visited)
        p.begin_stage("read")
        self.assertEqual(visited, p.visited)
        p.begin_stage("pointer")
        self.assertEqual(set(), p.visited)
        self.assertIsNone(p.scene_anchor)

    def test_wrapped_answer_has_two_distinct_observations(self):
        p = DraftPolicy([], "slots", "")
        region = {"ref": "ref-aaaaaaaa"}
        view = {"view_id": "view-aaaaaaaa", "fixation_css_px": {"x":338,"y":427},
                "viewport_css_px": {"width":393,"height":852}}
        self.assertIsNone(p.read_answer("23 open", view, region))
        self.assertIsNone(p.read_answer("slots available", dict(
            view, fixation_css_px={"x":40,"y":650}), region))
        self.assertEqual(23, p.read_answer("slots available", dict(
            view, view_id="view-bbbbbbbb",fixation_css_px={"x":40,"y":450}), region))
        self.assertEqual(["view-aaaaaaaa","view-bbbbbbbb"],
                         [v["view_id"] for v in p.answer_evidence()])

    def test_layout_comparison_requires_verified_geometric_move_and_observation(self):
        native = dict(qualified=True,success=True,looks_before_undo=20,
                      undo_box=dict(x=16,y=744,width=100,height=44))
        raised = dict(qualified=True,success=True,looks_before_undo=12,
                      undo_box=dict(x=16,y=444,width=100,height=44))
        self.assertEqual(-8, evaluate_pair(native,raised)["observed_look_delta"])
        self.assertIsNone(evaluate_pair(native,dict(raised,looks_before_undo=None))["observed_look_delta"])
        self.assertFalse(evaluate_pair(native,dict(raised,undo_box=native["undo_box"]))["comparable"])
        self.assertFalse(evaluate_pair(native,dict(raised,qualified=False))["comparable"])
