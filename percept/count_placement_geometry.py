"""Verify the enlarged count's position against independent captures of the preview and native Apply."""
from .apply_label_evidence import _recipient_matches, _without_label
from .core import Box
from .draft_wrap import read, status_words
from .matrix import measured_box
from .preview_height_evidence import _count_positions
from .preview_width_geometry import _status_start
from .suite_matrix import _digest


def _measure(capture, sample, width):
    viewport = Box(0, 0, width, 852)
    if (capture["width"], capture["height"], capture["dpr"], capture["scope"]) != (width, 852, 2, "open dialog"):
        raise ValueError(f"Expected the enlarged {width} px preview dialog")
    controls = capture["controls"]
    buttons = {control["label"]: control["bounds"] for control in controls}
    measured = [{"text": control["label"], **control["bounds"]} for control in controls]
    if (len(controls) != 4 or set(buttons) != {"×", "Cancel", "Preview draft", "Apply"}
            or any(control["disabled"] is not False for control in controls)
            or any(not measured_box(box) or not viewport.fits(measured_box(box)) for box in buttons.values())
            or measured != sample["buttons"]):
        raise ValueError("The measured buttons must match the four visible, enabled preview controls")

    _count_positions(capture)
    _status_start(capture, sample)
    status = measured_box(sample["status"])
    words = [measured_box(word) for word in sample["words"]]
    if (not status or not viewport.fits(status) or sample["font_css_px"] != 20
            or any(not box or not status.fits(box) for box in words)):
        raise ValueError("The enlarged status must contain all the independently captured word ranges")
    return buttons, status_words(capture, sample)


def _geometry(original, preview, summary, row, arm, width=375):
    measurements = summary["count_placement"]
    proof = measurements["preview"]
    routes = {"native"} if row.get("layout", "native") == "native" else {"native", "secondary"}
    probes = summary["treatment"]["route_probes"]
    phases = {f"route-proof-{route}-preview" for route in routes}
    if (arm not in ("current", "beside-actions") or proof["arm"] != arm or proof["qualified"] is not True
            or proof["other_dom_unchanged"] is not True or probes.keys() != routes
            or set(measurements) != {"preview", *phases} or any(measurements[phase] != proof for phase in phases)):
        raise ValueError("Expected the declared count placement in the policy preview and every independent Undo probe")
    before, after = proof["original"], proof["actual"]
    old_buttons, old_count = _measure(original, before, width)
    buttons, count = _measure(preview, after, width)
    offset = after["status"]["y"] - before["status"]["y"]
    if (before["immediately_before_apply"] is not False
            or after["immediately_before_apply"] is not (arm == "beside-actions")
            or before["font"] != after["font"]
            or dict(before["status"], y=after["status"]["y"]) != after["status"]
            or [dict(w, y=w["y"] + offset) for w in before["words"]] != after["words"]):
        raise ValueError("The enlarged status must retain its words, line breaks and dimensions at the requested height")

    apply = measured_box(buttons["Apply"])
    if old_buttons["Apply"] != buttons["Apply"]:
        raise ValueError("The native Apply button moved")
    if arm == "current":
        if before != after or original != preview:
            raise ValueError("The current preview changed during the placement check")
    else:
        status, prior_button = measured_box(after["status"]), measured_box(buttons["Preview draft"])
        if (status.x != apply.x or status.width != apply.width
                or not prior_button.y + prior_button.height <= status.y < status.y + status.height <= apply.y
                or count[0]["y"] <= old_count[0]["y"]):
            raise ValueError("The count must move down between Preview draft and Apply")

    wrap = summary["draft_wrap"]["preview"]["actual"]
    if (wrap["words"] != after["words"] or wrap["padding_inline_css_px"] != 0
            or wrap["padding_inline_end_css_px"] != 0 or row["boxes"].keys() != routes
            or not all(measured_box(box) for box in row["boxes"].values())):
        raise ValueError("Count placement requires the same unpadded status and a box for each Undo")

    label = summary["apply_label"]
    common = dict(arm="short", original="Use this draft", actual="Apply", bounds=buttons["Apply"])
    centre = dict(zip(("x", "y"), apply.centre()))
    _, text_bounds = _without_label(preview, "Apply", buttons["Apply"])
    rendering = summary["rendering"]["actual"]["labels"]["apply"]
    if (any(label[k] != v for k, v in common.items())
            or rendering["bounds"] != text_bounds or rendering["lines"] != 1 or rendering["clipped"] is not False):
        raise ValueError("Expected the short Apply label at its measured position")
    for probe in probes.values():
        label_proof = probe["apply_label"]
        if (any(label_proof[k] != v for k, v in common.items())
                or not _recipient_matches(label_proof["activation"], "Apply", centre, 1)):
            raise ValueError("Each Undo probe must activate the same short Apply label")
    return dict(buttons=buttons, count_words=count, native_undo=row["boxes"]["native"],
                original_preview_sha256=_digest(original))


def geometry(evidence, summary, preview, row, arm, width=375):
    if read(evidence, "draft-wrap-original.json") != preview:
        raise ValueError("The native wrap check must leave the positioned, short-label preview intact")
    return _geometry(read(evidence, "count-placement-original.json"), preview, summary, row, arm, width)
