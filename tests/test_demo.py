from copy import deepcopy
import json
import unittest

from percept.core import Box, Episode, Region, word_boxes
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

    def test_scheduled_wait_changes_scene_without_free_constrained_reading(self):
        for full in (False, True):
            with self.subTest(full=full):
                self.app = Synthetic("far")
                self.ep = Episode(self.app, load_persona(BASELINE), full_view=full)
                stale = action(self.ep, 4, "pointer", operation="click", point_css_px=point(200,320))
                delays = []

                def wait(duration_ms):
                    delays.append(duration_ms)
                    if duration_ms == 100:
                        self.app.click(200, 320)

                self.app.wait = wait
                allowance = self.ep.wait_ms_left
                self.assertEqual("no_effect", self.ep.apply(action(self.ep, 1, "wait", duration_ms=0))["status"])
                self.assertEqual("applied", self.ep.apply(action(self.ep, 2, "wait", duration_ms=100))["status"])
                self.assertEqual(self.ep.wait_ms_left, allowance - 100)
                self.assertEqual(full, "Mode: trial" in self.text())
                self.assertEqual(self.ep.private_metrics["looks"], 0)
                self.assertEqual("stale", self.ep.apply(stale)["status"])
                self.ep.wait_ms_left = 0
                self.assertEqual("budget_exhausted",
                                 self.ep.apply(action(self.ep, 5, "wait", duration_ms=1))["feedback_code"])
                self.assertEqual([0, 100], delays)
                if not full:
                    self.look(n=6)
                    self.assertIn("Mode: trial", self.text())

    def test_private_target_observer_sees_only_admitted_words(self):
        app = Synthetic("far")
        label = Region("target", Box(172, 302, 56, 36), word_boxes("Help", 180, 311),
                       button=True, word_sources=(("original-label", 0),))
        app.capture = lambda: (4, (label,))

        def observe(view_id, ref, words):
            self.assertEqual(words, ((4, "original-label", 0, "Help"),))
            return [dict(view_id=view_id, ref=ref)]

        app.observe_target_reading = observe
        for full in (False, True):
            with self.subTest(full=full):
                episode = Episode(app, load_persona(NARROW), full_view=full)
                if not full:
                    episode.apply(action(episode, 1, "wait", duration_ms=0))
                    self.assertIsNone(episode.private_metrics["looks_before_target_read"])
                    self.assertNotIn("target_read_evidence", episode.private_metrics)
                    episode.apply(action(episode, 2, "look", point_css_px=point(200, 320), dwell_ms=250))
                self.assertEqual(episode.private_metrics["looks_before_target_read"], 0 if full else 1)
                ref = episode.view["observed_regions"][0]["ref"]
                self.assertEqual(episode.private_metrics["target_read_evidence"],
                                 [dict(view_id=episode.view["view_id"], ref=ref)])
                self.assertNotIn("original-label", json.dumps(episode.view))

    def test_changed_scene_on_stale_or_invalid_action_refreshes_full_control(self):
        for full in (False, True):
            for invalid in (False, True):
                with self.subTest(full=full, invalid=invalid):
                    self.app = Synthetic("far")
                    self.ep = Episode(self.app, load_persona(BASELINE), full_view=full)
                    request = {} if invalid else action(self.ep, 1, "wait", duration_ms=0)
                    self.app.click(200, 320)
                    receipt = self.ep.apply(request)
                    self.assertEqual("rejected" if invalid else "stale", receipt["status"])
                    self.assertEqual(full, "Mode: trial" in self.text())
                    before = self.text()
                    self.ep.apply(action(self.ep, 2, "wait", duration_ms=0))
                    self.assertEqual(before, self.text())
                    self.assertEqual(0, self.ep.private_metrics["looks"])
                    if not full:
                        self.look(n=3)
                        self.assertIn("Mode: trial", self.text())

    def test_accepted_stop_has_no_following_observation(self):
        view_id = self.ep.view["view_id"]
        receipt = self.ep.apply(action(self.ep, 1, "stop", report_status="abandon",
                                       summary="Finished.", answer_items=[], evidence=[]))
        self.assertEqual("applied", receipt["status"])
        self.assertIsNone(receipt["new_view_id"])
        self.assertEqual(view_id, self.ep.view["view_id"])

    def test_scroll_moves_exactly_and_requires_new_paid_look(self):
        calls = []

        def scroll(x, y, dx, dy):
            calls.append((x,y,dx,dy))
            return self.app.click(200,320) if dy > 0 and not self.app.active else False

        self.app.scroll = scroll
        self.look()
        self.assertIn("Apply", self.text())
        valid = dict(at_css_px=point(207,319), delta_x_css_px=0, delta_y_css_px=120)
        hidden = dict(valid, at_css_px=point(48,448))
        self.assertEqual("not_available", self.ep.apply(action(self.ep,7,"scroll",**hidden))["feedback_code"])
        invalid = dict(valid, at_css_px=point(400,319))
        self.assertEqual("invalid_action", self.ep.apply(action(self.ep,2,"scroll",**invalid))["feedback_code"])
        self.assertEqual([], calls)
        previous = action(self.ep, 4, "pointer", operation="click", point_css_px=point(200,320))
        self.assertEqual("applied", self.ep.apply(action(self.ep,3,"scroll",**valid))["status"])
        self.assertEqual([(207,319,0,120)], calls)
        self.assertEqual([], self.text())
        self.assertEqual("stale", self.ep.apply(previous)["status"])
        self.assertEqual([], self.text())
        self.assertEqual("no_effect", self.ep.apply(action(self.ep,5,"scroll",**valid))["status"])
        self.assertEqual([], self.text())
        self.look(n=6)
        self.assertIn("Mode: trial", self.text())
        self.assertEqual(2, self.ep.private_metrics["looks"])
        self.assertEqual(2, self.ep.private_metrics["scroll_attempts"])
        self.assertEqual(1, self.ep.private_metrics["scrolls_applied"])

    def test_scroll_rejected_when_adapter_does_not_support_it(self):
        req = action(self.ep,1,"scroll",at_css_px=point(200,320),delta_x_css_px=0,delta_y_css_px=120)
        self.assertEqual("not_available", self.ep.apply(req)["feedback_code"])
        self.assertEqual(0, self.ep.private_metrics["scroll_attempts"])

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

    def test_wide_control_can_be_read_from_visible_edge_without_revealing_rest(self):
        self.app.capture = lambda: (0, (Region("wide", Box(16,288,368,44),
            word_boxes("Help hidden pending contents", 32, 299, 14), button=True),))
        self.ep = Episode(self.app, load_persona(NARROW))
        self.look(x=50,y=310)
        self.assertEqual(["Help"], self.text())
        bounds = Box(**self.ep.view["observed_regions"][0]["bounds_css_px"])
        self.assertTrue(bounds.contains(50,310))
        self.assertFalse(bounds.contains(200,310))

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
