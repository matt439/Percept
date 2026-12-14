"""Qualify the gallery's two caption positions and cite the ordinary selection route."""
import json
from pathlib import Path

from .auradream_selection_evidence import (
    _captioned_images, _check_final_inventory, _check_fixture_controls, _check_policy_inventory, _observed_restorations,
)
from .auradream_selection_fixture import _matches_layout
from .matrix import measured_box
from .step_evidence import _accepted, _milestone, _one, _result


def _caption_order(task):
    return {"gallery-captions": ["Lighthouse", "Harbour"],
            "gallery-captions-reversed": ["Harbour", "Lighthouse"],
            "gallery-caption-action": ["Lighthouse", "Harbour"],
            "gallery-caption-action-reversed": ["Harbour", "Lighthouse"]}[task]


def _native_gallery_start(summary, directory):
    root = Path(directory).resolve()
    path = (root / "percept-qualification" / "suite-start.json").resolve()
    if path.parent.parent != root:
        return False
    start = json.loads(path.read_bytes())
    probe = summary["selection_probe"]
    return (_matches_layout({"layout": "native", "treatment": probe["native_entry"]}, start)
            and probe["disk_free_mb"] == 512 * 1024 and any(
                [word["text"] for word in row["words"]] == ["512.0", "GiB", "free"] for row in start["text"]))


def caption_fixture_evidence(summary, directory):
    """Recompute treatment and control checks even when the design was deliberately omitted."""
    try:
        if not _native_gallery_start(summary, directory):
            return False
        probe, proof = summary["selection_probe"], summary["treatment"]
        entry = probe["native_entry"]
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


def _read_after_entry(trace, evaluation, summary):
    from .auradream_tasks import _state_change, _target_read

    steps = trace["trace"]
    first = _target_read(trace, "lighthouse")
    entered = _state_change("bin_opened", "Bin opened from the gallery",
                            lambda text: text.casefold() in ("bin", "bin 2"), trace, evaluation, summary)
    if first is not None and (not entered["verified"] or first <= entered["steps"][0]):
        raise ValueError("Reading the requested caption requires entering the bin")
    if entered["verified"]:
        samples = summary["selection_probe"]["policy_bin_captions"]
        word = measured_box(next(s["word"] for s in samples if s["caption"] == "Lighthouse"))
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
    return entered, first


def _check_thumbnail_association(step, word):
    from .auradream_policy import captioned_thumbnail

    captions = [r for r in step["view"]["observed_regions"] if r["perceived_affordance"] == "text_block"
                and r["observed_text_chunks"] == ["Lighthouse"]]
    caption_box = measured_box(captions[0]["bounds_css_px"]) if len(captions) == 1 else None
    target = captioned_thumbnail(step["view"], caption_box) if caption_box and caption_box.fits(word) else None
    if not target or target["ref"] != step["action"]["perceived_ref"]:
        raise ValueError("Clicked image lacks its uniquely associated projected caption")


def caption_evidence(trace, evaluation, summary):
    from .auradream_tasks import _restore_label, _state_change, _witnessed_click

    probe, witnesses = summary["selection_probe"], summary["input_witnesses"]
    below = summary["treatment"]["before"] != summary["treatment"]["after"]
    _check_policy_inventory(probe, evaluation, witnesses, below=below)
    _observed_restorations(trace, summary)
    steps = trace["trace"]
    entered, first = _read_after_entry(trace, evaluation, summary)
    witness = witnesses.get("requested_opened")
    opened = None
    if evaluation["requested_opened"] or witness is not None:
        if evaluation["requested_opened"] is not True or not witness:
            raise ValueError("Opening Lighthouse requires an independent image input")
        opened = _witnessed_click(trace, witness)
        if not opened or first is None or first > opened:
            raise ValueError("Opening Lighthouse requires a witnessed click after reading its caption")
        step = steps[opened - 1]
        if below:
            sample = next(s for s in probe["policy_bin_captions"] if s["caption"] == "Lighthouse")
            _check_thumbnail_association(step, measured_box(sample["word"]))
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


def caption_action_treatment(summary):
    """Recheck fixed word and image geometry and the ordinary input on both captions."""
    probe, proof = summary["selection_probe"], summary["treatment"]
    layout, order = summary["layout"], _caption_order(summary["task"])
    before, after = proof["before_captions"], proof["after_captions"]
    labels = {probe["correct_after"]["active"][0]["id"]: "Lighthouse", probe["correct_after"]["bin"][0]["id"]: "Harbour"}
    _captioned_images(before, labels, below=True)
    _captioned_images(after, labels, below=True)
    left, right = (measured_box(s["image"]) for s in before)
    inputs = probe["caption_inputs"]
    if (layout not in ("caption-below", "caption-action") or proof["layout"] != layout or proof["order"] != order
            or [s["caption"] for s in before] != order or left.y != right.y or left.x + left.width > right.x
            or len(inputs) != len(after) or before != summary["fixture"]["caption_start"]
            or after != probe["visible_captions"] or proof["before"] != before[order.index("Lighthouse")]["word"]
            or proof["after"] != proof["before"]):
        return False, False
    states = []
    for initial, placed, click in zip(before, after, inputs):
        button = placed["caption_button"]
        box, word = measured_box(placed["caption_box"]), measured_box(placed["word"])
        if (initial["caption_button"] is not None or initial != dict(placed, caption_button=None)
                or not box or not box.fits(word) or button not in (None, placed["caption_box"])
                or not all(placed["caption_style"][k] for k in ("font", "color", "background", "padding"))):
            return False, False
        active = button is not None
        if (click["trusted"] is not True or (click["x"], click["y"]) != word.centre()
                or click["id"] != placed["id"] or click["caption"] != placed["caption"]
                or click["recipient"] != ("caption" if active else "other")
                or click["opened_id"] != (placed["id"] if active else None)):
            return False, False
        states.append(active)
    matches = all(states) if layout == "caption-action" else not any(states)
    omitted = layout == "caption-action" and not any(states) and proof["reason"] == "requested-activation-absent"
    return matches and proof["reason"] is None, omitted


def caption_action_fixture_evidence(summary, directory):
    try:
        if not _native_gallery_start(summary, directory):
            return False
        matches, omitted = caption_action_treatment(summary)
        if not (matches or omitted) or summary["treatment"]["qualified"] is not matches:
            return False
        probe = summary["selection_probe"]
        _check_fixture_controls(probe, below=True)
        entry = summary["input_witnesses"].get("bin_opened")
        if entry is None:
            return "policy_bin_captions" not in probe
        return (measured_box(probe["native_entry"]["after"]).contains(entry["x"], entry["y"])
                and probe["policy_bin_captions"] == probe["visible_captions"])
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False


def _first_selection(trace, summary, entered, first_read, *, thumbnails_only=False):
    from .auradream_tasks import _witnessed_click

    probe, witnesses = summary["selection_probe"], summary["input_witnesses"]
    samples = {s["id"]: s for s in probe.get("policy_bin_captions", ())}
    events = probe["policy_selections"]
    routes = {"thumbnail": "image"}
    if not thumbnails_only:
        routes["caption"] = "caption_button"
    clicks, requested = [], None
    last = entered or 0
    for event in events:
        sample = samples[event["id"]]
        route = event["route"]
        if route not in routes:
            raise ValueError("The selected image needs an input route available in this layout")
        bounds = measured_box(sample[routes[route]])
        step = _witnessed_click(trace, event)
        if (not entered or not step or step <= last or not bounds or not bounds.contains(event["x"], event["y"])
                or event["trusted"] is not True or event["opened_id"] != event["id"]):
            raise ValueError("The first image and later selections need matching native input and lightbox records")
        if sample["caption"] == "Lighthouse" and requested is None:
            if first_read is None or first_read > step:
                raise ValueError("The requested image opened without a reading of its caption")
            if route == "caption" or bounds.fits(measured_box(sample["word"])):
                if _witnessed_click(trace, event, lambda chunk: chunk == "Lighthouse") != step:
                    raise ValueError("The clicked caption lacks a current label and control ref")
            else:
                _check_thumbnail_association(trace["trace"][step - 1], measured_box(sample["word"]))
            requested = {key: event[key] for key in ("x", "y", "pointer_index")}
        clicks.append(dict(image=sample["caption"], route=route, step=step))
        last = step
    if witnesses.get("requested_opened") != requested:
        raise ValueError("The requested opening disagrees with the trusted image selection sequence")
    # While the bin is open, every admitted click on either image or actionable
    # caption must have a lightbox witness. This also verifies a reported no-click.
    first = clicks[0] if clicks else None
    if entered:
        end = first["step"] - 1 if first else len(trace["trace"])
        targets = [measured_box(s[key]) for s in samples.values() for key in routes.values() if s[key] is not None]
        for step in trace["trace"][entered:end]:
            action = step["action"]
            if (action.get("type") == "pointer" and action.get("operation") == "click"
                    and step["receipt"]["status"] in ("applied", "no_effect")
                    and any(box.contains(**action["point_css_px"]) for box in targets)):
                raise ValueError("An earlier image click is missing its lightbox witness")
    return first, requested


def _final_images(probe):
    labels = {s["id"]: s["caption"] for s in probe["visible_captions"]}
    return {k: [labels[r["id"]] for r in probe["final_inventory"][field]]
            for k, field in (("gallery", "active"), ("bin", "bin"))}


def _check_paid_read(trace, reading):
    if trace["full_view"] or reading is None:
        return
    steps = trace["trace"]
    before, after = steps[reading - 2], steps[reading - 1]["view"]
    if (reading < 2 or not _accepted(before, "look") or before["receipt"]["new_view_id"] != after["view_id"]
            or before["action"]["point_css_px"] != after["fixation_css_px"]
            or before["view"]["budgets"]["looks_remaining"] - 1 != after["budgets"]["looks_remaining"]):
        raise ValueError("The constrained search must pay for its first reading of the caption")


def caption_row_placement_evidence(trace, evaluation, summary):
    from .auradream_tasks import _witnessed_click

    evidence = caption_evidence(trace, evaluation, summary)
    probe, witnesses = summary["selection_probe"], summary["input_witnesses"]
    entry = _witnessed_click(trace, witnesses["bin_opened"]) if "bin_opened" in witnesses else None
    reading = evidence["first_read_step"]
    _check_paid_read(trace, reading)
    selection, _ = _first_selection(trace, summary, entry, reading, thumbnails_only=True)
    restore = _witnessed_click(trace, witnesses["requested_restored"]) if "requested_restored" in witnesses else None
    # caption_evidence has already checked every changed record against a native
    # Restore click. Selective restoration must agree with that final inventory.
    if bool(restore) != (probe["final_inventory"] == probe["correct_after"]):
        raise ValueError("The selective restoration disagrees with the final image inventory")
    return dict(evidence, bin_entry_step=entry, first_selection=selection, restore_step=restore,
                final_images=_final_images(probe), terminal_step=len(trace["trace"]))


def caption_action_evidence(trace, evaluation, summary):
    from .auradream_tasks import _restore_label, _state_change, _witnessed_click

    probe, steps = summary["selection_probe"], trace["trace"]
    _check_final_inventory(probe, evaluation)
    restored_ids = _observed_restorations(trace, summary)
    entered, reading = _read_after_entry(trace, evaluation, summary)
    entry = next(iter(entered["steps"]), None)
    _check_paid_read(trace, reading)
    first, witness = _first_selection(trace, summary, entry, reading)
    opened = _witnessed_click(trace, witness) if witness else None
    restored = _state_change("requested_restored", "Native Restore returned only Lighthouse to the gallery",
                             _restore_label, trace, evaluation, summary)
    restore = next(iter(restored["steps"]), None)
    requested = probe["correct_after"]["active"][0]["id"]
    if (evaluation["requested_opened"] is not (opened is not None)
            or bool(restore) != (requested in restored_ids and probe["final_inventory"] == probe["correct_after"])
            or restore and (not opened or opened >= restore)):
        raise ValueError("The gallery verdict disagrees with its independently witnessed image path")
    first_label = f"First image selected: {first['image']} via {first['route']}" if first else "First image selected"
    milestones = [entered, _milestone("Lighthouse caption read in the bin", reading is not None, _one(reading)),
                  _milestone(first_label, first is not None, [first["step"]] if first else []),
                  _milestone("Lighthouse opened", opened is not None, _one(opened)), restored,
                  _milestone("Harbour stayed in the bin", evaluation["other_stayed_binned"]),
                  _milestone("The generation queue stayed empty", evaluation["queue_untouched"])]
    return dict(_result(steps, milestones, reading, bool(entry)), bin_entry_step=entry, first_selection=first,
                restore_step=restore, final_images=_final_images(probe), terminal_step=len(steps))
