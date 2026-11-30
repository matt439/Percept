import unittest

from percept.commander_pending_policy import CommanderPendingPolicy, PendingBrowser, TARGETS, candidate_region


def region(ref, role, text=None):
    return dict(ref=ref, perceived_affordance=role, bounds_css_px=dict(x=60, y=90, width=100, height=32),
                observed_text_chunks=[text] if text else None,
                pointer_permission="none" if role == "text_block" else "click_and_hover",
                can_type_if_focused=role == "text_field_like",
                visible_cues=["focus_ring"] if role == "text_field_like" else [])


def view(index, *, cue=None, focus=False, row=None):
    regions = []
    if cue:
        regions.append(region("cue", "text_block", cue))
    if focus:
        regions.append(region("field", "text_field_like"))
    if row:
        regions.append(region("candidate", "button_like", row))
    return dict(view_id=f"view-{index:08x}", observed_regions=regions, focus_ref="field" if focus else None,
                allowed_key_chords=["Control+A"] if focus else [], peripheral_cues=[],
                budgets=dict(looks_remaining=40, actions_remaining=60), fixation_css_px=dict(x=100, y=100),
                viewport_css_px=dict(width=400, height=640))


class CommanderPendingPolicyTests(unittest.TestCase):
    def test_both_task_names_require_projected_cue_and_current_focus(self):
        for query in TARGETS:
            with self.subTest(query=query):
                policy = CommanderPendingPolicy(query)
                self.assertEqual("look", policy.next(view(1, focus=True, row=TARGETS[query]))["type"])
                self.assertEqual("look", policy.next(view(2, cue=f"Try {query}"))["type"])
                select = policy.next(view(3, focus=True))
                self.assertEqual(("key", "Control+A"), (select["type"], select["chord"]))
                policy.accept(select, {"status": "applied"})
                self.assertEqual("look", policy.next(view(4))["type"])
                select = policy.next(view(5, focus=True))
                self.assertEqual("key", select["type"])
                policy.accept(select, {"status": "applied"})
                edit = policy.next(view(6, focus=True))
                self.assertEqual(("type_text", query), (edit["type"], edit["text"]))

    def test_cached_name_pending_wait_and_new_name(self):
        policy = CommanderPendingPolicy("Azami")
        select = policy.next(view(1, cue="Try Azami", focus=True))
        policy.accept(select, {"status": "applied"})
        edit = policy.next(view(2, focus=True))
        policy.accept(edit, {"status": "applied"})
        cached = view(3, row=TARGETS["Marwyn"])
        self.assertEqual("look", policy.next(cached)["type"])
        wait = policy.next(view(4, row=TARGETS["Marwyn"]))
        self.assertEqual(("wait", 99), (wait["type"], wait["duration_ms"]))
        policy.accept(wait, {"status": "applied"})
        self.assertEqual("look", policy.next(view(5))["type"])
        select = policy.next(view(6, row="Scrolls"))
        self.assertEqual(("pointer", "candidate"), (select["type"], select["perceived_ref"]))
        policy.accept(select, {"status": "applied"})
        stop = policy.next(view(7))
        self.assertEqual("complete", stop["report_status"])
        self.assertEqual([("view-00000001", "cue"), ("view-00000006", "candidate")],
                         [(r["view_id"], r["ref"]) for r in stop["evidence"]])

    def test_shared_words_contradictory_names_and_free_text_cannot_select(self):
        for text in ("Lady of", "of", "Azami, Wrong", TARGETS["Marwyn"]):
            self.assertFalse(candidate_region(region("row", "button_like", text), "Azami"), text)
        self.assertFalse(candidate_region(region("text", "text_block", TARGETS["Azami"]), "Azami"))
        self.assertTrue(candidate_region(region("row", "button_like", "of Scrolls"), "Azami"))

    def test_first_available_probe_clicks_cached_row_only_after_correcting(self):
        policy = CommanderPendingPolicy("Marwyn", "first-available")
        cached = "1 other covered card · 0 non-basic lands · 1 free now"
        self.assertEqual("look", policy.next(view(1, focus=True, row=cached))["type"])
        select = policy.next(view(2, focus=True, cue="Try Marwyn", row=cached))
        self.assertEqual("key", select["type"])
        policy.accept(select, {"status": "applied"})
        edit = policy.next(view(3, focus=True, row=cached))
        self.assertEqual("Marwyn", edit["text"])
        policy.accept(edit, {"status": "applied"})
        frame = view(4, row="Find commander")
        wrong_card = region("old-row", "button_like", TARGETS["Azami"])
        wrong_card["observed_text_chunks"].append(cached)
        frame["observed_regions"].append(wrong_card)
        click = policy.next(frame)
        self.assertEqual(("pointer", "old-row"), (click["type"], click["perceived_ref"]))
        policy.accept(click, {"status": "applied"})
        self.assertIn("first available", policy.next(view(5))["summary"])

    def test_browser_wait_revises_only_when_a_new_capture_arrives(self):
        browser = PendingBrowser.__new__(PendingBrowser)
        browser.scene, browser.revision = {"rows": ["old"]}, 2
        calls = []

        def request(operation, *, duration_ms):
            calls.append((operation, duration_ms))
            return {"changed": duration_ms == 100, "scene": {"rows": ["new"]}}

        browser.request = request
        self.assertFalse(browser.wait(99))
        self.assertEqual(({"rows": ["old"]}, 2), (browser.scene, browser.revision))
        self.assertTrue(browser.wait(100))
        self.assertEqual(({"rows": ["new"]}, 3), (browser.scene, browser.revision))
        self.assertEqual([("pending_wait", 99), ("pending_wait", 100)], calls)
