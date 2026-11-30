"""Recheck the independent point-click probes for each installed recovery control."""

from .core import Box
from .decklab import LAYOUTS
from .matrix import measured_box, shifted


def _beside_anchor(layout, anchor, before, secondary):
    label = {"native-plus-heading": "heading", "native-plus-row": "row"}[layout]
    box, container = measured_box(anchor["box"]), measured_box(anchor["container"])
    if (anchor["kind"] != label or anchor["gap"] != 8 or anchor["unobstructed"] is not True
            or not box or not container or not container.fits(box) or not container.fits(secondary)):
        return False
    expected = Box(box.x + box.width + 8, box.centre()[1] - before.height / 2, before.width, before.height)
    return shifted(expected, secondary, 0)


def route_fixture_evidence(summary, directory):
    """An omitted candidate is intact only when its remaining native route was proven."""
    try:
        task, layout, proof = summary["task"], summary["layout"], summary["treatment"]
        layouts = {"undo-routes": LAYOUTS["undo-routes"], "gallery-routes": ("native", "dual-restore")}[task]
        if layout not in layouts or proof["layout"] != layout:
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
        if (layout == "native" or proof["qualified"] is not True or not shifted(secondary, after, 0)
                or boxes["native"].overlaps(secondary)):
            return False
        if layout == "native-plus-raised":
            return shifted(before, secondary, -300)
        if task == "undo-routes":
            return _beside_anchor(layout, proof["anchor"], before, secondary)
        expected = Box(.16 * viewport.width, .18 * viewport.height, before.width, before.height)
        return shifted(expected, secondary, 0)
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
