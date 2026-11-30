"""Recheck the independent point-click probes for each installed recovery control."""

from .core import Box
from .matrix import measured_box, shifted


def route_fixture_evidence(summary, directory):
    """An omitted candidate is intact only when its remaining native route was proven."""
    try:
        task, layout, proof = summary["task"], summary["layout"], summary["treatment"]
        candidate = {"undo-routes": "native-plus-raised", "gallery-routes": "dual-restore"}[task]
        if layout not in ("native", candidate) or proof["layout"] != layout:
            return False
        boxes = {name: measured_box(raw) for name, raw in summary["recovery_routes"]["boxes"].items()}
        probes = proof["route_probes"]
        if set(boxes) not in ({"native"}, {"native", "secondary"}) or probes.keys() != boxes.keys():
            return False
        before, after = measured_box(proof["before"]), measured_box(proof["after"])
        view = summary["rendering"]["actual"]["viewport"]
        viewport = measured_box(dict(x=0, y=0, width=view["width"], height=view["height"]))
        if not viewport or not shifted(before, boxes["native"], 0):
            return False
        for name, box in boxes.items():
            probe = probes[name]
            point = probe["point"]
            if (not box or not viewport.fits(box) or not shifted(box, measured_box(probe["box"]), 0)
                    or not all(type(point[k]) in (int, float) for k in ("x", "y"))
                    or not box.contains(point["x"], point["y"]) or probe["recipient"] != name
                    or any(probe[key] is not True for key in ("trusted", "restored", "control_removed"))):
                return False
            checked_state = "controls_retired" if task == "undo-routes" else "queue_empty"
            if probe[checked_state] is not True:
                return False
        secondary = boxes.get("secondary")
        if not secondary:
            if not shifted(before, after, 0):
                return False
            if layout == "native":
                return proof["qualified"] is True
            return proof["qualified"] is False and proof["reason"] == "requested-placement-absent"
        if layout != candidate or proof["qualified"] is not True or not shifted(secondary, after, 0):
            return False
        if task == "undo-routes":
            return shifted(before, secondary, -300) and not boxes["native"].overlaps(secondary)
        expected = Box(.16 * viewport.width, .18 * viewport.height, before.width, before.height)
        return shifted(expected, secondary, 0) and not boxes["native"].overlaps(secondary)
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
