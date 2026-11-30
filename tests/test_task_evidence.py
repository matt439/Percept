import unittest

from percept.core import Box
from percept.task_evidence import control_path, projected_reading


TARGET = Box(10, 10, 40, 20)
OTHER = Box(60, 10, 40, 20)


def button(ref, box, text="Clear"):
    return dict(ref=ref, bounds_css_px=box.rounded(4, Box(0, 0, 120, 60)),
                observed_text_chunks=[text] if text else None,
                perceived_affordance="button_like", pointer_permission="click_and_hover")


def step(number, kind, regions, *, status="applied", ref=None, point=None):
    view_id, action_id = f"v{number}", f"a{number}"
    action = dict(view_id=view_id, action_id=action_id, type=kind)
    if kind == "pointer":
        action.update(operation="click", perceived_ref=ref, point_css_px=point)
    return dict(view=dict(view_id=view_id, viewport_css_px=dict(width=120, height=60),
                          geometry_grid_css_px=4, observed_regions=regions),
                action=action, receipt=dict(view_id=view_id, action_id=action_id, status=status))


def witness(index, x, *, recipient="native"):
    return dict(pointer_index=index, x=x, y=20, recipient=recipient)


class TaskEvidenceTests(unittest.TestCase):
    def path(self, steps, proof, *, changed=True, bounds=TARGET, after=0):
        return control_path(steps, label="Clear", recipient="native", changed=changed,
                            bounds=bounds, after=after, witness=proof)

    def test_projected_read_and_admitted_activation_across_views(self):
        steps = [step(1, "look", []), step(2, "pointer", [button("r1", TARGET)], status="no_effect",
                                          ref="r1", point=dict(x=20, y=20)),
                 step(3, "pointer", [button("r2", TARGET), button("r3", OTHER)],
                      ref="r2", point=dict(x=20, y=20))]
        path = self.path(steps, witness(2, 20))
        self.assertEqual((2, "v2", "r1", 1, 3),
                         (path.reading.step, path.reading.view_id, path.reading.ref,
                          path.reading.looks, path.action_step))
        for bad in (witness(1, 20), witness(2, 21), witness(2, 20, recipient="other")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.path(steps, bad)
        steps[-1]["receipt"]["action_id"] = "unrelated"
        with self.assertRaises(ValueError):
            self.path(steps, witness(2, 20))

    def test_same_label_on_another_control_cannot_prove_change(self):
        steps = [step(1, "pointer", [button("r1", TARGET), button("r2", OTHER)],
                      ref="r2", point=dict(x=80, y=20))]
        miss = self.path(steps, None, changed=False)
        self.assertEqual("r1", miss.reading.ref)
        self.assertIsNone(miss.action_step)
        for changed, proof in ((True, witness(1, 80, recipient="other")), (True, witness(1, 80)),
                               (True, None), (False, witness(1, 20))):
            with self.subTest(changed=changed, proof=proof), self.assertRaises(ValueError):
                self.path(steps, proof, changed=changed)
        # Even an app witness at the target point cannot rescue the wrong projected ref.
        steps[0]["action"]["point_css_px"]["x"] = 20
        with self.assertRaises(ValueError):
            self.path(steps, witness(1, 20))

    def test_only_a_read_at_the_measured_position_and_time_counts(self):
        steps = [step(1, "look", [button("offscreen-decoy", TARGET)]),
                 step(2, "look", [button("correct", TARGET)]),
                 step(3, "pointer", [button("moved", OTHER)], ref="moved", point=dict(x=80, y=20))]
        boxes = {1: None, 2: TARGET, 3: OTHER}
        path = self.path(steps, witness(1, 80), bounds=boxes.get)
        self.assertEqual((2, 3), (path.reading.step, path.action_step))
        self.assertEqual(3, self.path(steps, witness(1, 80), bounds=boxes.get, after=2).reading.step)
        with self.assertRaises(ValueError):
            self.path(steps, witness(1, 80), bounds=boxes.get, after=3)
        steps[1]["view"]["observed_regions"].append(button("ambiguous", TARGET))
        with self.assertRaises(ValueError):
            projected_reading(steps, bounds=boxes.get, label="Clear")
