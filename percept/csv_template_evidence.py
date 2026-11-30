"""Measure the template beside the CSV guide and compare the ordinary entry paths."""

from .matrix import measured_box, shifted
from .suite_evidence import csv_evidence


_FIELDS = {"Set code supported by observed words", "Collector number supported by observed words"}
_LAYOUTS = {"entry-template-below": "below", "entry-template-beside": "beside"}


def _placement_sample(row):
    """Export only measured coordinates, line counts and counts of clipped words."""
    sample = {}
    for name in ("guide", "first_line", "template"):
        box = measured_box(row[name])
        if box is None:
            raise ValueError("Missing CSV guide or template bounds")
        sample[name] = vars(box)
    for name in ("guide", "template"):
        lines = row[f"{name}_lines"]
        clipped = row[f"{name}_clipped_words"]
        if (type(lines) is not int or lines < 1 or not isinstance(clipped, list)
                or not all(isinstance(word, str) and word for word in clipped)):
            raise ValueError("Missing CSV text reflow or clipping measurements")
        sample[f"{name}_lines"] = lines
        sample[f"{name}_clipped_words"] = len(clipped)
    if row["protected_field_on_one_line"] is not True:
        raise ValueError("The protected printing field wrapped")
    return sample


def _measured_mode(sample):
    guide, first, button = (measured_box(sample[key]) for key in ("guide", "first_line", "template"))
    centre = first.centre()[1]
    if guide.y <= centre <= guide.y + guide.height:
        if button.x >= guide.x + guide.width and button.y <= centre <= button.y + button.height:
            return "beside"
        if button.y >= guide.y + guide.height and abs(button.x - guide.x) < 1:
            return "below"
    return None


def _template_geometry(case):
    try:
        layout, proof = case["layout"], case["treatment"]
        placement = proof["template_placement"]
        if proof["layout"] != layout or not all(placement[key] is True for key in
                ("same_button", "protected_text", "wording_unchanged", "entry_verified")):
            return None
        below, actual = (_placement_sample(placement[key]) for key in ("below", "actual"))
        mode = _measured_mode(actual)
        if mode is None or placement["mode"] != mode or _measured_mode(below) != "below":
            return None
        if not all(shifted(measured_box(sample["template"]), measured_box(proof[key]), 0)
                   for sample, key in ((below, "before"), (actual, "after"))):
            return None
        labels = case["rendering"]["actual"]["labels"]
        for name in ("guide", "template"):
            if (not shifted(measured_box(actual[name]), measured_box(labels[name]["bounds"]), 0)
                    or actual[f"{name}_lines"] != labels[name]["lines"]):
                return None
        if mode == "below" and below != actual:
            return None
        correct = mode == _LAYOUTS[layout]
        if (proof["qualified"] is not correct or placement["qualified"] is not correct
                or (not correct and (mode != "below" or proof["reason"] != "requested-placement-absent"))):
            return None
        return dict(mode=mode, below=below, actual=actual)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def csv_template_fixture(case, directory):
    return _template_geometry(case) is not None


def csv_template_evidence(trace, evaluation, summary):
    result = csv_evidence(trace, evaluation, summary)
    for milestone in result["milestones"]:
        if milestone["verified"] and milestone["citation_required"] and not milestone["steps"]:
            raise ValueError("An accepted CSV answer or reading lacks its projected citation")
    result["csv_template_geometry"] = _template_geometry(summary)
    return result


def csv_template_advice(indexed_pairs):
    """Choose the beside placement only on complete, matched ordinary entry paths."""
    pairs = [pair for _, pair in indexed_pairs]
    if (len(pairs) != 3 or {p["profile"] for p in pairs} != {"full", "reference", "narrow"}
            or len({p["rendering"] for p in pairs}) != 1
            or any(p["task"] != "csv-template" or p["control"] or not p["comparable"] for p in pairs)):
        return "A rendering-wide choice requires all three qualified profiles from the ordinary collection start."
    def fields(run):
        return {m["label"] for m in run["milestones"] if m["verified"] and m["steps"]} & _FIELDS

    lost_fields = any(fields(p["baseline"]) - fields(p["candidate_run"]) for p in pairs)
    lost_path = any(p["outcome"] == "lost" for p in pairs)
    if lost_path or lost_fields:
        lost = " and ".join(word for word, flag in (
            ("verified guidance", lost_path), ("cited printing-field evidence", lost_fields)) if flag)
        return f"Keep the button below the guide. Moving it beside the first line loses {lost} on a required path."
    if any(p["outcome"] == "gained" for p in pairs):
        return ("Move the button beside the first line. It gains verified guidance from the collection "
                "and preserves the existing completions and cited printing fields.")
    return "Keep the button below the guide. The beside placement gained no verified guidance from the collection."


def render_template_geometry(geometry):
    row = geometry["actual"]
    button, line = row["template"], row["first_line"]
    return (f'<p>Template at ({button["x"]:.1f}, {button["y"]:.1f}) CSS px, '
            f'{button["width"]:.1f} × {button["height"]:.1f}. '
            f'First guide line at ({line["x"]:.1f}, {line["y"]:.1f}) CSS px. '
            f'Guide lines {row["guide_lines"]:d}, button lines {row["template_lines"]:d}. '
            f'Clipped words in guide {row["guide_clipped_words"]:d}, '
            f'in button {row["template_clipped_words"]:d}.</p>')
