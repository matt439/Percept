"""Connect the gallery-to-bin route to its admitted observations and native inputs."""
from .matrix import measured_box
from .step_evidence import _milestone, _one, _result


def _captioned_images(samples, labels, *, below=False):
    images = {}
    for sample in samples:
        image, word = measured_box(sample["image"]), measured_box(sample["word"])
        image_id = sample["id"]
        if (type(image_id) is not int or image_id not in labels or image_id in images
                or sample["caption"] != labels[image_id] or not image or not word
                or sample["word_in_capture"] is not True or sample["clickable_image_in_capture"] is not True
                or any(image.overlaps(other) for other in images.values())):
            raise ValueError("The identifying caption lacks its own readable and clickable thumbnail")
        if below:
            if not (image.x <= word.x and word.x + word.width <= image.x + image.width
                    and 0 <= word.y - image.y - image.height <= word.height):
                raise ValueError("The identifying caption is outside the strip below its image")
        elif not image.fits(word):
            raise ValueError("The identifying caption lies outside its clickable thumbnail")
        images[image_id] = image
    if images.keys() != labels.keys():
        raise ValueError("Missing a captioned thumbnail in the bin")
    return images


def _check_fixture_controls(probe, *, below=False):
    restore = measured_box(probe["native_restore"])
    if not restore or measured_box(probe["treated_restore"]) != restore or probe["restore_receives_input"] is not True:
        raise ValueError("Restore changed position or lost native input after placement")
    center = dict(zip(("x", "y"), restore.centre()))
    if probe["wrong_click"] != center or probe["correct_click"] != center:
        raise ValueError("Positive and negative controls require coordinate inputs on native Restore")
    # The deliberately wrong Restore exercises the same evaluator with the identities reversed.
    wrong = probe["wrong_after"]
    if ((probe["requested_seed"], probe["other_seed"]) != (2, 1)
            or len(wrong["active"]) != 1 or len(wrong["bin"]) != 1
            or wrong["active"][0]["seed"] != probe["other_seed"]
            or wrong["bin"][0]["seed"] != probe["requested_seed"]
            or wrong["active"][0]["id"] == wrong["bin"][0]["id"]
            or probe["wrong_outcome"]["bin_opened"] is not True
            or probe["wrong_outcome"]["requested_opened"] is not True
            or probe["wrong_outcome"]["requested_restored"] is not False
            or probe["wrong_outcome"]["other_stayed_binned"] is not False):
        raise ValueError("Wrong-image restoration lacks its negative inventory check")
    other, requested = wrong["active"][0], wrong["bin"][0]
    correct = {"active": [requested], "bin": [other]}
    outcome = probe["correct_outcome"]
    if probe["correct_after"] != correct or not all(outcome[key] is True for key in
            ("bin_opened", "requested_opened", "requested_restored", "other_stayed_binned")):
        raise ValueError("Positive restoration lacks its affirmative verdict and exact inventory")
    labels = {requested["id"]: "Lighthouse", other["id"]: "Harbour"}
    _captioned_images(probe["visible_captions"], labels, below=below)
    if probe["covered_caption_excluded"] is not True:
        raise ValueError("An opaque cover failed to exclude the identifying caption")


def _check_policy_inventory(probe, evaluation, witnesses, *, below=False):
    correct = probe["correct_after"]
    requested, other = correct["active"][0], correct["bin"][0]
    if evaluation["bin_opened"]:
        labels = {requested["id"]: "Lighthouse", other["id"]: "Harbour"}
        images = _captioned_images(probe["policy_bin_captions"], labels, below=below)
        point = witnesses.get("requested_opened")
        if point and not images[requested["id"]].contains(point["x"], point["y"]):
            raise ValueError("Requested image input misses its measured thumbnail")
    _check_final_inventory(probe, evaluation)


def _check_final_inventory(probe, evaluation):
    correct = probe["correct_after"]
    requested, other = correct["active"][0], correct["bin"][0]
    final = probe["final_inventory"]
    records = final["active"] + final["bin"]
    if len(records) != 2 or other not in records or requested not in records:
        raise ValueError("The two synthetic image records changed during the gallery task")
    if evaluation["other_stayed_binned"] is not (other in final["bin"]):
        raise ValueError("The other image's measured bin membership disagrees with its verdict")
    if evaluation["requested_restored"] and final != correct:
        raise ValueError("The claimed restoration disagrees with the measured gallery inventory")


def _observed_restorations(trace, summary):
    from .auradream_tasks import _restore_label, _witnessed_click

    probe, witnesses = summary["selection_probe"], summary["input_witnesses"]
    restore = measured_box(probe["native_restore"])
    requested = probe["correct_after"]["active"][0]["id"]
    records = probe.get("policy_restores")
    requested_witness = witnesses.get("requested_restored")
    if records is None:
        # Earlier selection traces only retained the witnessed restoration of the requested image.
        records = [dict(requested_witness, id=requested)] if requested_witness else []
    restored = {}
    pointer_index = (witnesses.get("bin_opened") or {}).get("pointer_index")
    for event in records:
        image_id, ordinal = event["id"], event["pointer_index"]
        if (type(image_id) is not int or image_id in restored or type(pointer_index) is not int
                or type(ordinal) is not int or ordinal <= pointer_index or not restore.contains(event["x"], event["y"])):
            raise ValueError("Invalid native Restore input sequence for the measured images")
        step = _witnessed_click(trace, event, _restore_label)
        if step is None:
            raise ValueError("A gallery inventory change lacks its applied native Restore click")
        if image_id == requested and requested_witness and any(
                requested_witness[key] != event[key] for key in ("x", "y", "pointer_index")):
            raise ValueError("Requested restoration disagrees with its native input witness")
        restored[image_id] = step
        pointer_index = ordinal
    if restored.keys() != {row["id"] for row in probe["final_inventory"]["active"]}:
        raise ValueError("Gallery membership changed without a matching native Restore input")
    return restored


def selection_evidence(trace, evaluation, summary):
    # The task catalog registers this function alongside the other AuraDream evidence hooks.
    from .auradream_tasks import _restore_label, _state_change, _target_read

    _check_policy_inventory(summary["selection_probe"], evaluation, summary["input_witnesses"])
    first = _target_read(trace, "bin", label_words=("bin", "2"))
    entered = _state_change("bin_opened", "Bin opened from the gallery",
                            lambda text: text.casefold() in ("bin", "bin 2"), trace, evaluation, summary)
    opened = _state_change("requested_opened", "Lighthouse read on its thumbnail and opened",
                           lambda text: text.casefold() == "lighthouse", trace, evaluation, summary)
    restored = _state_change("requested_restored", "Restore returned Lighthouse to the gallery",
                             _restore_label, trace, evaluation, summary)
    if entered["verified"] and (first is None or first > entered["steps"][0]):
        raise ValueError("Opening the bin lacks a prior reading of the measured entry")
    for earlier, later in ((entered, opened), (opened, restored)):
        if later["verified"] and (not earlier["verified"] or later["steps"][0] <= earlier["steps"][0]):
            raise ValueError("Gallery input witnesses do not support the requested route")
    restorations = _observed_restorations(trace, summary)
    milestones = [_milestone("Bin entry read in the gallery", first is not None, _one(first)),
                  entered, opened, restored,
                  _milestone("Harbour stayed in the bin", evaluation["other_stayed_binned"]),
                  _milestone("The generation queue stayed empty", evaluation["queue_untouched"])]
    other = summary["selection_probe"]["correct_after"]["bin"][0]["id"]
    if other in restorations:
        milestones.append(_milestone("Restore returned Harbour to the gallery", True, [restorations[other]]))
    return _result(trace["trace"], milestones, first, summary["milestones"]["isolated_start_verified"])
