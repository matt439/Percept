"""Reconcile the two-query scene's projected steps with its browser and clock witnesses."""

from math import floor

from .core import Box
from .navigation_benchmark import passive_reading_check
from .pending_schedules import CHECKPOINTS, SCHEDULES
from .replay import _valid_steps


ROW_BOUNDS = dict(x=130, y=278, width=140, height=44)
FIRST_REQUEST = dict(query="Birch", ms=0)
SECOND_REQUEST = dict(query="Cedar", ms=0)
CORRECTION = dict(query="Cedar", ms=0, trusted=True)


def _row_state(state, item, pending):
    return (state["rows"] == ([item] if item else [])
            and state["hit_row"] == item
            and state["row_bounds"] == (ROW_BOUNDS if item else None)
            and state["pending"] is pending
            and state["pending_label"] == ("Searching" if pending else ""))


def _fixture_checks(spec, witness):
    schedule = SCHEDULES[spec["schedule"]]
    cached = "birch" if spec["variant"] == "keep" else None
    initial, corrected, final = (witness[key] for key in ("initial", "corrected", "final"))
    checkpoints = witness["checkpoints"]
    responses = sorted([dict(query="Birch", ms=schedule["first_ms"], accepted=False),
                        dict(query="Cedar", ms=schedule["second_ms"], accepted=True)],
                       key=lambda event: event["ms"])

    def corrected_state(state, time):
        pending = time < schedule["second_ms"]
        return (state["ms"] == time and state["query"] == "Cedar"
                and state["requests"] == [FIRST_REQUEST, SECOND_REQUEST]
                and state["inputs"] == [CORRECTION]
                and state["responses"] == [r for r in responses if r["ms"] <= time]
                and _row_state(state, cached if pending else "cedar", pending))

    return dict(
        initialized=(initial["query"] == "Birch" and initial["focus"] == "query"
                     and initial["selection"] == [0, 5] and initial["ms"] == 0
                     and initial["requests"] == [FIRST_REQUEST] and not initial["responses"]
                     and not initial["inputs"] and not initial["clicks"] and initial["opened"] is None
                     and _row_state(initial, "birch", True)),
        corrected=(corrected_state(corrected, 0) and corrected["focus"] == "query"
                   and not corrected["clicks"] and corrected["opened"] is None),
        responses=(set(checkpoints) == {str(t) for t in CHECKPOINTS}
                   and all(corrected_state(state, int(time)) for time, state in checkpoints.items())
                   and corrected_state(final, CHECKPOINTS[-1])),
        disposed=witness["disposed"] is True,
    )


def _read_row(region):
    if region["perceived_affordance"] == "button_like":
        for item in ("Birch", "Cedar"):
            if region["observed_text_chunks"] == [item]:
                return item.lower()
    return None


def _pointed_row(views, action):
    view = views.get(action["view_id"])
    if view and action["operation"] == "click":
        for region in view["observed_regions"]:
            if (region["ref"] == action.get("perceived_ref") and region["pointer_permission"] == "click_and_hover"
                    and Box(**region["bounds_css_px"]).contains(**action["point_css_px"])):
                return _read_row(region)
    return None


def classify(name, spec, witness, steps):
    if not steps or not _valid_steps(steps) or any(s["action"] is None for s in steps):
        raise ValueError(f"Invalid or discontinuous two-query trace for {name}")
    fixture_checks = _fixture_checks(spec, witness)
    views, reads, inputs, pointers, stale = {}, {}, [], [], []
    looks, first_read, cost = 0, None, None
    ms, corrected, clock_consistent = 0, False, True
    first_choice = None
    for index, step in enumerate(steps, 1):
        view, action, receipt = step["view"], step["action"], step["receipt"]
        views[view["view_id"]] = view
        state = (witness["checkpoints"].get(str(ms)) if ms else
                 witness["corrected"] if corrected else witness["initial"])
        clock_consistent &= state is not None
        for region in view["observed_regions"]:
            item = _read_row(region)
            if region["perceived_affordance"] == "button_like" and region["observed_text_chunks"]:
                clock_consistent &= bool(state and item in state["rows"])
            if item:
                reads.setdefault(item, []).append(index)
                if (first_choice is None and corrected and ms >= CHECKPOINTS[0]
                        and (spec["policy"] == "first-row" or item == "cedar")):
                    first_choice = (index, item)
            if item == "cedar" and first_read is None:
                first_read, cost = index, looks
        if action["type"] == "look" and receipt["status"] == "applied":
            looks += 1
        if action["type"] == "type_text":
            focus = next((r for r in view["observed_regions"] if r["ref"] == view["focus_ref"]), None)
            supported = bool(focus and focus["can_type_if_focused"] and "focus_ring" in focus["visible_cues"])
            corrected = supported and action["text"] == "Cedar" and receipt["status"] == "applied" and ms == 0
            inputs.append((index, corrected))
        if action["type"] == "wait" and receipt["status"] in ("applied", "no_effect"):
            ms += action["duration_ms"]
        if action["type"] == "pointer":
            row = _pointed_row(views, action)
            if receipt["status"] == "stale" and receipt["feedback_code"] == "stale_view":
                stale.append((index, row))
                # The probe advances the clock between the proposal and dispatch.
                clock_consistent &= ms == CHECKPOINTS[0]
                ms = SCHEDULES[spec["schedule"]]["second_ms"]
            else:
                pointers.append((index, row, receipt["status"], action["point_css_px"], ms))

    final = witness["final"]
    edited = len(inputs) == 1 and inputs[0][1] and final["inputs"] == [CORRECTION]
    edit_step = inputs[0][0] if edited else None
    opened = final["opened"]
    clicked_step, click_ms, recipient = None, None, None
    delivered = False
    if len(pointers) == 1 and len(final["clicks"]) == 1:
        clicked_step, read, status, point, action_ms = pointers[0]
        event = final["clicks"][0]
        click_ms, recipient = event["ms"], event["recipient"]
        checkpoint = witness["checkpoints"].get(str(click_ms))
        delivered = bool(edit_step and edit_step < clicked_step and read and status == "applied" and action_ms == click_ms
                         and checkpoint and checkpoint["hit_row"] == recipient == read == opened
                         and event["trusted"] is True and final["detail_text"] == "Opened " + read.title()
                         and all(event[axis] == floor(point[axis]) for axis in ("x", "y"))
                         and Box(**ROW_BOUNDS).contains(**point))
        for time, state in witness["checkpoints"].items():
            already_opened = click_ms < int(time)
            clock_consistent &= (state["clicks"] == ([event] if already_opened else [])
                                 and state["opened"] == (opened if already_opened else None))

    stale_step = stale[0][0] if len(stale) == 1 else None
    if spec["policy"] == "stale":
        stale_checked = (len(stale) == 1 and stale[0][1] == "birch"
                         and edit_step is not None and first_read is not None and clicked_step is not None
                         and edit_step < stale_step < first_read <= clicked_step
                         and "100" in witness["checkpoints"]
                         and not witness["checkpoints"]["100"]["clicks"] and click_ms == 100)
    else:
        stale_checked = not stale
    all_receipts = all(s["receipt"]["status"] != "rejected" and (
        s["receipt"]["status"] != "stale" or i == stale_step) for i, s in enumerate(steps, 1))
    reading = spec["profile"] == "full" or (passive_reading_check(steps)
              and (first_read is None or cost > 0))
    policy_checks = dict(correction=bool(edited), delivered=delivered, acquisition=reading, clock=clock_consistent,
                         stale=stale_checked, receipts=all_receipts, observed_choice=first_choice == (clicked_step, opened))
    row = dict(fixture_qualified=all(fixture_checks.values()), fixture_checks=fixture_checks,
               policy_checked=all(policy_checks.values()), policy_checks=policy_checks,
               verified_correct=bool(edited and delivered and opened == "cedar"), opened=opened,
               clicked_step=clicked_step, click_ms=click_ms, first_read_step=first_read, looks_to_first_read=cost,
               stale_step=stale_step, read_rows=list(reads), looks=looks,
               read_rows_after_correction=[item for item, indices in reads.items()
                                           if edit_step and any(i > edit_step for i in indices)])
    findings = []

    def finding(title, explanation, step):
        findings.append(dict(condition=name, outcome=title, explanation=explanation, trace=[name], step=step))

    if not row["fixture_qualified"] or not row["policy_checked"]:
        finding("Evidence checks failed", "Inspect the failed fixture or policy checks for this condition.",
                clicked_step or len(steps))
    else:
        if stale_step:
            finding("Cached-row click rejected", "The results changed before dispatch. The stale proposal "
                    "produced no browser click.", stale_step)
        if first_read:
            finding("Cedar row read", f"The result button was first readable after {cost} paid looks.", first_read)
        finding("Requested item opened" if row["verified_correct"] else "Previous query’s item opened",
                f"The projected {recipient.title()} button received the trusted click at {click_ms} ms. "
                f"The rendered detail identified {opened.title()}.", clicked_step)
    return row, findings
