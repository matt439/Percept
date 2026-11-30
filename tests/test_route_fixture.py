from unittest import TestCase

from percept.route_fixture import route_fixture_evidence


def summary(task="undo-routes", dual=True, omitted=False):
    gallery = task == "gallery-routes"
    candidate = "dual-restore" if gallery else "native-plus-raised"
    layout = candidate if dual else "native"
    viewport = dict(width=1000, height=700)
    native = dict(x=700, y=550, width=64, height=32)
    boxes = {"native": native}
    if dual and not omitted:
        boxes["secondary"] = dict(native, x=160, y=126) if gallery else dict(native, y=250)
    probes = {}
    for name, box in boxes.items():
        probes[name] = dict(box=box.copy(), point=dict(x=box["x"]+32, y=box["y"]+16),
                            recipient=name, trusted=True, restored=True, control_removed=True,
                            **({"queue_empty": True} if gallery else {"controls_retired": True}))
    proof = dict(layout=layout, before=native.copy(), after=boxes.get("secondary", native).copy(),
                 qualified=not omitted, reason="requested-placement-absent" if omitted else None,
                 route_probes=probes)
    return dict(task=task, layout=layout, treatment=proof, recovery_routes=dict(boxes=boxes),
                rendering=dict(actual=dict(viewport=viewport)))


class RecoveryFixtureTests(TestCase):
    def test_native_dual_and_declared_omission_keep_their_own_probe_requirements(self):
        for task in ("undo-routes", "gallery-routes"):
            for dual, omitted in ((False, False), (True, False), (True, True)):
                with self.subTest(task=task, dual=dual, omitted=omitted):
                    self.assertTrue(route_fixture_evidence(summary(task, dual, omitted), None))
            missing = summary(task, omitted=True)
            missing["treatment"]["qualified"] = True
            self.assertFalse(route_fixture_evidence(missing, None))

    def test_a_working_native_route_cannot_cover_a_bad_secondary_probe(self):
        for task in ("undo-routes", "gallery-routes"):
            for key, value in (("recipient", "native"), ("point", {"x": 735, "y": 566}),
                               ("trusted", False), ("restored", False), ("control_removed", False)):
                record = summary(task)
                record["treatment"]["route_probes"]["secondary"][key] = value
                with self.subTest(task=task, key=key):
                    self.assertFalse(route_fixture_evidence(record, None))
            record = summary(task)
            del record["treatment"]["route_probes"]["secondary"]
            self.assertFalse(route_fixture_evidence(record, None))

    def test_coherent_displacement_to_the_wrong_anchor_invalidates_each_placement(self):
        for task in ("undo-routes", "gallery-routes"):
            record = summary(task)
            probe = record["treatment"]["route_probes"]["secondary"]
            for box in (probe["box"], record["treatment"]["after"], record["recovery_routes"]["boxes"]["secondary"]):
                box["x"] += 20
            probe["point"]["x"] += 20
            with self.subTest(task=task):
                self.assertFalse(route_fixture_evidence(record, None))
