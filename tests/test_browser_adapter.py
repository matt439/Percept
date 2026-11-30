import unittest

from percept.browser_adapter import BrowserAdapter
from percept.core import Episode
from percept.demo import BASELINE, load_persona


class ChangingControl(BrowserAdapter):
    def matches_target(self, chunk):
        return False


def scene(label):
    return dict(width=400, height=640, text=[dict(font_css_px=16, words=[
        dict(text=label, box=dict(x=185, y=310, width=30, height=14))])],
        controls=[dict(disabled=False, bounds=dict(x=150, y=294, width=100, height=48))])


class BrowserAdapterTest(unittest.TestCase):
    def test_browser_detects_scene_change_after_input_validation(self):
        for gesture in ("pointer", "scroll"):
            with self.subTest(gesture=gesture):
                def request(operation, **data):
                    if operation == "capture":
                        return scene("Old")
                    self.assertEqual(operation, "click" if gesture == "pointer" else "scroll")
                    self.assertEqual((data["x"], data["y"]), (200, 320))
                    return dict(accepted=False, changed=False, moved=False, scene=scene("New"))

                episode = Episode(ChangingControl(request), load_persona(BASELINE))

                def apply(kind, n, **data):
                    return episode.apply(dict(schema_version="0.1", kind="action", action_id=f"action-{n:08x}",
                                              view_id=episode.view["view_id"], type=kind, **data))

                point = dict(x=200, y=320)
                apply("look", 1, point_css_px=point, dwell_ms=150)
                old = episode.view["observed_regions"][0]
                self.assertEqual(old["observed_text_chunks"], ["Old"])
                if gesture == "pointer":
                    result = apply(gesture, 2, operation="click", perceived_ref=old["ref"], point_css_px=point)
                else:
                    result = apply(gesture, 2, at_css_px=point, delta_x_css_px=0, delta_y_css_px=80)
                self.assertEqual((result["status"], result["feedback_code"]), ("stale", "stale_view"))
                self.assertIsNone(episode.view["observed_regions"][0]["observed_text_chunks"])
                self.assertEqual(episode.private_metrics["scrolls_applied"], 0)
                apply("look", 3, point_css_px=point, dwell_ms=150)
                self.assertEqual(episode.view["observed_regions"][0]["observed_text_chunks"], ["New"])
