import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.browser_policy import CoverageScan, CsvPolicy, DraftPolicy
from percept.matrix import PIN, SUITE, evaluate_pair, read_run


class BrowserPolicyTest(unittest.TestCase):
    def test_alternate_draft_scan_matches_preview_and_apply_actions(self):
        stages = ["read", "Use this draft", "Undo"]
        policies = (DraftPolicy(stages, "slots", ""),
                    DraftPolicy(stages, "slots", "", scan_strategy="top-to-bottom"))
        view = dict(view_id="view-00000001", viewport_css_px=dict(width=800, height=1000),
                    fixation_css_px=dict(x=400, y=900), budgets=dict(looks_remaining=40, actions_remaining=80),
                    observed_regions=[], peripheral_cues=[])
        self.assertEqual(policies[0].next(view), policies[1].next(view))

        status = dict(view, view_id="view-00000002", observed_regions=[
            dict(ref="ref-00000001", bounds_css_px=dict(x=40, y=840, width=120, height=20),
                 pointer_permission="none", observed_text_chunks=["98 open slots"]),
        ])
        self.assertEqual(policies[0].next(status), policies[1].next(status))
        self.assertEqual(policies[0].answer_items(), policies[1].answer_items())
        self.assertEqual(98, policies[0].answer_items()[0]["value"])

        preview = dict(view, view_id="view-00000003", observed_regions=[
            dict(ref="ref-00000002", bounds_css_px=dict(x=220, y=880, width=120, height=40),
                 pointer_permission="click_and_hover", observed_text_chunks=["Use this draft"]),
        ])
        actions = [policy.next(preview) for policy in policies]
        self.assertEqual(actions[0], actions[1])
        self.assertEqual("pointer", actions[0]["type"])
        self.assertEqual("ref-00000002", actions[0]["perceived_ref"])
        for policy, action in zip(policies, actions):
            policy.accept(action, {"status": "applied"})
        after_apply = dict(view, view_id="view-00000004")
        self.assertNotEqual(policies[0].next(after_apply), policies[1].next(after_apply))

    def test_top_to_bottom_undo_scan_uses_fixed_order_and_skips_visited_buckets(self):
        policy = DraftPolicy(["read", "Use this draft", "Undo"], "slots", "", scan_strategy="top-to-bottom")
        policy.stage = 1
        policy.accept({"type": "pointer"}, {"status": "applied"})
        view = dict(viewport_css_px=dict(width=800, height=1000),
                    fixation_css_px=dict(x=400, y=900), observed_regions=[
                        dict(pointer_permission="click_and_hover", observed_text_chunks=["Un"]),
                    ])
        local = [(400, 900)]
        cues = [(60, 850), (32, 150)]
        grid = [(400, 500)]
        policy.visited.add((99, 61))
        expected = [(x, y) for y in (60, 190, 320, 450, 580, 710, 840, 940)
                    for x in (100, 248, 400, 552, 700)][1:]

        for expected_x, expected_y in expected:
            point = policy.choose_look(view, "Undo", local, cues, grid)
            self.assertIsNotNone(point)
            self.assertAlmostEqual(expected_x, point[0])
            self.assertAlmostEqual(expected_y, point[1])
            policy.visited.add(point)
        self.assertIsNone(policy.choose_look(view, "Undo", local, cues, grid))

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

    def test_same_line_number_and_overlapping_phrase_can_arrive_in_either_order(self):
        def observation(index, x, text):
            return dict(view_id=f"view-{index:08x}", viewport_css_px=dict(width=393, height=852),
                        geometry_grid_css_px=4, fixation_css_px=dict(x=x+55, y=560),
                        budgets=dict(actions_remaining=40, looks_remaining=30),
                        peripheral_cues=[], observed_regions=[dict(
                            ref=f"ref-{index:08x}", perceived_affordance="text_block",
                            pointer_permission="none", observed_text_chunks=[text],
                            bounds_css_px=dict(x=x, y=552, width=110, height=28))])

        count = observation(1, 65, "98 open")
        bridge = observation(2, 90, "open slots")
        suffix = observation(3, 141, "slots (38")
        for views in ((suffix, count, bridge), (count, suffix, bridge), (bridge, count)):
            with self.subTest(order=[v["view_id"] for v in views]):
                policy = DraftPolicy(["read"], "slots", "")
                for view in views[:-1]:
                    self.assertEqual("look", policy.next(view)["type"])
                    self.assertEqual([], policy.answer_items())
                stop = policy.next(views[-1])
                self.assertEqual("complete", stop["report_status"])
                self.assertEqual([dict(question_key="slots", value=98, evidence=[
                    dict(view_id="view-00000001", ref="ref-00000001"),
                    dict(view_id="view-00000002", ref="ref-00000002"),
                ])], stop["answer_items"])

    def test_same_line_join_requires_matching_geometry_words_and_scene(self):
        view = dict(view_id="view-00000001", viewport_css_px=dict(width=393, height=852),
                    geometry_grid_css_px=4)
        count = dict(ref="ref-00000001", bounds_css_px=dict(x=65, y=552, width=110, height=28))
        candidate = dict(ref="ref-00000002", bounds_css_px=dict(x=90, y=552, width=110, height=28))
        cases = [
            ("slots", candidate),
            ("open other slots", candidate),
            ("open slots", dict(candidate, bounds_css_px=dict(x=175, y=552, width=70, height=28))),
            ("open slots", dict(candidate, bounds_css_px=dict(x=90, y=576, width=110, height=28))),
            ("open slots", dict(candidate, bounds_css_px=dict(x=44, y=552, width=110, height=28))),
            ("open slots", dict(candidate, perceived_affordance="button_like")),
            ("open slots", dict(candidate, geometry_quality="uncertain")),
        ]
        for label, region in cases:
            with self.subTest(label=label, region=region):
                policy = DraftPolicy(["read"], "slots", "")
                self.assertIsNone(policy.read_answer("72 open", view, count))
                self.assertIsNone(policy.read_answer(label, dict(view, view_id="view-00000002"), region))
                self.assertEqual([], policy.answer_evidence())

        policy = DraftPolicy(["read"], "slots", "")
        self.assertIsNone(policy.read_answer("72 open", view, count))
        self.assertIsNone(policy.read_answer("open slots", view, candidate))
        policy.accept({"type": "look"}, {"status": "stale"})
        self.assertEqual([], policy.remember())
        self.assertIsNone(policy.read_answer("open slots", dict(view, view_id="view-00000002"), candidate))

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

    def test_matrix_qualification_requires_reported_scan_strategy_to_match(self):
        run = dict(completed=True, cleanup=dict(complete=True, fixture_temporary_data_removed=True),
                   source=dict(pinned_archive_commit=PIN))
        summary = dict(task="marwyn", layout="native", milestones=dict(no_persistent_write_requested=True),
                       policy=dict(profile="reference", scan_strategy="top-to-bottom",
                                   evaluation=dict(answer_correct=True, applied=True, restored=True,
                                                   verified_success=True),
                                   metrics=dict(looks_before_target_read=20, looks=20)))
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "run.json").write_text(json.dumps(run), encoding="utf-8")
            (path / SUITE).mkdir()
            (path / SUITE / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

            self.assertTrue(read_run(path, "native", "reference", 0, scan_strategy="top-to-bottom")["qualified"])
            self.assertFalse(read_run(path, "native", "reference", 0, scan_strategy="coverage")["qualified"])
