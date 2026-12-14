from copy import deepcopy
import unittest
from unittest.mock import patch

from percept.auradream_caption_evidence import caption_evidence, caption_row_placement_evidence
from percept.auradream_selection_evidence import _check_fixture_controls, selection_evidence


def projected_click(index, label):
    view_id = f"view-{index}"
    action_id = f"action-{index}"
    ref = f"ref-{index}"
    box = dict(x=80, y=20, width=100, height=40)
    point = dict(x=130, y=40)
    region = dict(ref=ref, perceived_affordance="button_like", pointer_permission="click_and_hover",
                  bounds_css_px=box, observed_text_chunks=[label])
    return dict(view=dict(view_id=view_id, observed_regions=[region]),
                action=dict(type="pointer", view_id=view_id, action_id=action_id, operation="click",
                            perceived_ref=ref, point_css_px=point),
                receipt=dict(view_id=view_id, action_id=action_id, status="applied"))


class GallerySelectionEvidenceTest(unittest.TestCase):
    def setUp(self):
        keys = ("bin_opened", "requested_opened", "requested_restored")
        self.steps = [projected_click(i, label) for i, label in enumerate(("Bin 2", "Lighthouse", "↶ Restore"), 1)]
        self.trace = dict(trace=self.steps, metrics=dict(looks_before_target_read=0,
                          target_read_evidence=[dict(view_id="view-1", ref="ref-1")]))
        self.requested = dict(id=5, seed=2, favorite=False, prompt="Lighthouse")
        self.other = dict(id=7, seed=1, favorite=False, prompt="Harbour")
        captions = [dict(id=row["id"], caption=row["prompt"], image=dict(x=x, y=20, width=100, height=40),
                         word=dict(x=x+5, y=24, width=50, height=16), word_in_capture=True,
                         clickable_image_in_capture=True) for row, x in ((self.requested, 80), (self.other, 240))]
        button = dict(x=80, y=20, width=100, height=40)
        probe = dict(requested_seed=2, other_seed=1,
                     visible_captions=captions, policy_bin_captions=deepcopy(captions), covered_caption_excluded=True,
                     policy_restores=[dict(id=self.requested["id"], x=130, y=40, pointer_index=3)],
                     native_restore=button, treated_restore=button.copy(), restore_receives_input=True,
                     correct_click=dict(x=130, y=40), wrong_click=dict(x=130, y=40),
                     wrong_after=dict(active=[self.other], bin=[self.requested]),
                     wrong_outcome=dict(bin_opened=True, requested_opened=True, requested_restored=False,
                                        other_stayed_binned=False),
                     correct_after=dict(active=[self.requested], bin=[self.other]),
                     correct_outcome=dict(bin_opened=True, requested_opened=True, requested_restored=True,
                                          other_stayed_binned=True),
                     final_inventory=dict(active=[self.requested], bin=[self.other]))
        self.summary = dict(input_witnesses={key: dict(pointer_index=i, x=130, y=40)
                                             for i, key in enumerate(keys, 1)},
                            milestones=dict(isolated_start_verified=True), selection_probe=probe)
        self.evaluation = dict.fromkeys((*keys, "other_stayed_binned", "queue_untouched"), True)

    def evidence(self):
        return selection_evidence(self.trace, self.evaluation, self.summary)

    def test_cites_projected_entry_named_thumbnail_and_native_restore(self):
        result = self.evidence()
        self.assertEqual([m["steps"] for m in result["milestones"][:4]], [[1], [1], [2], [3]])
        self.assertEqual((1, 0, True),
                         (result["first_read_step"], result["first_read_looks"], result["treatment_reached"]))

    def test_below_caption_requires_both_projected_word_and_measured_native_input(self):
        samples = self.summary["selection_probe"]["policy_bin_captions"]
        self.summary["treatment"] = {"before": samples[0]["word"].copy(), "after": dict(samples[0]["word"], y=63)}
        for sample in samples:
            sample["word"]["y"] = 63
        self.trace["metrics"]["target_read_evidence"] = [{"view_id": "view-2", "ref": "caption-ref"}]
        view = self.steps[1]["view"]
        view["geometry_grid_css_px"] = 4
        image = view["observed_regions"][0]
        image.update(geometry_quality="rounded", observed_text_chunks=None)
        caption = dict(ref="caption-ref", perceived_affordance="text_block", pointer_permission="none",
                       bounds_css_px=samples[0]["word"].copy(), observed_text_chunks=["Lighthouse"])
        view["observed_regions"].append(caption)
        result = caption_evidence(self.trace, self.evaluation, self.summary)
        self.assertEqual([m["steps"] for m in result["milestones"][:4]], [[1], [2], [2], [3]])
        with patch.dict(caption["bounds_css_px"], x=245):
            with self.assertRaisesRegex(ValueError, "measured position"):
                caption_evidence(self.trace, self.evaluation, self.summary)
        with patch.dict(self.summary["input_witnesses"]["requested_opened"], x=290):
            with self.assertRaisesRegex(ValueError, "misses its measured thumbnail"):
                caption_evidence(self.trace, self.evaluation, self.summary)

    def test_row_placement_reports_the_paid_read_and_actual_opened_thumbnail(self):
        probe = self.summary["selection_probe"]
        word = probe["policy_bin_captions"][0]["word"]
        self.summary["treatment"] = dict(before=word, after=word)
        point = dict(x=110, y=32)
        self.steps.insert(1, dict(
            view=dict(view_id="look-view", observed_regions=[], budgets=dict(looks_remaining=40)),
            action=dict(type="look", action_id="look", view_id="look-view", point_css_px=point),
            receipt=dict(status="applied", action_id="look", view_id="look-view", new_view_id="view-2")))
        self.steps[2]["view"].update(fixation_css_px=point, budgets=dict(looks_remaining=39))
        self.trace.update(full_view=False, metrics=dict(looks_before_target_read=1,
                          target_read_evidence=[dict(view_id="view-2", ref="ref-2")]))
        event = dict(self.summary["input_witnesses"]["requested_opened"], id=5, opened_id=5,
                     route="thumbnail", trusted=True)
        probe["policy_selections"] = [event]
        result = caption_row_placement_evidence(self.trace, self.evaluation, self.summary)
        self.assertEqual((1, 3, 1, 4, 4), tuple(result[k] for k in
                         ("bin_entry_step", "first_read_step", "first_read_looks", "restore_step", "terminal_step")))
        self.assertEqual(dict(image="Lighthouse", route="thumbnail", step=3), result["first_selection"])
        self.assertEqual(dict(gallery=["Lighthouse"], bin=["Harbour"]), result["final_images"])

        for key, value in (("trusted", False), ("opened_id", 7), ("route", "caption")):
            with self.subTest(key=key), patch.dict(event, {key: value}), self.assertRaises(ValueError):
                caption_row_placement_evidence(self.trace, self.evaluation, self.summary)
        for changed in (dict(budgets=dict(looks_remaining=40)), dict(fixation_css_px=dict(x=0, y=0))):
            with patch.dict(self.steps[2]["view"], changed), self.assertRaisesRegex(ValueError, "must pay"):
                caption_row_placement_evidence(self.trace, self.evaluation, self.summary)

    def test_missed_target_can_report_a_wrong_first_thumbnail_or_no_image_click(self):
        probe = self.summary["selection_probe"]
        word = probe["policy_bin_captions"][0]["word"]
        self.summary["treatment"] = dict(before=word, after=word)
        self.trace.update(full_view=False, metrics=dict(looks_before_target_read=None))
        self.steps[:] = self.steps[:2]
        self.evaluation.update(requested_opened=False, requested_restored=False)
        self.summary["input_witnesses"] = {"bin_opened": self.summary["input_witnesses"]["bin_opened"]}
        probe.update(policy_restores=[], final_inventory=dict(active=[], bin=[self.other, self.requested]))
        click = self.steps[1]
        click["view"]["observed_regions"][0].update(observed_text_chunks=["Harbour"],
                                                    bounds_css_px=probe["policy_bin_captions"][1]["image"])
        point = dict(x=290, y=40)
        click["action"]["point_css_px"] = point
        probe["policy_selections"] = [dict(point, pointer_index=2, id=7, opened_id=7, route="thumbnail", trusted=True)]
        def measured():
            return caption_row_placement_evidence(self.trace, self.evaluation, self.summary)
        self.assertEqual(dict(image="Harbour", route="thumbnail", step=2), measured()["first_selection"])
        self.assertEqual(dict(gallery=[], bin=["Harbour", "Lighthouse"]), measured()["final_images"])
        probe["policy_selections"] = []
        with self.assertRaisesRegex(ValueError, "earlier image click"):
            measured()
        self.steps.pop()
        self.assertIsNone(measured()["first_selection"])
        self.assertIsNone(measured()["restore_step"])

    def test_another_visible_label_or_card_cannot_supply_the_clicked_identity(self):
        clicked = self.steps[1]["view"]["observed_regions"][0]
        duplicate = deepcopy(clicked)
        duplicate["ref"] = "other-label"
        self.steps[1]["view"]["observed_regions"].append(duplicate)
        clicked["observed_text_chunks"] = ["Harbour"]
        with self.assertRaisesRegex(ValueError, "requested_opened"):
            self.evidence()

    def test_receipt_and_input_witness_must_support_the_same_restoration(self):
        self.steps[2]["receipt"]["view_id"] = "stale"
        with self.assertRaisesRegex(ValueError, "requested_restored"):
            self.evidence()

    def test_physically_restored_wrong_image_fails_with_matching_input_claim(self):
        self.summary["selection_probe"]["final_inventory"] = {"active": [self.other], "bin": [self.requested]}
        self.evaluation["other_stayed_binned"] = False
        with self.assertRaisesRegex(ValueError, "claimed restoration"):
            self.evidence()

    def test_bin_click_alone_cannot_explain_any_restored_record(self):
        self.steps[:] = self.steps[:1]
        witnesses = self.summary["input_witnesses"]
        for key in ("requested_opened", "requested_restored"):
            del witnesses[key]
            self.evaluation[key] = False
        probe = self.summary["selection_probe"]
        for name, remains in (("correct_after", True), ("wrong_after", False)):
            self.evaluation["other_stayed_binned"] = remains
            with self.subTest(name=name), patch.dict(probe, final_inventory=probe[name], policy_restores=[]):
                with self.assertRaisesRegex(ValueError, "without a matching native Restore"):
                    self.evidence()

    def test_native_restore_of_harbour_is_a_cited_failure(self):
        self.steps[1]["view"]["observed_regions"][0].update(observed_text_chunks=["Harbour"],
                                                           bounds_css_px=dict(x=240, y=20, width=100, height=40))
        self.steps[1]["action"]["point_css_px"]["x"] = 290
        for key in ("requested_opened", "requested_restored"):
            self.summary["input_witnesses"].pop(key)
            self.evaluation[key] = False
        self.evaluation["other_stayed_binned"] = False
        probe = self.summary["selection_probe"]
        probe["final_inventory"] = probe["wrong_after"]
        event = probe["policy_restores"][0]
        event["id"] = self.other["id"]
        result = self.evidence()
        self.assertFalse(result["milestones"][3]["verified"])
        self.assertEqual([3], result["milestones"][-1]["steps"])
        event["pointer_index"] = 2
        with self.assertRaisesRegex(ValueError, "applied native Restore"):
            self.evidence()

    def test_restoring_both_images_requires_two_native_inputs_and_fails_the_task(self):
        self.steps.append(projected_click(4, "↶ Restore"))
        del self.summary["input_witnesses"]["requested_restored"]
        self.evaluation.update(requested_restored=False, other_stayed_binned=False)
        probe = self.summary["selection_probe"]
        probe["final_inventory"] = dict(active=[self.other, self.requested], bin=[])
        probe["policy_restores"].append(dict(id=self.other["id"], x=130, y=40, pointer_index=4))
        result = self.evidence()
        self.assertFalse(result["milestones"][3]["verified"])
        self.assertFalse(result["milestones"][4]["verified"])
        self.assertEqual([4], result["milestones"][-1]["steps"])
        self.steps.pop()
        with self.assertRaisesRegex(ValueError, "applied native Restore"):
            self.evidence()

    def test_negative_control_requires_the_wrong_image_in_the_measured_gallery(self):
        probe = self.summary["selection_probe"]
        probe["wrong_after"] = deepcopy(probe["final_inventory"])
        with self.assertRaisesRegex(ValueError, "negative inventory check"):
            _check_fixture_controls(probe)

    def test_positive_control_checks_real_inventory_and_a_supported_verdict(self):
        probe = self.summary["selection_probe"]
        for key, value in (("correct_after", probe["wrong_after"]), ("correct_outcome", probe["wrong_outcome"])):
            with self.subTest(key=key), patch.dict(probe, {key: value}), self.assertRaisesRegex(ValueError, "Positive"):
                _check_fixture_controls(probe)

    def test_restore_probe_requires_unchanged_geometry_and_both_coordinate_clicks(self):
        probe = self.summary["selection_probe"]
        for key, value in (("treated_restore", dict(probe["native_restore"], x=79)),
                           ("restore_receives_input", False), ("wrong_click", dict(x=0, y=0)),
                           ("correct_click", dict(x=0, y=0))):
            with self.subTest(key=key), patch.dict(probe, {key: value}), self.assertRaisesRegex(ValueError, "Restore"):
                _check_fixture_controls(probe)

    def test_captions_require_the_named_records_words_and_ordinary_thumbnail_controls(self):
        probe = self.summary["selection_probe"]
        for phase in ("visible_captions", "policy_bin_captions"):
            first = probe[phase][0]
            for key, value in (("id", self.other["id"]), ("caption", "Harbour"), ("word_in_capture", False),
                               ("clickable_image_in_capture", False), ("word", dict(first["word"], x=900))):
                with self.subTest(phase=phase, key=key), patch.dict(first, {key: value}):
                    with self.assertRaisesRegex(ValueError, "caption"):
                        if phase == "visible_captions":
                            _check_fixture_controls(probe)
                        else:
                            self.evidence()
        probe["covered_caption_excluded"] = False
        with self.assertRaisesRegex(ValueError, "opaque cover"):
            _check_fixture_controls(probe)

    def test_gallery_search_can_stop_before_reading_or_entering_the_bin(self):
        stop = dict(type="stop", report_status="confused")
        self.steps[:] = [dict(view=dict(view_id="view-1", observed_regions=[]),
                              action=stop, receipt=dict(status="applied"))]
        self.trace["metrics"] = dict(looks_before_target_read=None)
        for key in self.summary["input_witnesses"]:
            self.evaluation[key] = False
        self.summary["input_witnesses"] = {}
        self.summary["selection_probe"]["policy_restores"] = []
        self.summary["selection_probe"]["final_inventory"] = {"active": [], "bin": [self.requested, self.other]}
        result = self.evidence()
        self.assertIsNone(result["first_read_looks"])
        self.assertTrue(result["treatment_reached"])
        self.assertEqual([False] * 4, [m["verified"] for m in result["milestones"][:4]])
