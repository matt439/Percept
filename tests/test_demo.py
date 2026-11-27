from copy import deepcopy
import json
import unittest

from percept.core import Episode
from percept.demo import BASELINE, NARROW, Synthetic, load_persona, run


def action(ep, n, kind, **kw):
    return dict(schema_version="0.1", kind="action", action_id=f"action-{n:08x}",
                view_id=ep.view["view_id"], type=kind, **kw)


def point(x, y):
    return dict(x=x, y=y)


class DemoTest(unittest.TestCase):
    def setUp(self):
        self.app = Synthetic("far")
        self.ep = Episode(self.app, load_persona(NARROW))

    def look(self, n=1, x=200, y=320):
        return self.ep.apply(action(self.ep, n, "look", point_css_px=point(x,y), dwell_ms=250))

    def text(self):
        return [w for r in self.ep.view["observed_regions"] for w in (r["observed_text_chunks"] or [])]

    def test_passive_never_reads_new_text(self):
        self.assertEqual([], self.text())
        self.ep.apply(action(self.ep, 1, "wait", duration_ms=100))
        self.assertEqual([], self.text())
        self.look(n=2)
        self.assertEqual(["Apply"], self.text())
        self.ep.apply(action(self.ep, 3, "pointer", operation="click", point_css_px=point(200,320)))
        self.assertEqual([], self.text())
        self.look(n=4)
        self.assertIn("Mode: trial", self.text())

    def test_stale_receipt_and_private_names(self):
        prior = action(self.ep, 2, "look", point_css_px=point(200,320), dwell_ms=250)
        self.look()
        receipt = self.ep.apply(prior)
        self.assertEqual("stale", receipt["status"])
        for secret in ("Undo", "PRIVATE_APP_", "Details", "Settings"):
            self.assertNotIn(secret, json.dumps([self.ep.view, receipt]))
        self.assertEqual(1, self.ep.private_metrics["looks"])

    def test_pointer_uses_exact_hit_test_within_rounded_perceived_box(self):
        self.look()
        ref = self.ep.view["observed_regions"][0]["ref"]
        # The admitted box is clipped to x=160..240. Do not retarget an outside click.
        miss = action(self.ep, 2, "pointer", operation="click", perceived_ref=ref,
                      point_css_px=point(145,320))
        self.assertEqual("rejected", self.ep.apply(miss)["status"])
        self.assertFalse(self.app.active)
        hit = action(self.ep, 3, "pointer", operation="click", point_css_px=point(203,316))
        self.assertEqual("applied", self.ep.apply(hit)["status"])
        self.assertTrue(self.app.active)

    def test_malformed_action_produces_sanitized_receipt_and_costs_attempt(self):
        receipt = self.ep.apply({"secret_selector": "PRIVATE_APP_UNDO"})
        self.assertEqual("invalid_action", receipt["feedback_code"])
        self.assertNotIn("PRIVATE_APP_UNDO", json.dumps(receipt))
        self.assertEqual(59, self.ep.actions_left)
        self.assertEqual([], self.text())

    def test_field_cues_cannot_escape_aperture(self):
        for cue in self.ep.view["peripheral_cues"]:
            b = cue["bounds_css_px"]
            self.assertGreaterEqual(b["x"], 160)
            self.assertLessEqual(b["x"] + b["width"], 240)
            self.assertEqual("none", cue["pointer_permission"])
        self.assertNotIn("Settings", json.dumps(self.ep.view))

    def test_false_completion_and_invalid_evidence(self):
        claim = dict(report_status="complete", summary="Done", answer_items=[], evidence=[])
        forged = deepcopy(claim)
        forged["evidence"] = [dict(view_id=self.ep.view["view_id"], ref="ref-aaaaaaaa")]
        self.assertEqual("rejected", self.ep.apply(action(self.ep, 1, "stop", **forged))["status"])
        self.assertEqual("applied", self.ep.apply(action(self.ep, 2, "stop", **claim))["status"])
        self.assertFalse(self.app.evaluate(self.ep.reports)["verified_success"])

    def test_right_answer_with_unrelated_visible_proof_does_not_pass(self):
        self.look()
        unrelated = self.ep.view["observed_regions"][0]
        self.assertEqual(["Apply"], unrelated["observed_text_chunks"])
        ref = dict(view_id=self.ep.view["view_id"], ref=unrelated["ref"])
        self.ep.retain(ref)
        self.ep.apply(action(self.ep,2,"pointer",operation="click",point_css_px=point(200,320)))
        self.look(n=3,x=332,y=560)
        self.ep.apply(action(self.ep,4,"pointer",operation="click",point_css_px=point(332,560)))
        self.assertEqual(["apply","undo"], self.app.history)
        forged = dict(question_key="mode",value="trial",evidence=[ref])
        result = self.ep.apply(action(self.ep,5,"stop",report_status="complete",summary="Done",
                                      answer_items=[forged],evidence=[]))
        self.assertEqual("applied", result["status"])
        self.assertFalse(self.app.evaluate(self.ep.reports,self.ep.answer_proof)["verified_success"])

    def test_recently_changed_private_scene_rejects_current_view(self):
        self.app.click(200, 320)
        self.assertEqual("stale", self.look()["status"])
        self.assertEqual([], self.text())

    def test_reproducible_matched_layout_comparison(self):
        for profile in (BASELINE,NARROW):
            near = run(Synthetic("near"),profile,17)
            far = run(Synthetic("far"),profile,17)
            self.assertEqual(far, run(Synthetic("far"),profile,17))
            self.assertTrue(near["evaluation"]["verified_success"])
            self.assertTrue(far["evaluation"]["verified_success"])
            self.assertLess(near["metrics"]["looks"], far["metrics"]["looks"])
        self.assertEqual(0, run(Synthetic("far"),BASELINE,full_view=True)["metrics"]["looks"])
