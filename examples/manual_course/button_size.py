"""Check the measured checklist typography against the two private page captures."""
from math import isfinite

from percept.core import Box
from percept.matrix import measured_box

from .policy import LABEL


def _supported(task, layout):
    if task in ("clear-source", "untick-source"):
        return layout == "source"
    if task in ("clear-design", "untick-design"):
        return layout in ("native", "raised", "native-12")
    if task == "clear-size":
        return layout in ("native", "native-12", "native-13", "restored-11")
    return any(task == f"clear-placement-{size}" and layout in (f"native-{size}", f"raised-{size}")
               for size in (12, 13))


def classify_treatment(summary):
    """Compare the requested size and anchor with actual measurements, including the omission control."""
    layout, proof = summary["layout"], summary["treatment"]
    if not _supported(summary["task"], layout) or proof["layout"] != layout:
        return False, False
    typography = summary["typography"]
    before, actual = typography["before"], typography["actual"]
    box, native = measured_box(actual["button"]), measured_box(before["button"])
    if (not box or not native or proof["after"] != actual["button"]
            or proof["before"] != before["button"] or proof["center_receives_input"] is not True):
        return False, False
    if layout == "source":
        return before == typography["native_sized"] == actual and proof["reason"] is None, False
    if before["font_css_px"] != 11:
        return False, False
    position, _, size = layout.partition("-")
    x, y = (24, (proof["viewport"]["height"] - box.height) / 2) if position == "raised" else (native.x, native.y)
    anchored = abs(box.x - x) < .1 and abs(box.y - y) < .1
    matches = anchored and actual["font_css_px"] == int(size or 11)
    missing_size = (position == "native" and size in ("12", "13") and before == actual
                    and proof["reason"] == "requested-font-size-absent")
    missing_move = (position == "raised" and not anchored and actual["font_css_px"] == int(size or 11)
                    and actual == typography["native_sized"] and proof["reason"] == "requested-placement-absent")
    omitted = missing_size or missing_move
    return matches and proof["reason"] is None, omitted


def _measured(sample, viewport):
    box = measured_box(sample["button"])
    font = sample["font_css_px"]
    return (sample["label"] == LABEL and type(font) in (float, int) and isfinite(font) and font > 0
            and box and viewport.fits(box) and type(sample["scroll_y"]) in (int, float) and isfinite(sample["scroll_y"])
            and all(measured_box(sample[key]) for key in ("toolbar", "print", "tally"))
            and [word["text"] for word in sample["words"]] == LABEL.split()
            and all(measured_box(word["box"]) and box.fits(measured_box(word["box"])) for word in sample["words"]))


def _captured(sample, scene):
    lines = [line for line in scene["text"] if line["source_node"] in scene["target_sources"]]
    words = [{"text": word["text"], "box": word["box"]} for line in lines for word in line["words"]]
    return (scene["scope"] == "main" and len(lines) > 0
            and all(line["font_css_px"] == sample["font_css_px"] for line in lines)
            and words == sample["words"] and
            sum(control["bounds"] == sample["button"] and control["disabled"] is False
                for control in scene["controls"]) == 1)


def verify_typography(summary, start, treated):
    proof, samples = summary["treatment"], summary["typography"]
    before, sized, actual, restored = (samples[key] for key in ("before", "native_sized", "actual", "restored"))
    viewport = Box(0, 0, start["width"], start["height"])
    if (proof["viewport"] != {"width": viewport.width, "height": viewport.height}
            or (treated["width"], treated["height"]) != (viewport.width, viewport.height)
            or before != restored or not all(_measured(s, viewport) for s in (before, sized, actual))
            or not _captured(before, start) or not _captured(actual, treated)
            or any(sized[key] != actual[key] for key in ("font_css_px", "print", "tally", "toolbar", "scroll_y"))
            or any(sized["button"][key] != actual["button"][key] for key in ("width", "height"))):
        return False
    # The visual translation leaves each label word at its measured offset within the button.
    for left, right in zip(sized["words"], actual["words"]):
        for key in ("x", "y", "width", "height"):
            shift = actual["button"][key] - sized["button"][key] if key in ("x", "y") else 0
            if abs(left["box"][key] + shift - right["box"][key]) >= .1:
                return False
    if summary["layout"] == "restored-11":
        peak = samples["before_revert"]
        if not _measured(peak, viewport) or peak["font_css_px"] != 13 or before != actual:
            return False
    matches, omitted = classify_treatment(summary)
    return (matches and proof["qualified"] is True) or (omitted and proof["qualified"] is False)
