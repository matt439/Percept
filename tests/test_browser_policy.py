import unittest

from percept.browser_policy import CoverageScan, CsvPolicy, DraftPolicy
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
        right = dict(ref="ref-aaaaaaaa", bounds_css_px=dict(x=300,y=417,width=77,height=20))
        left = dict(ref="ref-bbbbbbbb", bounds_css_px=dict(x=16,y=441,width=88,height=20))
        unrelated = dict(left, bounds_css_px=dict(x=16,y=640,width=88,height=20))
        view = {"view_id": "view-aaaaaaaa", "fixation_css_px": {"x":196,"y":426},
                "viewport_css_px": {"width":393,"height":852}}
        self.assertIsNone(p.read_answer("23 open", view, right))
        self.assertIsNone(p.read_answer("slots available", view, unrelated))
        self.assertEqual(23, p.read_answer("slots available", dict(view, view_id="view-bbbbbbbb"), left))
        self.assertEqual(["view-aaaaaaaa","view-bbbbbbbb"],
                         [v["view_id"] for v in p.answer_evidence()])

    def test_csv_template_requires_observed_button_words_never_clicked(self):
        policy = CsvPolicy()
        policy.stage = 3

        def view(index, label, x, y, button=True):
            return dict(view_id=f"view-{index:08x}", observed_regions=[dict(
                ref=f"ref-{index:08x}", bounds_css_px=dict(x=x,y=y,width=60,height=16),
                pointer_permission="click_and_hover" if button else "none",
                observed_text_chunks=[label])])

        policy._read_fragments(view(1,"blank collection",50,250,False))
        policy._read_fragments(view(2,"blank",50,250))
        policy._read_fragments(view(3,"collection",100,400))
        self.assertEqual({}, policy.proofs)
        policy._read_fragments(view(4,"collection",100,250))
        self.assertEqual([{"view_id": "view-00000002", "ref": "ref-00000002"},
                          {"view_id": "view-00000004", "ref": "ref-00000004"}],
                         policy.proofs["blank_template"])
        self.assertFalse(policy.matches_button("Download blank collection CSV", "collect instructions"))
        policy.accept({"type":"scroll"}, {"status":"applied"})
        self.assertNotIn("blank_template", policy.proofs)

    def test_layout_comparison_requires_verified_geometric_move_and_observation(self):
        native = dict(qualified=True,success=True,looks_before_undo=20,
                      undo_box=dict(x=16,y=744,width=100,height=44))
        raised = dict(qualified=True,success=True,looks_before_undo=12,
                      undo_box=dict(x=16,y=444,width=100,height=44))
        self.assertEqual(-8, evaluate_pair(native,raised)["observed_look_delta"])
        self.assertIsNone(evaluate_pair(native,dict(raised,looks_before_undo=None))["observed_look_delta"])
        self.assertFalse(evaluate_pair(native,dict(raised,undo_box=native["undo_box"]))["comparable"])
        self.assertFalse(evaluate_pair(native,dict(raised,qualified=False))["comparable"])
