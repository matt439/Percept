"""Check the ordinary and padded 375 px previews against the captured status and buttons."""
from pathlib import Path

from .decklab import SUITE
from .draft_wrap import read, status_words


def _status_start(capture, measurement):
    # The height anchor and the answer must belong to the same measured status.
    sources = {}
    for line in capture["text"]:
        source = sources.setdefault(line["source_node"], [])
        source.extend((word["source_index"], {"text": word["text"], **word["box"]}) for word in line["words"])
    expected = list(enumerate(measurement["words"]))
    if not expected or sum(words == expected for words in sources.values()) != 1:
        raise ValueError("The complete measurement must match the same visible status in the preview capture")
    return measurement["words"][0]


def verify_wrap_pair(padded_directory, ordinary_directory):
    """Qualify the change in line length with the status block and buttons in place."""
    directories = [Path(d) / SUITE for d in (padded_directory, ordinary_directory)]
    cases = [read(d, "summary.json") for d in directories]
    proofs = [case["draft_wrap"]["preview"] for case in cases]
    padded, ordinary = [read(d, "preview.json") for d in directories]
    if (any(p["qualified"] is not True for p in proofs)
            or [p["layout"] for p in proofs] != ["after-open", "native"]):
        raise ValueError("Expected qualified padded and ordinary status layouts")
    if (any(read(d, "draft-wrap-original.json") != ordinary for d in directories)
            or any(proof["original"] != proofs[1]["actual"] for proof in proofs)):
        raise ValueError("The two fixtures must start from the same ordinary preview")
    if any((c["width"], c["height"], c["dpr"], c["scope"]) != (375, 852, 2, "open dialog")
           for c in (padded, ordinary)):
        raise ValueError("Preview viewport or dialog differs")
    controls = ordinary["controls"]
    buttons = {button["label"]: button["bounds"] for button in controls}
    if (padded["controls"] != controls or len(controls) != 4
            or set(buttons) != {"×", "Cancel", "Preview draft", "Use this draft"}
            or any(button["disabled"] for button in controls)):
        raise ValueError("Expected the four ordinary enabled preview buttons in the same positions")
    routes = [case["recovery_routes"]["boxes"] for case in cases]
    if (routes[0] != routes[1] or set(routes[0]) != {"native"} or not routes[0]["native"]):
        raise ValueError("Expected native Undo alone at the same position in both fixtures")

    short, wide = [proof["actual"] for proof in proofs]
    if (short["font"] != wide["font"] or short["font_css_px"] != 20 or wide["font_css_px"] != 20
            or short["padding_inline_css_px"] != 60 or short["padding_inline_end_css_px"] != 60
            or wide["padding_inline_css_px"] != 0 or wide["padding_inline_end_css_px"] != 0
            or not 0 < short["content_width_css_px"] == wide["content_width_css_px"] - 120
            or [w["text"] for w in short["words"]] != [w["text"] for w in wide["words"]]):
        raise ValueError("Expected unchanged status text and font with three ems of padding on each side")
    start, original_start = _status_start(padded, short), _status_start(ordinary, wide)
    if start["y"] != original_start["y"] or start["x"] != original_start["x"] + 60:
        raise ValueError("Expected both status blocks at their original height and horizontal position")
    padded_words, ordinary_words = status_words(padded, short), status_words(ordinary, wide)
    count, qualifier, slots = padded_words
    if (len({w["y"] for w in ordinary_words}) != 1 or not count["y"] == qualifier["y"] < slots["y"]
            or slots["x"] >= count["x"] or next(w for w in short["words"] if w["y"] == slots["y"]) != slots):
        raise ValueError("Expected one ordinary count line and a padded line break just before 'slots'")
    return dict(padded_words=padded_words, ordinary_words=ordinary_words,
                buttons=buttons, native_undo=routes[0]["native"])
