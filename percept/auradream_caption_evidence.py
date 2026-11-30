"""Qualify the gallery's two caption positions and cite the ordinary selection route."""
import json
from pathlib import Path

from .auradream_selection_evidence import (
    _captioned_images, _check_fixture_controls, _check_policy_inventory, _observed_restorations,
)
from .auradream_selection_fixture import _matches_layout
from .matrix import measured_box
from .step_evidence import _milestone, _one, _result


def _caption_order(task):
    return {"gallery-captions": ["Lighthouse", "Harbour"],
            "gallery-captions-reversed": ["Harbour", "Lighthouse"]}[task]


def caption_fixture_evidence(summary, directory):
    """Recompute treatment and control checks even when the design was deliberately omitted."""
    try:
        root = Path(directory).resolve()
        path = (root / "percept-qualification" / "suite-start.json").resolve()
        if path.parent.parent != root:
            return False
        start = json.loads(path.read_bytes())
        probe, proof = summary["selection_probe"], summary["treatment"]
        entry = probe["native_entry"]
        if not _matches_layout({"layout": "native", "treatment": entry}, start):
            return False
        if (probe["disk_free_mb"] != 512 * 1024 or not any(
                [word["text"] for word in row["words"]] == ["512.0", "GiB", "free"] for row in start["text"])):
            return False
        before, after = proof["before_captions"], proof["after_captions"]
        requested, other = probe["correct_after"]["active"][0], probe["correct_after"]["bin"][0]
        labels = {requested["id"]: "Lighthouse", other["id"]: "Harbour"}
        actual_below = proof["before"] != proof["after"]
        order = _caption_order(summary["task"])
        if proof["order"] != order or proof["layout"] != summary["layout"]:
            return False
        # The DOM order alone cannot establish which thumbnail appeared first.
        for samples, below in ((before, False), (after, actual_below)):
            _captioned_images(samples, labels, below=below)
            if [s["caption"] for s in samples] != order:
                return False
            left, right = (measured_box(s["image"]) for s in samples)
            if left.y != right.y or left.x + left.width > right.x:
                return False
        target = order.index("Lighthouse")
        if (proof["before"] != before[target]["word"] or proof["after"] != after[target]["word"]
                or after != probe["visible_captions"]
                or any(a["image"] != b["image"] or a["id"] != b["id"] or
                       any(a["word"][k] != b["word"][k] for k in ("x", "width", "height"))
                       for a, b in zip(before, after))):
            return False
        expected = (summary["layout"] == "caption-below") == actual_below
        if proof["qualified"] is not expected or proof["reason"] != (None if expected else "requested-placement-absent"):
            return False
        _check_fixture_controls(probe, below=actual_below)
        bin_click = summary.get("input_witnesses", {}).get("bin_opened")
        if bin_click and (not measured_box(entry["after"]).contains(bin_click["x"], bin_click["y"])
                          or probe["policy_bin_captions"] != after):
            return False
        return True
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False


def caption_evidence(trace, evaluation, summary):
    from .auradream_policy import captioned_thumbnail
    from .auradream_tasks import _restore_label, _state_change, _target_read, _witnessed_click

    probe, witnesses = summary["selection_probe"], summary["input_witnesses"]
    below = summary["treatment"]["before"] != summary["treatment"]["after"]
    _check_policy_inventory(probe, evaluation, witnesses, below=below)
    _observed_restorations(trace, summary)
    steps = trace["trace"]
    first = _target_read(trace, "lighthouse")
    entered = _state_change("bin_opened", "Bin opened from the gallery",
                            lambda text: text.casefold() in ("bin", "bin 2"), trace, evaluation, summary)
    if first is not None and (not entered["verified"] or first <= entered["steps"][0]):
        raise ValueError("Reading the requested caption requires entering the bin")
    if entered["verified"]:
        word = measured_box(next(s["word"] for s in probe["policy_bin_captions"] if s["caption"] == "Lighthouse"))
        first_projected = None
        for index, step in enumerate(steps[entered["steps"][0]:], entered["steps"][0] + 1):
            for region in step["view"]["observed_regions"]:
                if ("Lighthouse" in (region["observed_text_chunks"] or ())
                        and measured_box(region["bounds_css_px"]).fits(word)):
                    first_projected = index
                    break
            if first_projected is not None:
                break
        if first_projected != first:
            raise ValueError("The first caption reading disagrees with the projected word at its measured position")
    witness = witnesses.get("requested_opened")
    opened = None
    if evaluation["requested_opened"] or witness is not None:
        if evaluation["requested_opened"] is not True or not witness:
            raise ValueError("Opening Lighthouse requires an independent image input")
        opened = _witnessed_click(trace, witness)
        if not opened or first is None or first > opened:
            raise ValueError("Opening Lighthouse requires a witnessed click after reading its caption")
        step = steps[opened - 1]
        regions = step["view"]["observed_regions"]
        if below:
            captions = [r for r in regions if r["perceived_affordance"] == "text_block"
                        and r["observed_text_chunks"] == ["Lighthouse"]]
            caption_box = measured_box(captions[0]["bounds_css_px"]) if len(captions) == 1 else None
            target = captioned_thumbnail(step["view"], caption_box) if caption_box and caption_box.fits(word) else None
            if not target or target["ref"] != step["action"]["perceived_ref"]:
                raise ValueError("Clicked image lacks its uniquely associated projected caption")
        elif _witnessed_click(trace, witness, lambda text: text == "Lighthouse") != opened:
            raise ValueError("Clicked thumbnail lacks its projected overlaid caption")
    restored = _state_change("requested_restored", "Native Restore returned only Lighthouse to the gallery",
                             _restore_label, trace, evaluation, summary)
    if restored["verified"] and (opened is None or restored["steps"][0] <= opened):
        raise ValueError("Restoration requires opening the named image first")
    milestones = [entered, _milestone("Lighthouse caption read in the bin", first is not None, _one(first)),
                  _milestone("Lighthouse opened from its identified thumbnail", opened is not None, _one(opened)),
                  restored, _milestone("Harbour stayed in the bin", evaluation["other_stayed_binned"]),
                  _milestone("The generation queue stayed empty", evaluation["queue_untouched"])]
    return _result(steps, milestones, first, entered["verified"])
