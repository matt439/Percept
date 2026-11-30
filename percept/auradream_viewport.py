"""Qualify the gallery rendering independently of Restore discovery and recovery."""
from math import isclose, isfinite

from .core import Box, visual_fields
from .demo import BASELINE, load_persona
from .matrix import measured_box


def field_extents(viewport, profile):
    field = load_persona(BASELINE)["enforced_sensor"]["field"]
    aperture, reading = visual_fields(viewport, viewport.centre(), field["aperture"], profile == "full")
    return {key: {"width": rect.width, "height": rect.height} for key, rect in (
        ("aperture_css_px", aperture), ("reading_area_css_px", reading))}


def _layout(sample, expected_view, direction, expected_box, control_id="lb-restore"):
    if sample["viewport"] != expected_view or sample["lightbox_direction"] != direction:
        raise ValueError("Gallery viewport or lightbox reflow differs from the declared rendering")
    labels = sample["labels"]
    control = measured_box(labels["action"]["bounds"])
    if control is None or expected_box != vars(control):
        raise ValueError("Restore did not occupy the measured placement")
    hit = sample["control_hit"]
    x, y = control.centre()
    if (hit["point"] != {"x": x, "y": y} or type(hit["receives_input"]) is not bool
            or hit["receives_input"] != (hit["recipient"] == control_id)):
        raise ValueError("Restore center has no corresponding hit-test witness")
    result = {}
    for key in ("action", "prompt"):
        label = labels[key]
        boxes = [measured_box(fragment) for fragment in label["fragments"]]
        if (not label["text"].strip() or not boxes or None in boxes or measured_box(label["bounds"]) is None
                or type(label["lines"]) is not int or label["lines"] != len({b.y for b in boxes})
                or type(label["clipped"]) is not bool):
            raise ValueError("Incomplete gallery label geometry")
        clip = label["clip"]
        if not all(type(clip[k]) in (int, float) and isfinite(clip[k]) for k in ("left", "top", "right", "bottom")):
            raise ValueError("Missing browser clipping bounds")
        clipped = any(b.x < clip["left"] - .5 or b.y < clip["top"] - .5
                      or b.x + b.width > clip["right"] + .5 or b.y + b.height > clip["bottom"] + .5 for b in boxes)
        if label["clipped"] != clipped:
            raise ValueError("Gallery clipping disagrees with the measured text fragments")
        result[key] = {"lines": label["lines"], "clipped": label["clipped"]}
    return dict(control_box=vars(control), center_hit=hit["receives_input"], labels=result)


def viewport_observation(case, width, rendering, start, profile):
    proof, treatment = case["rendering"], case["treatment"]
    expected_view = {"width": width, "height": 720, "dpr": 1}
    direction = {640: "column", 960: "row"}[width]
    scale = {"default": 1, "enlarged": 1.25}[rendering]
    original, actual, placed = proof["default"], proof["actual"], case["gallery_layout"]
    if (proof["name"] != rendering or proof["scale"] != scale or proof["qualified"] is not True
            or any(start[key] != value for key, value in expected_view.items())):
        raise ValueError("The requested gallery rendering was not installed")
    _layout(original, expected_view, direction, original["labels"]["action"]["bounds"])
    native = _layout(actual, expected_view, direction, treatment["before"])
    control_id = "lb-restore"
    if "recovery_routes" in case:
        boxes = case["recovery_routes"]["boxes"]
        if placed != actual or boxes["native"] != native["control_box"]:
            raise ValueError("Native Restore changed when installing the recovery routes")
        if ("secondary" in boxes) != ("gallery_secondary_layout" in case):
            raise ValueError("The second Restore requires its own layout measurements")
        if "secondary" in boxes:
            placed = case["gallery_secondary_layout"]
            control_id = "percept-second-restore"
            if boxes["secondary"] != treatment["after"] or placed["labels"]["prompt"] != actual["labels"]["prompt"]:
                raise ValueError("The secondary Restore or gallery prompt differs from the measured treatment")
    moved = _layout(placed, expected_view, direction, treatment["after"], control_id)
    if (placed["root_font_css_px"] != actual["root_font_css_px"]
            or not isclose(actual["root_font_css_px"], original["root_font_css_px"] * scale, abs_tol=.05)
            or placed["control_hit"]["receives_input"] is not treatment["center_receives_input"]):
        raise ValueError("Gallery rendering and placement measurements disagree")
    for key in ("prompt", "action"):
        before, current, after = (sample["labels"][key] for sample in (original, actual, placed))
        if (not (before["text"] == current["text"] == after["text"]) or before["font_css_px"] <= 0
                or not isclose(current["font_css_px"], before["font_css_px"] * scale, abs_tol=.05)
                or current["font_css_px"] != after["font_css_px"]):
            raise ValueError("Label wording or font size differs from the experiment")
    if actual["labels"]["action"]["text"].casefold() not in ("restore", "↶ restore"):
        raise ValueError("Expected the Restore control")
    viewport = {"width": width, "height": expected_view["height"]}
    extents = field_extents(Box(0, 0, **viewport), profile)
    if extents != case["policy"]["metrics"]["field_extents"]:
        raise ValueError("Measured policy field differs from the declared profile")
    return dict(viewport=viewport, **extents, font_css_px=actual["labels"]["action"]["font_css_px"],
                layout_direction=direction, native=native, placed=moved)
