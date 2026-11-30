"""Reconcile label readings and native keyboard recipients for the Commander field comparison."""
from .commander_field_policy import FieldAssociation, field_citations
from .commander_keyboard import _controls_verified, _delivered, _focused_goal, _negative, _read, _rendering_verified
from .commander_keyboard_policy import BUILD, FIND
from .decklab import PIN, SUITE
from .decklab_tasks import SCENARIOS
from .demo import BASELINE, load_persona
from .matrix import measured_box
from .navigation_benchmark import passive_reading_check
from .replay import _public_steps, _valid_steps
from .suite_matrix import _digest, _fixture_intact
from .suite_types import SuiteCase


def first_observations(steps, find_step, box):
    observer = FieldAssociation()
    label = measured_box(box)
    views = {s["view"]["view_id"]: (i, s["view"]) for i, s in enumerate(steps, 1)}
    first, focus, looks, cost = [], None, 0, None
    for i, step in enumerate(steps, 1):
        if i > find_step:
            view = step["view"]
            observer.observe(view)
            if not first and observer.readings:
                citations = []
                for item in observer.readings:
                    n, reading = views[item["view_id"]]
                    region = next(r for r in reading["observed_regions"] if r["ref"] == item["ref"])
                    projected = measured_box(region["bounds_css_px"])
                    if label and projected and label.overlaps(projected):
                        citations.append(n)
                if len(citations) == len(observer.readings):
                    first, cost = sorted(set(citations)), looks
            if focus is None and any(r["ref"] == view["focus_ref"] and r["can_type_if_focused"]
                                     and "focus_ring" in r["visible_cues"] for r in view["observed_regions"]):
                focus = i
            if step["action"]["type"] not in ("look", "stop"):
                observer = FieldAssociation()
        looks += step["action"]["type"] == "look" and step["receipt"]["status"] == "applied"
    return first, cost, focus


def native_type(record):
    """A changed value alone is insufficient: require one native edit delivered to this field."""
    events = [e for e in record["events"] if e["type"] in ("beforeinput", "input")]
    return (record["dispatched"] is True and record["chord"] == "type_text" and record["text"] == "Marwyn"
            and record["before"]["search_focused"] and record["before"]["search_value"] == ""
            and record["after"]["search_focused"] and record["after"]["search_value"] == "Marwyn"
            and [(e["type"], e["value"]) for e in events] == [("beforeinput", ""), ("input", "Marwyn")]
            and all(e["trusted"] is True and e["focused"] is True and e["target"] == "search"
                    and e["input_type"] == "insertText" and e["data"] == "Marwyn" for e in events))


def focused_search(state, field):
    return (state["focus"] == "search" and state["search_focused"] is True and state["focus_visible"] is True
            and state["focus_box"] == field and state["dialog"] == "Commanders we could build"
            and state["focus_paint"] == {"style": "solid", "color": "rgb(17, 34, 85)", "width": "3px", "offset": "-3px"})


def native_dismissal(record):
    return (_delivered(record, "Escape") and record["before"]["search_focused"]
            and record["before"]["dialog"] == "Commanders we could build" and record["after"]["dialog"] is None
            and record["after"]["original_build_focused"]
            and any(e["type"] == "close" and e["trusted"] and e["target"] == "sheet" for e in record["events"])
            and any(e["type"] == "focusin" and e["trusted"] and e["target"] == "build" for e in record["events"]))


def native_clear(record):
    return (_delivered(record, "Escape") and record["before"]["search_value"] == "Marwyn"
            and record["after"]["search_value"] == "" and record["after"]["search_focused"]
            and record["after"]["dialog"] == record["before"]["dialog"] == "Commanders we could build"
            and any(e["type"] == "input" and e["target"] == "search" and e["trusted"] and e["value"] == ""
                    for e in record["events"]))


def controls(proof, layout):
    if layout == "obscured":
        return _controls_verified(proof, layout), None, None
    keyboard, pointer = proof["keyboard_control"], proof["pointer_control"]
    sheet = keyboard["sheet"]
    label = sheet["label"]
    glyph, heading, beside, field = (measured_box(label[k]) for k in ("box", "heading_slot", "beside_slot", "field"))
    location = None
    if (glyph and heading and beside and field and label["text"] == "Commander search"
            and label["font_css_px"] == 14 and label["visible"] is True
            and not beside.overlaps(heading) and not glyph.overlaps(field)):
        if heading.fits(glyph) and field.y - glyph.y - glyph.height > 32 and label["location"] == "heading":
            location = "heading"
        elif (beside.fits(glyph) and abs(field.x - glyph.x - glyph.width - 6) < 1
              and abs(field.centre()[1] - glyph.centre()[1]) <= 2 and label["location"] == "beside"):
            location = "beside"
    recipients = [e["target"] for hit in pointer["hits"] for e in hit["events"]
                  if e["type"] == "click" and e["trusted"] and e["detail"] == 1]
    route = [(s["chord"], s["before"]["focus"], s["after"]["focus"]) for s in keyboard["steps"] if s["dispatched"]]
    expected = [("Enter", "build", "head-close"), ("Tab", "head-close", "find-cards"),
                ("Tab", "find-cards", "find-commanders"), ("Enter", "find-commanders", "search"),
                ("type_text", "search", "search"), ("Escape", "search", "search"), ("Escape", "search", "build")]
    probes = [s for s in keyboard["steps"] if s["dispatched"]]
    order = label["control_order"]
    intact = bool(location and order and proof["layout"] == layout and pointer["verified"] and pointer["editor_unchanged"]
                  and recipients == pointer["recipients"] == ["build", "find-commanders", "search", "head-close"]
                  and route == expected and all(_delivered(s, s["chord"]) for s in probes[:4])
                  and focused_search(probes[3]["after"], label["field"])
                  and native_type(probes[4]) and native_clear(probes[5]) and native_dismissal(probes[6])
                  and keyboard["qualified"] and keyboard["route"] and keyboard["editor_unchanged"]
                  and proof["geometry_unchanged"] and sheet["before"] == sheet["after"]
                  and sheet["original_focus"] == "head-close" and sheet["actual_focus"] == "search")
    fixed = dict(geometry=sheet["after"], heading_slot=label["heading_slot"], beside_slot=label["beside_slot"],
                 field=label["field"], font=label["font_css_px"], control_order=order)
    return intact, location, fixed


def projected_path(steps, witness, profile):
    """Match every submitted input to the corresponding native record, in order."""
    requests = [(i, s) for i, s in enumerate(steps, 1) if s["action"]["type"] in ("key", "type_text")
                and s["receipt"]["status"] != "rejected"]
    records = witness["steps"]
    checked = len(requests) == len(records)
    associations = field_citations(steps)
    views = {s["view"]["view_id"]: (i, s["view"]) for i, s in enumerate(steps, 1)}
    citations = {}
    for (i, step), record in zip(requests, records):
        view, action, status = step["view"], step["action"], step["receipt"]["status"]
        chord = action.get("chord", action["type"])
        if chord != record["chord"]:
            checked = False
            continue
        if status == "stale":
            checked &= (record["dispatched"] is False and not any(
                e["trusted"] and e["type"] in ("keydown", "click", "input") for e in record["events"]))
            continue
        if chord == "type_text":
            association = associations.get(i)
            checked &= bool(association and action["text"] == "Marwyn" and status == "applied" and native_type(record))
            if not association:
                continue
            label_steps = []
            for citation in association["label"]:
                n, reading = views[citation["view_id"]]
                region = next(r for r in reading["observed_regions"] if r["ref"] == citation["ref"])
                text = region["observed_text_chunks"]
                checked &= bool(citations.get("find", i) < n <= i and text and region["pointer_permission"] == "none")
                if profile == "reference":
                    checked &= any(s["action"]["type"] == "look" and s["receipt"]["status"] == "applied"
                                   for s in steps[citations.get("find", i):n-1])
                label_steps.append(n)
            checked &= association["field"] == {"view_id": view["view_id"], "ref": view["focus_ref"]}
            citations.update(label=sorted(set(label_steps)), type=i)
        elif chord == "Enter":
            goal, key = (BUILD, "build") if "build" not in citations else (FIND, "find")
            expected = "build" if key == "build" else "find-commanders"
            hits = [e["target"] for e in record["events"] if e["type"] == "click" and e["trusted"] and e["detail"] == 0]
            checked &= (_delivered(record, chord) and _focused_goal(view, goal)
                        and record["before"]["focus"] == expected and hits == [expected] and status == "applied")
            citations[key] = i
        elif chord == "Escape" and record["after"]["search_focused"]:
            checked &= native_clear(record) and status == "applied" and "type" in citations
            citations["clear"] = i
        elif chord == "Escape":
            checked &= native_dismissal(record) and status == "applied" and "type" in citations
            citations["escape"] = i
        elif chord == "Tab":
            checked &= _delivered(record, chord)
        else:
            checked = False
    final = steps[-1]
    if "escape" in citations and final["action"].get("report_status") == "complete" and _focused_goal(final["view"], BUILD):
        citations["return"] = len(steps)
    success = list(citations) in (["build", "find", "label", "type", "clear", "escape", "return"],
                                 ["build", "find", "label", "type", "escape", "return"])
    if success:
        final_native = witness["final"]
        checked &= (final_native["original_build_focused"] is True and final_native["focus"] == "build"
                    and final_native["focus_visible"] is True and final_native["dialog"] is None)
    if not success:
        citations["last"] = len(steps)
    return checked, success, citations


def read_episode(directory, profile, layout, code, *, omitted=False):
    row = dict(profile=profile, layout=layout, browser=None, fixture_qualified=False, omission_detected=False,
               policy_checked=False, verified_success=None, start=None, fixed_sheet=None, citations={},
               description="Evidence incomplete.", errors=[])
    steps = []
    try:
        summary, envelope = _read(directory / SUITE / "summary.json"), _read(directory / "run.json")
        spec = SuiteCase(SCENARIOS["commander-discovery"], profile, "default", "coverage")
        proof, witness = summary["treatment"], summary["keyboard_episode"]
        initial = witness["initial"]
        intact = (_fixture_intact(envelope, summary, directory, spec, PIN) and summary["task"] == "commander-field"
                  and summary["layout"] == layout and _rendering_verified(summary["rendering"], initial))
        probe, location, fixed = controls(proof, layout)
        matched = layout == "obscured" or location == layout
        row.update(browser=summary["browser_version"], fixed_sheet=fixed, measured_location=location,
                   fixture_qualified=bool(code == 0 and intact and probe and matched and proof["qualified"]),
                   omission_detected=bool(omitted and code == 1 and intact and probe and location == "heading"
                                          and proof["qualified"] is False))
        if fixed:
            row["label_box"] = proof["keyboard_control"]["sheet"]["label"]["box"]
        trace = _read(directory / SUITE / "policy-trace.json")
        steps = _public_steps(trace)
        if not steps or not _valid_steps(steps) or not all(s["action"] for s in steps):
            raise ValueError("Missing or discontinuous projected steps")
        first, final = steps[0]["view"], steps[-1]
        limits = load_persona(BASELINE)["run_budget"]
        evaluation, policy = trace["evaluation"], summary["policy"]
        looks = sum(s["action"]["type"] == "look" and s["receipt"]["status"] == "applied" for s in steps)
        checked = (trace["profile"] == BASELINE and trace["seed"] == 0 and trace["full_view"] is (profile == "full")
                   and policy["profile"] == profile and policy["scan_strategy"] == "coverage"
                   and policy["evaluation"] == evaluation and policy["metrics"] == trace["metrics"]
                   and trace["metrics"]["looks"] == looks and (profile == "full" or passive_reading_check(steps))
                   and first["budgets"]["actions_remaining"] == limits["max_actions"]
                   and first["budgets"]["looks_remaining"] == limits["max_looks"]
                   and all(s["action"]["type"] in ("look", "key", "type_text", "stop") for s in steps)
                   and final["action"]["type"] == "stop" and final["receipt"]["status"] == "applied")
        row.update(looks=looks, projected_sha256=_digest(steps), verified_success=evaluation["verified_success"],
                   start=_digest(dict(view=first, native=initial, fixture=summary["fixture"], rendering=summary["rendering"],
                                      browser=row["browser"], playwright=summary["playwright_core_version"],
                                      source=envelope["source"]["digest"])))
        if layout == "obscured":
            ok, n = _negative(steps, witness)
            row.update(policy_checked=bool(checked and ok and evaluation["editor_unchanged"] and not row["verified_success"]),
                       citations={"covered": n} if ok else {}, description="The browser retained focus on Build and received no key.")
        else:
            valid, path, citations = projected_path(steps, witness, profile)
            if "find" in citations:
                sheet = witness["sheet"]["label"]
                valid &= (sheet["location"] == location and sheet["field"] == fixed["field"]
                          and sheet["box"] == row["label_box"] and sheet["control_order"] == fixed["control_order"]
                          and any(s["chord"] == "Enter" and s["before"]["focus"] == "find-commanders"
                                  and s["dispatched"] and focused_search(s["after"], sheet["field"])
                                  for s in witness["steps"]))
            verified = all(evaluation[k] is True for k in ("build_activated", "find_activated", "search_focused",
                           "search_typed", "search_escape", "dialog_closed", "focus_returned", "editor_unchanged"))
            query_received = any(r["operation"] == "search" and r["query"] == "Marwyn"
                                 for r in summary["commander_discovery_requests"])
            checked &= (valid and path is verified and row["verified_success"] is verified
                        and ("type" in citations) is query_received and evaluation["editor_unchanged"] is True)
            first, cost, focus = first_observations(steps, citations.get("find", len(steps)), row.get("label_box"))
            if first:
                citations["first_label"] = first
            if focus:
                citations["focus"] = focus
            checked &= not verified or bool(first and focus)
            row.update(policy_checked=bool(checked), query_received=query_received, citations=citations,
                       first_label_looks=cost,
                       description=(f"The complete keyboard path verified in {looks} paid looks." if verified
                                    else f"The keyboard path ended after {looks} paid looks."))
    except (KeyError, ValueError, IndexError, TypeError, OSError, AttributeError, StopIteration) as error:
        row["errors"].append(str(error))
    return row, steps
