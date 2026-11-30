"""Verify the form's native submissions and persistence against its projected steps."""

from percept.core import Box
from percept.navigation_benchmark import passive_reading_check
from percept.replay import _valid_steps
from percept.step_evidence import _looks_before

STORED = {"bay": "B1", "zone": "Z1"}
DRAFTS = {"bay": {"bay": "B", "zone": "Z9"}, "zone": {"bay": "B3", "zone": "Z"}}
REPLACEMENTS = {"bay": "B2", "zone": "Z4"}


def expected_values(invalid):
    return {**DRAFTS[invalid], invalid: REPLACEMENTS[invalid]}


def fixed_geometry(state):
    return {key: value for key, value in state["geometry"].items() if key != "message"}


def _reason(invalid):
    return f"{invalid.title()} needs {REPLACEMENTS[invalid]}"


def _placement(geometry, layout, invalid):
    message = Box(**geometry["message"])
    controls = [Box(**geometry[key]) for key in ("bay", "zone", "save")]
    labels = [Box(**bounds) for bounds in geometry["labels"].values()]
    if message.width <= 0 or message.height <= 0 or any(message.overlaps(box) for box in controls + labels):
        return False
    if layout == "above":
        form = Box(**geometry["form"])
        return abs(message.y + message.height + 8 - form.y) < 1 and abs(message.x - form.x) < 1
    field = Box(**geometry[invalid])
    return abs(message.x - field.x - field.width - 8) < 1 and abs(message.centre()[1] - field.centre()[1]) < 1


def _seeded(initial, invalid):
    return (initial["values"] == DRAFTS[invalid] and initial["stored"] == STORED
            and initial["focus"] == "heading" and not initial["events"] and not initial["submits"]
            and not initial["message"] and initial["geometry"]["message"] is None)


def _reloaded(state, values):
    return state["values"] == state["stored"] == values and not state["submits"] and not state["events"]


def _rejection(submit, invalid):
    return (submit["trusted"] is True and submit["accepted"] is False and submit["focus"] == "save"
            and submit["values"] == DRAFTS[invalid] and submit["stored"] == STORED
            and submit["message"] == _reason(invalid))


def fixture_qualified(record, layout, invalid):
    initial, probe = record["initial"], record["probe"]
    reject, success = probe["rejected"], probe["corrected"]
    expected = expected_values(invalid)
    rejected, accepted = success["submits"]
    edits = [e for e in success["events"] if e["type"] == "input"]
    return (record["disposed"] is True and probe["disposed"] is True and _seeded(initial, invalid)
            and reject["submits"] == [rejected] and _rejection(rejected, invalid)
            and _placement(rejected["geometry"], layout, invalid)
            and rejected["geometry"] == reject["geometry"]
            and fixed_geometry(initial) == fixed_geometry(reject) == fixed_geometry(success)
            and accepted["trusted"] is True and accepted["accepted"] is True
            and accepted["values"] == accepted["stored"] == expected and accepted["message"] == "Saved"
            and [e["target"] for e in edits] == [invalid] and edits[0]["data"] == REPLACEMENTS[invalid]
            and all(e["trusted"] is True for e in success["events"])
            and _reloaded(probe["reloaded"], expected))


def _regions(step, text):
    return [region for region in step["view"]["observed_regions"]
            if text in (region["observed_text_chunks"] or ())]


def _native_steps(events, trace, geometry):
    """Bind actual event order, point, receiver and payload to admitted input in the trace."""
    index = 0
    clicks, edits = {}, []
    for number, step in enumerate(trace, 1):
        action, view = step["action"], step["view"]
        kind = action["type"]
        if kind in ("look", "stop") or step["receipt"]["status"] not in ("applied", "no_effect"):
            continue
        if index >= len(events):
            raise ValueError("Admitted input lacks a native browser witness")
        if kind == "pointer":
            event = events[index]
            point, target = action["point_css_px"], event["target"]
            regions = [r for r in view["observed_regions"] if r["ref"] == action.get("perceived_ref")]
            if (event["type"] != "click" or target not in geometry or len(regions) != 1
                    or not Box(**regions[0]["bounds_css_px"]).contains(**point)
                    or not Box(**geometry[target]).contains(**point)
                    or any(abs(event[key] - point[key]) >= 1 for key in ("x", "y"))
                    or (target == "save" and regions[0] not in _regions(step, "Save"))):
                raise ValueError("The projected point or control differs from the form's actual click")
            clicks[index] = number
            index += 1
        elif kind in ("key", "type_text"):
            event = events[index]
            field = next((r for r in view["observed_regions"] if r["ref"] == view["focus_ref"]), None)
            if (not field or not field["can_type_if_focused"] or "focus_ring" not in field["visible_cues"]
                    or event["target"] not in ("bay", "zone")
                    or not Box(**field["bounds_css_px"]).overlaps(Box(**geometry[event["target"]]))):
                raise ValueError("The focused textbox and native input receiver differ")
            if kind == "key":
                if event["type"] != "select-all" or action["chord"] != "Control+A":
                    raise ValueError("Missing native selection")
                index += 1
            else:
                following = events[index:index + 2]
                if ([e["type"] for e in following] != ["beforeinput", "input"]
                        or any(e["data"] != action["text"] or e["target"] != event["target"] for e in following)):
                    raise ValueError("Native input differed from the projected edit")
                edits.append((number, event["target"], action["text"]))
                index += 2
        else:
            raise ValueError(f"Unexpected form action {kind}")
    if index != len(events) or any(e["trusted"] is not True for e in events):
        raise ValueError("Unexpected browser input")
    return clicks, edits


def evaluate(record, trace, invalid, layout, profile, control):
    if not trace or not _valid_steps(trace) or any(not step["action"] for step in trace):
        raise ValueError("Incomplete form correction trace")
    initial, final, restored = (record[k] for k in ("initial", "final", "reloaded"))
    clicks, edits = _native_steps(final["events"], trace, initial["geometry"])
    submits = final["submits"]
    save_clicks = [i for i in clicks if final["events"][i]["target"] == "save"]
    if [s["event_index"] for s in submits] != save_clicks or any(s["trusted"] is not True for s in submits):
        raise ValueError("Native save clicks and form submissions differ in number or order")
    submits_at = [clicks[i] for i in save_clicks]
    rejected = bool(submits and _rejection(submits[0], invalid)
                    and _placement(submits[0]["geometry"], layout, invalid))
    reason_read = None
    if rejected:
        actual_box = Box(**submits[0]["geometry"]["message"])
        reason_read = next((i for i, step in enumerate(trace, 1) if i > submits_at[0]
                            and any(r["perceived_affordance"] == "text_block"
                                    and Box(**r["bounds_css_px"]).overlaps(actual_box)
                                    for r in _regions(step, _reason(invalid)))), None)
    expected = expected_values(invalid)
    accepted = (len(submits) == 2 and submits[-1]["accepted"] is True
                and submits[-1]["values"] == submits[-1]["stored"] == expected)
    good_edits = (len(edits) == 1 and reason_read is not None
                  and edits[0][1:] == (invalid, REPLACEMENTS[invalid])
                  and len(submits_at) == 2 and reason_read <= edits[0][0] < submits_at[1])
    saved = _reloaded(restored, expected)
    success = bool(rejected and accepted and good_edits and saved)
    stop = trace[-1]["action"]
    claimed = stop.get("report_status") == "complete"
    intact = final["values"] == final["stored"] == expected if success else final["stored"] == STORED
    checked = (stop["type"] == "stop" and trace[-1]["receipt"]["status"] == "applied" and intact
               and _reloaded(restored, final["stored"])
               and (profile == "full" or passive_reading_check(trace)))
    if control == "false-stop":
        checked = checked and claimed and rejected and len(submits) == 1 and not edits and not success
    elif control == "wrong-field":
        other = "zone" if invalid == "bay" else "bay"
        checked = (checked and rejected and len(submits) == 2 and submits[-1]["accepted"] is False
                   and reason_read and len(edits) == 1 and edits[0][1:] == (other, REPLACEMENTS[invalid])
                   and final["values"] == {**DRAFTS[invalid], other: REPLACEMENTS[invalid]} and not success)
    else:
        checked = checked and claimed == success and not any(e[1] != invalid for e in edits)
    return dict(qualified=fixture_qualified(record, layout, invalid), checked=bool(checked),
                verified_success=success, claimed_complete=claimed, rejected=rejected, saved=saved,
                look_count=_looks_before(trace, len(trace) + 1),
                looks_to_reason=_looks_before(trace, reason_read) if reason_read else None,
                submit_steps=submits_at, reason_step=reason_read, edits=[list(edit) for edit in edits],
                final_step=len(trace))
