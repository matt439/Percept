"""Verify the form's native submissions and persistence against its projected steps."""

from percept.core import Box
from percept.navigation_benchmark import passive_reading_check
from percept.replay import _valid_steps
from percept.task_evidence import control_path, paid_looks_before, projected_reading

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
            if (action.get("operation") != "click" or event["type"] != "click"
                    or target not in geometry or len(regions) != 1
                    or not Box(**regions[0]["bounds_css_px"]).contains(**point)
                    or not Box(**geometry[target]).contains(**point)
                    or any(abs(event[key] - point[key]) >= 1 for key in ("x", "y"))
                    or (target == "save" and "Save" not in (regions[0]["observed_text_chunks"] or ()))):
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


def _save_path(trace, events, clicks, geometry, submit, *, after, persisted):
    """Use the native submission's click and independently reloaded values."""
    witness = None
    if persisted:
        index = submit["event_index"]
        event = events[index]
        # Native MouseEvent coordinates can be integral. _native_steps already
        # matched this event to the dispatched fractional point and recipient.
        point = trace[clicks[index] - 1]["action"]["point_css_px"]
        witness = dict(pointer_index=sum(e["type"] == "click" for e in events[:index + 1]),
                       **point, recipient=event["target"])
    return control_path(trace, bounds=Box(**geometry["save"]), label="Save", recipient="save",
                        changed=persisted, witness=witness, after=after)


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
    reason = None
    if rejected:
        reason = projected_reading(trace, bounds=Box(**submits[0]["geometry"]["message"]),
                                   label=_reason(invalid), after=submits_at[0], affordance="text_block")
    reason_read = reason.step if reason else None
    expected = expected_values(invalid)
    accepted = (len(submits) == 2 and submits[-1]["accepted"] is True
                and submits[-1]["values"] == submits[-1]["stored"] == expected)
    good_edits = (len(edits) == 1 and reason_read is not None
                  and edits[0][1:] == (invalid, REPLACEMENTS[invalid])
                  and len(submits_at) == 2 and reason_read <= edits[0][0] < submits_at[1])
    saved = _reloaded(restored, expected)
    save_path = _save_path(trace, final["events"], clicks, initial["geometry"], submits[-1] if submits else None,
                           after=edits[-1][0] if edits else len(trace), persisted=accepted and saved)
    if save_path.action_step is not None and save_path.action_step != submits_at[-1]:
        raise ValueError("The admitted Save action differs from the persisted submission")
    success = bool(rejected and good_edits and save_path.action_step is not None)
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
                look_count=paid_looks_before(trace, len(trace) + 1),
                looks_to_reason=reason.looks if reason else None,
                submit_steps=submits_at, reason_step=reason_read, edits=[list(edit) for edit in edits],
                save_read_step=save_path.reading.step if save_path.reading else None,
                save_action_step=save_path.action_step,
                final_step=len(trace))
