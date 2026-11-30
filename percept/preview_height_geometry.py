"""Verify the 375 px preview comparison against independent browser captures."""
from pathlib import Path

from .decklab import SUITE
from .draft_wrap import read, status_words


def _word_box(capture, text):
    boxes = [word["box"] for row in capture["text"] for word in row["words"] if word["text"] == text]
    if len(boxes) != 1:
        raise ValueError(f"Expected one visible preview anchor {text!r}")
    return boxes[0]


def verify_preview_pair(baseline_directory, higher_directory):
    """Check both measured layouts and return the CSS coordinates behind the comparison."""
    directories = [Path(folder) / SUITE for folder in (baseline_directory, higher_directory)]
    cases = [read(folder, "summary.json") for folder in directories]
    before, after = [case["draft_wrap"]["preview"] for case in cases]
    baseline, higher = [read(folder, "preview.json") for folder in directories]
    if (before["layout"] != "after-open" or after["layout"] != "after-open-high"
            or before["qualified"] is not True or after["qualified"] is not True):
        raise ValueError("Missing qualified baseline or higher status layout")
    if (read(directories[0], "draft-wrap-original.json") != read(directories[1], "draft-wrap-original.json")
            or before["original"] != after["original"] or before["actual"] != after["wrapped"]):
        raise ValueError("The higher layout did not start from the same enlarged, wrapped preview")
    if any((scene["width"], scene["height"], scene["dpr"], scene["scope"]) != (375, 852, 2, "open dialog")
           for scene in (baseline, higher)):
        raise ValueError("Preview viewport or dialog differs")

    controls = baseline["controls"]
    buttons = {control["label"]: control["bounds"] for control in controls}
    expected_buttons = {"×", "Cancel", "Preview draft", "Use this draft"}
    if (controls != higher["controls"] or len(controls) != 4 or set(buttons) != expected_buttons
            or any(control["disabled"] for control in controls)):
        raise ValueError("The four ordinary preview buttons must match in both captures")
    ranges = [{"text": label, **box} for label, box in buttons.items()]
    if after["buttons_before"] != ranges or after["buttons_after"] != ranges:
        raise ValueError("Measured button bounds disagree with the independent preview captures")
    native, moved = [case["recovery_routes"]["boxes"]["native"] for case in cases]
    if native != moved:
        raise ValueError("Native Undo moved between preview layouts")

    original, relocated = before["actual"], after["actual"]
    geometry = ("font", "font_css_px", "content_width_css_px", "padding_inline_css_px", "padding_inline_end_css_px")
    if (any(original[key] != relocated[key] for key in geometry) or original["font_css_px"] != 20
            or original["padding_inline_css_px"] != 60 or original["padding_inline_end_css_px"] != 60):
        raise ValueError("Status font, width or three-em padding differs")
    prior, current = status_words(baseline, original), status_words(higher, relocated)
    count, open_word, slots = prior
    if not (count["y"] == open_word["y"] < slots["y"] and slots["x"] < count["x"]
            and next(word for word in original["words"] if word["y"] == slots["y"]) == slots):
        raise ValueError("Expected the split after '98 open' with 'slots' starting the following line")
    upward = count["y"] - current[0]["y"]
    # All the status words, including those outside the answer, must move together.
    if (upward <= 0 or len(original["words"]) != len(relocated["words"])
            or any({**new, "y": new["y"] + upward} != old
                   for old, new in zip(original["words"], relocated["words"]))):
        raise ValueError("The full wrapped status did not move upward by a single displacement")

    heading, intro = _word_box(higher, "Marwyn,"), _word_box(higher, "Picks")
    top = min(w["y"] for w in relocated["words"])
    bottom = max(w["y"] + w["height"] for w in relocated["words"])
    if not (heading["y"] + heading["height"] <= top <= bottom <= intro["y"]
            and _word_box(baseline, "Picks")["y"] < min(w["y"] for w in original["words"])):
        raise ValueError("Expected the raised status between the commander heading and the introduction")
    return dict(baseline_words=prior, higher_words=current, upward_css_px=upward,
                buttons=buttons, native_undo=native)
