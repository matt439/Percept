"""Verify count placement and Apply wording against independent captures of the preview."""
from itertools import groupby

from .apply_label_evidence import ARMS as LABELS, _recipient_matches, _without_label
from .core import Box
from .draft_wrap import read, status_words
from .matrix import measured_box
from .preview_height_evidence import _count_positions
from .preview_width_geometry import _status_start
from .suite_matrix import _digest


def _measure(capture, sample, width, font_size, apply_text):
    viewport = Box(0, 0, width, 852)
    if (capture["width"], capture["height"], capture["dpr"], capture["scope"]) != (width, 852, 2, "open dialog"):
        raise ValueError(f"Expected the {width} px preview dialog")
    controls = capture["controls"]
    buttons = {control["label"]: control["bounds"] for control in controls}
    measured = [{"text": control["label"], **control["bounds"]} for control in controls]
    if (len(controls) != 4 or set(buttons) != {"×", "Cancel", "Preview draft", apply_text}
            or any(control["disabled"] is not False for control in controls)
            or any(not measured_box(box) or not viewport.fits(measured_box(box)) for box in buttons.values())
            or measured != sample["buttons"]):
        raise ValueError("The measured buttons must match the four visible, enabled preview controls")

    _count_positions(capture)
    _status_start(capture, sample)
    status = measured_box(sample["status"])
    words = [measured_box(word) for word in sample["words"]]
    if (not status or not viewport.fits(status) or sample["font_css_px"] != font_size
            or any(not box or not status.fits(box) for box in words)):
        raise ValueError("The status must use the requested text size and contain all the captured word ranges")
    return buttons, status_words(capture, sample)


def _count_visibility(sample, words, label):
    """Corroborate the phrase range and ancestor clipping against the captured word boxes."""
    clip = measured_box(sample.get("count_clip_bounds"))
    lines = [" ".join(word["text"] for word in group) for _, group in groupby(words, key=lambda w: w["y"])]
    x, y = min(w["x"] for w in words), min(w["y"] for w in words)
    bounds = dict(x=x, y=y, width=max(w["x"] + w["width"] for w in words) - x,
                  height=max(w["y"] + w["height"] for w in words) - y)
    if (not clip or not measured_box(sample["status"]).fits(clip) or not clip.fits(measured_box(bounds))
            or label["clipped"] is not False or label["bounds"] != bounds or label["lines"] != len(lines)
            or label["font_css_px"] != sample["font_css_px"]):
        raise ValueError("The full count must match the rendered lines and fit within the measured clipping bounds")
    return dict(count_lines=lines, count_clip_bounds=sample["count_clip_bounds"], count_clipped=label["clipped"])


def _geometry(original, preview, summary, row, arm, width=375, *, rendering="enlarged", label_arm="short"):
    measurements = summary["count_placement"]
    proof = measurements["preview"]
    routes = {"native"} if row.get("layout", "native") == "native" else {"native", "secondary"}
    probes = summary["treatment"]["route_probes"]
    phases = {f"route-proof-{route}-preview" for route in routes}
    together = arm == "beside-actions-together"
    if (arm not in ("current", "beside-actions", "beside-actions-together") or proof["arm"] != arm or proof["qualified"] is not True
            or proof["other_dom_unchanged"] is not True or probes.keys() != routes
            or set(measurements) != {"preview", *phases} or any(measurements[phase] != proof for phase in phases)):
        raise ValueError("Expected the declared count placement in the policy preview and every independent Undo probe")
    before, after = proof["original"], proof["actual"]
    font_size = {"default": 16, "enlarged": 20}[rendering]
    apply_text = LABELS[label_arm]
    old_buttons, old_count = _measure(original, before, width, font_size, apply_text)
    buttons, count = _measure(preview, after, width, font_size, apply_text)
    offset = after["status"]["y"] - before["status"]["y"]
    if (before["immediately_before_apply"] is not False or after["immediately_before_apply"] is not (arm != "current")
            or before["font"] != after["font"] or [w["text"] for w in before["words"]] != [w["text"] for w in after["words"]]):
        raise ValueError("The status must retain its wording, source order and font at the declared placement")
    if not together and (dict(before["status"], y=after["status"]["y"]) != after["status"]
                         or [dict(w, y=w["y"] + offset) for w in before["words"]] != after["words"]):
        raise ValueError("The status must retain its words, line breaks and dimensions at the requested height")
    if together and len({w["y"] for w in count}) != 1:
        raise ValueError("The candidate footer must render the three count words on one line")

    apply = measured_box(buttons[apply_text])
    if old_buttons[apply_text] != buttons[apply_text]:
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
    common = dict(arm=label_arm, original=LABELS["ordinary"], actual=apply_text, bounds=buttons[apply_text])
    centre = dict(zip(("x", "y"), apply.centre()))
    _, text_bounds = _without_label(preview, apply_text, buttons[apply_text])
    rendered_label = summary["rendering"]["actual"]["labels"]["apply"]
    if (any(label[k] != v for k, v in common.items())
            or rendered_label["bounds"] != text_bounds or rendered_label["lines"] != 1 or rendered_label["clipped"] is not False):
        raise ValueError("Expected the declared Apply label at its measured position")
    for probe in probes.values():
        label_proof = probe["apply_label"]
        if (any(label_proof[k] != v for k, v in common.items())
                or not _recipient_matches(label_proof["activation"], apply_text, centre, 1)):
            raise ValueError("Each Undo probe must activate the same Apply label")
    result = dict(buttons=buttons, count_words=count, native_undo=row["boxes"]["native"],
                  original_preview_sha256=_digest(original))
    # Earlier placements did not capture the ancestor clipping intersection.
    if together or "count_clip_bounds" in after:
        result.update(_count_visibility(after, count, summary["rendering"]["actual"]["labels"]["slots"]))
        footer = proof["footer_before_grouping"] if together else after
        result["footer_before_grouping_sha256"] = _digest(footer)
    return result


def _verify_label_change(untreated, labelled, bounds, label_arm):
    """Check the label on the original button before any status placement or accompanying reflow."""
    before, _ = _without_label(untreated, LABELS["ordinary"], bounds)
    after, _ = _without_label(labelled, LABELS[label_arm], bounds)
    if before != after or label_arm == "ordinary" and untreated != labelled:
        raise ValueError("The untreated preview changed beyond the declared Apply label")


def geometry(evidence, summary, preview, row, arm, width=375, *, rendering="enlarged", label_arm="short"):
    if read(evidence, "draft-wrap-original.json") != preview:
        raise ValueError("The native wrap check must leave the positioned preview intact")
    original = read(evidence, "count-placement-original.json")
    measured = _geometry(original, preview, summary, row, arm, width, rendering=rendering, label_arm=label_arm)
    if rendering == "default":
        untreated = read(evidence, "untreated-preview.json")
        _verify_label_change(untreated, original, summary["apply_label"]["bounds"], label_arm)
        measured["original_preview_sha256"] = _digest(untreated)
        measured["raised_undo"] = row["boxes"]["secondary"]
    return measured
