import json
import unittest
from copy import deepcopy

from percept.acquisition_benchmark import (
    AcquisitionProbe, ButtonScene, EXPECTED_LABEL, PHRASE, PROFILES, REFLOW_TEXT,
    check_trial, qualify_buttons, qualify_reflow, qualified_event,
)
from percept.demo import run


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def measured_words(text, x, y, advance, height):
    result = []
    for word in text.split():
        result.append(dict(text=word, box=box(x, y, len(word) * advance, height)))
        x += (len(word) + 1) * advance
    return result


def captured_row(words, font, source, start=0):
    return dict(words=[dict(w, source_index=i) for i, w in enumerate(words, start)],
                source_node=source, font_css_px=font)


def button_frame(working, applied=False):
    status = "Saved" if applied else "Ready"
    phrase = measured_words(PHRASE, 223.5, 146, 9, 18)
    indicator = measured_words(status, 272, 204, 11, 22)
    label = measured_words("Apply", 272, 234, 11, 22)
    bounds = box(262, 229, 76, 32)
    rows = [captured_row(phrase, 16, 0), captured_row(indicator, 20, 1), captured_row(label, 20, 2)]
    scene = dict(width=600, height=400, dpr=1, text=rows, controls=[dict(bounds=bounds, label="Apply", disabled=False)])
    geometry = dict(phrase=dict(box=box(223.5, 143, 153, 24), font_css_px=16, words=phrase),
                    status=dict(box=box(272, 203, 55, 24), font_css_px=20, words=indicator),
                    button=dict(box=bounds, font_css_px=20, words=label),
                    hidden_name="Private working name" if working else "Private inert name")
    return dict(geometry=geometry, capture=scene, state=dict(applied=applied, status=status))


class BrowserDouble:
    def __init__(self, working):
        self.working = working

    def request(self, operation, *, x, y):
        if operation != "click":
            raise ValueError(operation)
        hit = 262 <= x < 338 and 229 <= y < 261
        frame = button_frame(self.working, self.working and hit)
        frame["click"] = dict(requested=dict(x=x, y=y), hit_control=hit,
                              received=[dict(x=x, y=y, trusted=True, on_control=hit)])
        return frame


def button_qualifiers():
    return {variant: dict(before=button_frame(working), after=BrowserDouble(working).request("click", x=300, y=245))
            for variant, working in (("inert", False), ("working", True))}


def reflow_frame(narrow=False):
    lines = ["Review the temporary draft", "before applying changes"] if narrow else [REFLOW_TEXT]
    rows, words = [], []
    for index, line in enumerate(lines):
        measured = measured_words(line, 24, 25 + index * 24, 9, 18)
        rows.append(captured_row(measured, 16, 5, len(words)))
        words += measured
    width = 330 if narrow else 660
    return dict(words=words, font_css_px=16, container_box=box(24, 24, width - 48, len(lines) * 24),
                viewport=dict(width=width, height=400),
                capture=dict(width=width, height=400, dpr=1, scope="main", text=rows, controls=[]))


class AcquisitionBenchmarkTest(unittest.TestCase):
    def test_real_presets_on_identical_frames_and_changed_label(self):
        for variant, working in (("working", True), ("inert", False)):
            for mode, profile in PROFILES.items():
                with self.subTest(variant=variant, mode=mode):
                    scene = ButtonScene(BrowserDouble(working), button_frame(working))
                    result = run(scene, profile, full_view=mode == "full-structured", policy=AcquisitionProbe())
                    checks = check_trial(result, scene.dispatch, variant, mode)
                    self.assertTrue(all(checks.values()), checks)
                    self.assertEqual(result["evaluation"]["verified_success"], working)
                    self.assertNotIn("Private", json.dumps(result["trace"]))
                    if mode == "short-reading":
                        view = result["trace"][2]["view"]
                        view["observed_regions"][0]["observed_text_chunks"] = [EXPECTED_LABEL[mode][0]]
                        self.assertFalse(check_trial(result, scene.dispatch, variant, mode)["look_2_phrase"])

    def test_false_completion_needs_browser_state_and_observed_evidence(self):
        scene = ButtonScene(BrowserDouble(False), button_frame(False))
        claim = dict(report_status="complete", answer_items=[dict(question_key="status", value="Saved")])
        self.assertFalse(scene.evaluate(claim)["verified_success"])
        scene = ButtonScene(BrowserDouble(True), button_frame(True))
        scene.click(300, 245)
        unsupported = scene.evaluate(claim)
        self.assertTrue(unsupported["applied"])
        self.assertFalse(unsupported["status_supported"])
        self.assertFalse(unsupported["verified_success"])

    def test_trace_gate_rejects_unpaid_reading_unretained_refs_and_post_stop_views(self):
        for mode in ("short-reading", "full-structured"):
            full = mode == "full-structured"
            scene = ButtonScene(BrowserDouble(True), button_frame(True))
            result = run(scene, PROFILES[mode], full_view=full, policy=AcquisitionProbe())
            envelope = "full_structured_wire_contract" if full else "constrained_view_and_transition_contract"
            with self.subTest(mode=mode):
                self.assertTrue(check_trial(result, scene.dispatch, "working", mode)[envelope])
                past = result["trace"][1]["view"]
                ref = next(region["ref"] for region in past["observed_regions"] if region["observed_text_chunks"])
                invalid = deepcopy(result)
                invalid["trace"][-1]["action"]["answer_items"][0]["evidence"] = [dict(view_id=past["view_id"], ref=ref)]
                self.assertFalse(check_trial(invalid, scene.dispatch, "working", mode)[envelope])
                invalid = deepcopy(result)
                invalid["trace"][-1]["receipt"]["new_view_id"] = past["view_id"]
                self.assertFalse(check_trial(invalid, scene.dispatch, "working", mode)[envelope])
                if not full:
                    invalid = deepcopy(result)
                    # A wait can retain the prior allowance, but cannot refill it.
                    invalid["trace"][5]["view"]["budgets"]["read_words_remaining"] += 1
                    self.assertFalse(check_trial(invalid, scene.dispatch, "working", mode)[envelope])

    def test_stale_text_and_a_click_sent_to_the_wrong_point_are_detected(self):
        frames = button_qualifiers()
        self.assertTrue(all(qualify_buttons(frames).values()))
        frames["working"]["after"]["capture"] = deepcopy(frames["working"]["before"]["capture"])
        self.assertFalse(qualify_buttons(frames)["working_fixture_effect"])
        event = frames["inert"]["after"]["click"]
        event["received"][0]["x"] += 2
        self.assertFalse(qualified_event(event, event["requested"]))
        event["received"][0]["x"] -= 2
        event["received"][0]["trusted"] = False
        self.assertFalse(qualified_event(event, event["requested"]))

    def test_hidden_semantics_and_visible_equivalence_are_independent_checks(self):
        frames = button_qualifiers()
        before = frames["inert"]["before"]
        before["geometry"]["hidden_name"] = frames["working"]["before"]["geometry"]["hidden_name"]
        self.assertFalse(qualify_buttons(frames)["different_hidden_names"])
        before["capture"]["controls"][0]["bounds"]["width"] += 1
        self.assertFalse(qualify_buttons(frames)["identical_initial_capture"])

    def test_reflow_compares_source_ranges_lines_and_reversal(self):
        frames = dict(wide=reflow_frame(), narrow=reflow_frame(True), restored=reflow_frame())
        initial = qualify_reflow(frames)
        self.assertTrue(all(initial.values()), initial)
        frames["narrow"]["capture"]["text"][1]["words"][0]["source_index"] = 0
        self.assertFalse(qualify_reflow(frames)["narrow_words_and_wrap"])
        frames["restored"]["container_box"]["width"] -= 1
        self.assertFalse(qualify_reflow(frames)["wide_restored"])
