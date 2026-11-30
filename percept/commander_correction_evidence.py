"""Tie the browser's correction verdict to projected words, focus and candidate input."""

from .commander_correction_checks import _unsaved
from .commander_correction_policy import (
    CANDIDATE, GUIDANCE, QUERY, candidate_region, focused_field, no_match_region, text_region,
)
from .core import Box
from .matrix import measured_box
from .step_evidence import _accepted, _milestone, _one, _result


def _reading(view, target, predicate):
    if target is None:
        return False
    viewport = Box(0, 0, **view["viewport_css_px"])
    rounded = Box(**target.rounded(view["geometry_grid_css_px"], viewport))
    return any(predicate(region) and rounded.fits(Box(**region["bounds_css_px"]))
               for region in view["observed_regions"])


def _typed_after_selection(steps, index):
    if index < 2:
        return False
    selection, entry = steps[index - 2:index]
    selected = focused_field(selection["view"])
    field = focused_field(entry["view"])
    action, receipt = entry["action"], entry["receipt"]
    return (selected and field and _accepted(selection, "key") and selection["action"]["chord"] == "Control+A"
            and "Control+A" in selection["view"]["allowed_key_chords"]
            and action["type"] == "type_text" and action["action_id"] == receipt["action_id"]
            and action["view_id"] == receipt["view_id"] == entry["view"]["view_id"]
            and selection["receipt"]["new_view_id"] == action["view_id"]
            and Box(**field["bounds_css_px"]).contains(*Box(**selected["bounds_css_px"]).centre())
            and receipt["status"] in ("applied", "no_effect"))


def _private_correction(steps, witness, evaluation):
    """Associate each delivered edit with its native selection, committed input and search response."""
    start, requests = witness["start"], witness["requests"]
    typo = "Marwym"
    empty = next((i for i, request in enumerate(requests) if request["operation"] == "search"
                  and request["query"] == typo and request["matches"] == []), None)
    if (evaluation != witness["evaluation"] or not evaluation["initial_no_match"] or empty is None
            or not start["focused"] or not start["empty_response"] or start["result_count"] != 0
            or start["typo"] != typo or start["message"] != "No available commander matches “Marwym”."):
        raise ValueError("The Commander trace lacks the witnessed focused, empty starting search")
    if (evaluation["editor_unsaved"] is not _unsaved(witness["editor"])
            or evaluation["verified_success"] is not all(evaluation[key] for key in (
                "initial_no_match", "corrected_query", "selected_commander", "editor_unsaved"))):
        raise ValueError("The Commander outcome differs from the measured editor and search milestones")
    delivered = [(i, step) for i, step in enumerate(steps, 1)
                 if step["receipt"]["status"] in ("applied", "no_effect")]
    keys = [step for _, step in delivered if step["action"]["type"] == "key"]
    key_events = witness["selections"]
    if len(keys) != len(key_events) or any(
            step["action"]["chord"] != "Control+A" or not focused_field(step["view"])
            or not event["trusted"] or not event["focused"] or not (event["ctrl"] or event["meta"])
            or event["key"].casefold() != "a" for step, event in zip(keys, key_events)):
        raise ValueError("Projected select-all actions differ from the native focused-field keys")
    edits = [(i, step) for i, step in delivered if step["action"]["type"] == "type_text"]
    setup, *inputs = witness["inputs"]
    if setup.get("before") != "" or setup.get("after") != typo or not setup["trusted"] or len(inputs) != len(edits):
        raise ValueError("Projected edits differ from the native input events")
    query = repeated = None
    corrected_response = next((i for i, req in enumerate(requests) if i > empty and req["operation"] == "search"
                               and req["query"] == QUERY and CANDIDATE in req["matches"]), None)
    for (index, step), event in zip(edits, inputs):
        if (not _typed_after_selection(steps, index) or not event["trusted"] or not event["focused"]
                or event["type"] != "insertText" or event["text"] != step["action"]["text"]
                or event["start"] != 0 or event["end"] != len(event["before"]) or event["after"] != event["text"]
                or (step["receipt"]["status"] == "applied") != (event["before"] != event["after"])):
            raise ValueError("A projected correction lacks its ordinary, bounded replacement input")
        if event["before"] == typo:
            if event["after"] == QUERY and corrected_response is not None:
                query = index
            elif event["after"] == typo:
                repeated = index
    clicks = [(i, step) for i, step in delivered if step["action"]["type"] == "pointer"
              and step["action"]["operation"] == "click"]
    selected = None
    if witness["clicks"]:
        click = witness["clicks"][-1]
        if (click["trusted"] and click["pointer"] and click["candidate"] == CANDIDATE and click["query"] == QUERY
                and witness["heading"] == witness["detail"] == CANDIDATE and corrected_response is not None
                and any(row["operation"] == "detail" and row["candidate"] == CANDIDATE
                        for row in requests[corrected_response + 1:])):
            ordinal = click["pointer_ordinal"]
            if type(ordinal) is not int or not 1 <= ordinal <= len(clicks):
                raise ValueError("Native candidate click has no corresponding policy pointer input")
            index, step = clicks[ordinal - 1]
            point = step["action"]["point_css_px"]
            # clientX/Y on the click event are integer CSS pixels; the request may be fractional.
            if (query is not None and query < index and _accepted(step, "pointer")
                    and all(0 <= point[axis] - click[axis] < 1 for axis in ("x", "y"))
                    and any(region["ref"] == step["action"]["perceived_ref"] and candidate_region(region)
                            and Box(**region["bounds_css_px"]).contains(**point)
                            for region in step["view"]["observed_regions"])):
                selected = index
    for flag, observed in (("corrected_query", query), ("selected_commander", selected), ("repeated_mistype", repeated)):
        if evaluation[flag] is not (observed is not None):
            raise ValueError(f"The {flag} verdict differs from the projected and native Commander inputs")
    return query, repeated, selected


def correction_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    treatment = summary.get("treatment", {})
    guide_box = measured_box(treatment.get("after"))
    empty_box = measured_box(treatment.get("no_match_box"))
    query, repeated, candidate = _private_correction(steps, summary["correction"], evaluation)
    no_match = guidance = selection = None
    for index, step in enumerate(steps, 1):
        view, action = step["view"], step["action"]
        if query is not None and index > query:
            break
        if not no_match and _reading(view, empty_box, no_match_region):
            no_match = index
        if not guidance and _reading(view, guide_box, lambda region: text_region(region, GUIDANCE)):
            guidance = index
        if (_accepted(step, "key") and action["chord"] == "Control+A" and focused_field(view)
                and "Control+A" in view["allowed_key_chords"] and guidance and no_match):
            selection = index
    milestones = [
        _milestone("Empty search response read", bool(no_match), _one(no_match)),
        _milestone("Correction guidance read", bool(guidance), _one(guidance)),
        _milestone("Text selected in the observed focused field", bool(selection), _one(selection)),
        _milestone("Corrected query submitted", evaluation.get("corrected_query"), _one(query)),
        _milestone("Requested Commander selected", evaluation.get("selected_commander"), _one(candidate)),
        _milestone("Editor remained unsaved", evaluation.get("editor_unsaved")),
    ]
    if repeated:
        label = ("Original query repeated after reading the cue" if guidance and guidance <= repeated else
                 "Original query repeated before reading the cue")
        milestones.append(_milestone(label, True, [repeated]))
    elif not query and steps and _accepted(steps[-1], "stop"):
        label = ("Search stopped after reading the cue without a corrected query" if guidance else
                 "Search stopped before reading the correction cue")
        milestones.append(_milestone(label, True, [len(steps)]))
    return _result(steps, milestones, guidance, evaluation.get("initial_no_match"))
