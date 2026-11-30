from copy import deepcopy
import unittest

from percept.auradream_tasks import SCENARIOS
from percept.auradream_viewport import field_extents, viewport_observation
from percept.core import Box
from percept.suite_tasks import plan_cases


class GalleryViewportTests(unittest.TestCase):
    def test_two_sizes_cross_two_widths_without_expanding_original_gallery_runs(self):
        cases = plan_cases(["gallery-restore-960", "gallery-restore-640"], catalog=SCENARIOS)
        self.assertEqual([(c.scenario.viewport_width, c.rendering, c.profile) for c in cases],
                         [(w, size, "reference") for w in (960, 640) for size in ("default", "enlarged")])
        self.assertEqual(len(plan_cases(["gallery-restore"], profile="reference", catalog=SCENARIOS)), 1)
        extents = field_extents(Box(0, 0, 640, 720), "reference")
        self.assertEqual(extents["aperture_css_px"], {"width": 448, "height": 360})
        self.assertAlmostEqual(extents["reading_area_css_px"]["width"], 179.2)

    def enlarged_case(self):
        viewport = dict(width=640, height=720, dpr=1)
        box = dict(x=16, y=32, width=80, height=32)
        fragment = dict(x=18, y=36, width=56, height=16)
        label = dict(text="Restore", bounds=box, fragments=[fragment], lines=1, clipped=False, font_css_px=14,
                     clip=dict(left=0, top=0, right=640, bottom=720))
        default = dict(viewport=viewport, root_font_css_px=16,
                       labels=dict(action=label, prompt=dict(label, text="Synthetic drawing")),
                       control_hit=dict(point=dict(x=56, y=48), recipient="lb-restore", receives_input=True),
                       lightbox_direction="column")
        actual = deepcopy(default)
        actual["root_font_css_px"] = 20
        for measured in actual["labels"].values():
            measured["font_css_px"] = 17.5
        return dict(rendering=dict(name="enlarged", scale=1.25, default=default, actual=actual, qualified=True),
                    treatment=dict(before=box, after=box, center_receives_input=True), gallery_layout=deepcopy(actual),
                    policy=dict(metrics=dict(field_extents=field_extents(Box(0, 0, 640, 720), "reference"))))

    def test_reject_mismeasured_width_font_wrap_clip_and_pointer_recipient(self):
        case = self.enlarged_case()
        def observe(proof):
            return viewport_observation(proof, 640, "enlarged", case["rendering"]["actual"]["viewport"], "reference")

        self.assertEqual(observe(case)["font_css_px"], 17.5)
        for path, value in (
            (("gallery_layout", "viewport", "width"), 960),
            (("rendering", "actual", "labels", "action", "font_css_px"), 14),
            (("gallery_layout", "labels", "prompt", "lines"), 2),
            (("gallery_layout", "labels", "action", "clipped"), True),
            (("gallery_layout", "control_hit", "recipient"), "different-control"),
            (("policy", "metrics", "field_extents", "aperture_css_px", "width"), 672),
        ):
            with self.subTest(path=path):
                bad = deepcopy(case)
                target = bad
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    observe(bad)

    def test_two_controls_require_stationary_native_and_a_separate_secondary_measurement(self):
        case = self.enlarged_case()
        viewport = case["rendering"]["actual"]["viewport"]
        second = deepcopy(case["gallery_layout"])
        new_box = dict(x=102.4, y=129.6, width=80, height=32)
        second["labels"]["action"] = dict(second["labels"]["action"], bounds=new_box,
                                           fragments=[dict(x=104.4, y=133.6, width=56, height=16)])
        second["control_hit"] = dict(point=dict(x=142.4, y=145.6), recipient="percept-second-restore", receives_input=True)
        case["gallery_secondary_layout"] = second
        case["treatment"]["after"] = new_box
        case["recovery_routes"] = dict(boxes=dict(native=case["treatment"]["before"], secondary=new_box))
        result = viewport_observation(case, 640, "enlarged", viewport, "reference")
        self.assertEqual(result["placed"]["control_box"], new_box)
        self.assertEqual(result["native"]["control_box"], case["treatment"]["before"])
        for defect in ("missing measurement", "drifting native", "wrong recipient", "wrong size"):
            with self.subTest(defect=defect):
                bad = deepcopy(case)
                if defect == "missing measurement":
                    del bad["gallery_secondary_layout"]
                elif defect == "drifting native":
                    bad["gallery_layout"]["labels"]["action"]["bounds"]["x"] += 1
                elif defect == "wrong recipient":
                    bad["gallery_secondary_layout"]["control_hit"]["recipient"] = "lb-restore"
                else:
                    bad["gallery_secondary_layout"]["labels"]["action"]["font_css_px"] = 14
                with self.assertRaises(ValueError):
                    viewport_observation(bad, 640, "enlarged", viewport, "reference")
