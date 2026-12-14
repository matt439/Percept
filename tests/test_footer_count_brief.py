from copy import deepcopy
from itertools import product
from unittest import TestCase

from percept.footer_count_brief import decision


def recovered_paths():
    success = dict(count_citations=[dict(step=2)], label_evidence=dict(click=dict(step=3), draft_changed=True),
                   recovered=True, actual_route="native", policy_passed=True)
    paths = [dict(profile=profile, search=search, current=deepcopy(success), together=deepcopy(success))
             for profile, search in product(("reference", "narrow", "full"), ("coverage", "top-to-bottom"))]
    return {condition: deepcopy(paths) for condition in product((375, 393), ("default", "enlarged"))}


class FooterCountDecisionTests(TestCase):
    def test_all_paths_across_both_sizes_and_widths_decide_the_shared_footer(self):
        data = recovered_paths()
        tied = decision(data)
        self.assertEqual("keep-current", tied["status"])
        self.assertEqual({"default": "current", "enlarged": "current"}, tied["rendering_choices"])

        data[375, "default"][0]["current"]["recovered"] = False
        common = decision(data)
        self.assertEqual("use-together", common["status"])
        self.assertEqual({"default": "together", "enlarged": "together"}, common["rendering_choices"])

        data[393, "enlarged"][0]["together"]["recovered"] = False
        split = decision(data)
        self.assertEqual("by-text-size", split["status"])
        self.assertEqual({"default": "together", "enlarged": "current"}, split["rendering_choices"])

        data[393, "default"][0]["together"]["recovered"] = False
        self.assertIsNone(decision(data)["rendering_choices"]["default"])

    def test_candidate_needs_count_apply_recipient_and_restoration_on_each_required_path(self):
        losses = [
            {"count_citations": []},
            {"label_evidence": {"click": None, "draft_changed": True}},
            {"label_evidence": {"click": {"step": 3}, "draft_changed": False}},
            {"actual_route": None},
            {"actual_route": "unrelated"},
            {"recovered": False},
        ]
        for loss in losses:
            with self.subTest(loss=loss):
                data = recovered_paths()
                data[393, "default"][0]["current"]["recovered"] = False
                data[375, "default"][1]["together"].update(loss)
                result = decision(data)
                self.assertEqual("by-text-size", result["status"])
                self.assertIsNone(result["rendering_choices"]["default"])

    def test_either_full_control_can_rule_out_the_shared_footer(self):
        for search in ("coverage", "top-to-bottom"):
            with self.subTest(search=search):
                data = recovered_paths()
                data[375, "default"][0]["current"]["recovered"] = False
                full = next(p for p in data[393, "enlarged"] if p["profile"] == "full" and p["search"] == search)
                full["together"]["policy_passed"] = False
                result = decision(data)
                self.assertEqual("by-text-size", result["status"])
                self.assertEqual({"default": "together", "enlarged": "current"}, result["rendering_choices"])

    def test_missing_condition_or_duplicated_path_leaves_no_decision(self):
        partial = recovered_paths()
        del partial[375, "enlarged"]
        with self.assertRaises(ValueError):
            decision(partial)
        duplicated = recovered_paths()
        paths = duplicated[393, "default"]
        paths[-1] = deepcopy(paths[-2])
        with self.assertRaises(ValueError):
            decision(duplicated)
