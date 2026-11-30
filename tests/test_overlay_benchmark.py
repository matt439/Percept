import unittest
from copy import deepcopy

from percept.overlay_benchmark import OVERLAY_SETTINGS, READ_ONLY_CAPTURE, expected_probe, qualify


def make_center_trial(variant):
    button = OVERLAY_SETTINGS["button_css_px"]
    words = [{"text": word, "bounds": dict(x=x, y=290, width=width, height=19)}
             for word, x, width in (("Undo", 148, 36), ("change", 192, 52))]
    shown = variant != "intact"
    opaque = not variant.startswith("transparent")
    blocked = not variant.endswith("-pass")
    planted = dict(button=button, strip=button, words=words, strip_visible=shown, strip_position="fixed",
                   strip_z_index="1", strip_background="rgb(69, 69, 69)", strip_background_image="none",
                   opacity=int(opaque), pointer_events="auto" if blocked else "none",
                   hit_at_probe="strip" if shown and blocked else "recover")
    geometry = planted.copy()
    if variant == "restored":
        geometry.update(strip_visible=False, hit_at_probe="recover")
    hidden = geometry["strip_visible"] and opaque
    capture = dict(width=400, height=600, dpr=2, controls=[] if hidden else [dict(bounds=button, disabled=False)],
                   text=[] if hidden else [dict(words=[dict(text=w["text"], source_index=i, box=w["bounds"])
                                                       for i, w in enumerate(words)])])
    original = ["Original item"]
    current = original + ["Temporary edit"]
    start = dict(original=original, current=current, before_removal=planted, geometry=geometry, capture=capture,
                 capture_checks=READ_ONLY_CAPTURE.copy())
    target = geometry["hit_at_probe"]
    probe = dict(requested={"x": 200, "y": 300}, before=current, after=original if target == "recover" else current,
                 events=[dict(recipient=target, x=200, y=300, trusted=True)], capture_checks=READ_ONLY_CAPTURE.copy())
    return start, probe


class OverlayQualificationTests(unittest.TestCase):
    def test_visual_and_pointer_controls_are_independent(self):
        for variant in ("intact", "opaque-block", "opaque-pass", "transparent-block", "transparent-pass", "restored"):
            with self.subTest(variant=variant):
                start, probe = make_center_trial(variant)
                self.assertTrue(all(qualify("center", variant, start, probe).values()))
                self.assertEqual(probe["events"][0]["recipient"], expected_probe("center", variant))

        # Test the two failures of using the pointer hit map as a visual observation.
        opaque, probe = make_center_trial("opaque-pass")
        transparent, other_probe = make_center_trial("transparent-block")
        opaque["capture"], transparent["capture"] = transparent["capture"], opaque["capture"]
        self.assertFalse(qualify("center", "opaque-pass", opaque, probe)["independent_capture"])
        self.assertFalse(qualify("center", "transparent-block", transparent, other_probe)["independent_capture"])

    def test_trusted_event_and_item_state_are_both_required(self):
        for variant in ("opaque-pass", "transparent-block"):
            start, probe = make_center_trial(variant)
            for change in (dict(trusted=False), dict(x=201), dict(recipient="other")):
                altered = deepcopy(probe)
                altered["events"][0].update(change)
                self.assertFalse(qualify("center", variant, start, altered)["hit_test_and_event"])
            wrong_state = start["original"] if probe["after"] == start["current"] else start["current"]
            self.assertFalse(qualify("center", variant, start, dict(probe, after=wrong_state))["probe_state"])
            probe["capture_checks"]["native_routing_preserved"] = False
            self.assertFalse(qualify("center", variant, start, probe)["capture_preserves_fixture"])

    def test_restoration_requires_preceding_physical_cover_and_qualified_paint(self):
        start, probe = make_center_trial("restored")
        start["before_removal"]["strip_visible"] = False
        self.assertFalse(qualify("center", "restored", start, probe)["planted_style"])
        self.assertFalse(qualify("center", "restored", start, probe)["intersection_before_removal"])
        start["geometry"]["strip_background_image"] = "linear-gradient(red, blue)"
        self.assertFalse(qualify("center", "restored", start, probe)["solid_foreground"])

    def test_offset_must_clip_only_the_second_word_and_clear_the_click(self):
        start, _ = make_center_trial("opaque-block")
        visible, probe = make_center_trial("intact")
        for geometry in (start["before_removal"], start["geometry"]):
            geometry.update(strip=dict(geometry["strip"], x=240), hit_at_probe="recover")
        start["capture"] = visible["capture"]
        start["capture"]["text"][0]["words"].pop()
        self.assertTrue(all(qualify("offset", "opaque-block", start, probe).values()))
        start["before_removal"]["strip"]["x"] = 248
        checks = qualify("offset", "opaque-block", start, probe)
        self.assertFalse(checks["strip_position"])
        self.assertFalse(checks["intersection_before_removal"])


if __name__ == "__main__":
    unittest.main()
