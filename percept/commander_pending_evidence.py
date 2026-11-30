"""Recheck Commander query identity, response ordering and the projected lookup path."""
from .commander_correction_checks import _unsaved
from .commander_correction_evidence import _typed_after_selection
from .commander_pending_policy import TARGETS, candidate_region, cue_region, ranked_row
from .core import Box
from .decklab import PIN, SUITE
from .decklab_tasks import SCENARIOS
from .demo import BASELINE, load_persona
from .navigation_benchmark import passive_reading_check
from .pending_schedules import CHECKPOINTS, SCHEDULES
from .replay import _public_steps, _valid_steps
from .step_evidence import _accepted, _looks_before
from .suite_matrix import _digest, _fixture_intact, _read, _recorded_start, _rendering_settings
from .suite_types import SuiteCase


SHEET = "Commanders we could build"
PENDING = "Ranking commanders…"


def require(check, reason):
    if not check:
        raise ValueError(reason)


def outcome(record, first, second):
    start = record["start"]
    require(start["at_ms"] == 0 and start["field"] == start["query"] == first and start["focused"] is True
            and start["rows"] == start["clickable"] == [TARGETS[first]] and start["status"] == PENDING
            and start["pending"] is True and start["refresh_in_flight"] is True and start["heading"] == SHEET,
            "The focused first query lacks a cached row and an outstanding refresh")
    inputs = record["inputs"]
    if inputs:
        require(inputs == [dict(before=first, after=second, text=second, focused=True, trusted=True, selected=True)],
                "The native field did not receive the selected query replacement")
    clicks = record["clicks"]
    require(len(clicks) <= 1, "Unexpected additional candidate clicks")
    opened = record["requested_detail"]
    if clicks:
        click = clicks[0]
        require(bool(inputs) and click["trusted"] is True and click["query"] == second
                and click["candidate"] in TARGETS.values() and click["candidate"] == opened == record["heading"]
                and type(click["at_ms"]) is int and 0 < click["at_ms"] <= record["stopped_at_ms"],
                "The candidate click differs from the requested detail or displayed heading")
    else:
        require(opened is None and record["heading"] == SHEET, "A card opened without a witnessed candidate click")
    require(record["opened"] == opened, "Recorded opened identity differs from the native detail")
    intact = _unsaved(record["editor"])
    verdict = dict(corrected_query=bool(inputs), correct_selection=opened == TARGETS[second],
                   editor_intact=intact, verified_success=bool(inputs and intact and opened == TARGETS[second]))
    require(record["evaluation"] == verdict, "The independent verdict differs from the edit, card or editor")
    return verdict


def response_order(record, first, second, schedule, layout, *, proof):
    checkpoints, deliveries = record["checkpoints"], record["deliveries"]
    if not record["inputs"]:
        require(not proof and not checkpoints and not deliveries, "Response clock advanced before correction")
        return
    order = sorted([(first, schedule["first_ms"]), (second, schedule["second_ms"])], key=lambda row: row[1])
    require([(r["query"], r["at_ms"]) for r in deliveries] == order, "Unexpected response identity or delivery time")
    cached = [TARGETS[first]] if layout == "keep-clickable" else []
    replaced = False
    for row in deliveries:
        require(row["matches"] == [TARGETS[row["query"]]], "Response contained the other query's candidate")
        replaced |= row["query"] == second
        if row["heading_after"] == SHEET:
            require(row["visible_after"] == ([TARGETS[second]] if replaced else cached),
                    "A superseded response changed the visible candidate")
        else:
            require(not proof and row["heading_after"] == record["opened"], "Response changed the opened detail")
    require([c["at_ms"] for c in checkpoints] == [0, *CHECKPOINTS], "Missing or unordered clock checkpoints")
    for state in checkpoints:
        pending = state["at_ms"] < schedule["second_ms"]
        require(state["field"] == second, "The accepted query changed during delivery")
        if state["heading"] != SHEET:
            require(not proof and state["heading"] == record["opened"] and not state["clickable"],
                    "The opened card changed or stale candidates remained clickable over detail")
            continue
        require(state["pending"] is pending and state["status"] == (PENDING if pending else "")
                and state["clickable"] == state["rows"] == (cached if pending else [TARGETS[second]]),
                "Pending treatment or corrected-query results differ from the measured response order")


def projected(steps, trial, condition):
    second = condition["target"]
    findings = []
    cue = typed = clicked = first_read = stale_read = None
    now = 0
    for i, step in enumerate(steps, 1):
        regions = step["view"]["observed_regions"]
        action = step["action"]
        if not cue and any(cue_region(r, second) for r in regions):
            cue = i
            findings.append([i, "Read the correction cue", f"The observed cue suggested {second}."])
        if _accepted(step, "type_text"):
            require(cue and typed is None and action["text"] == second and _typed_after_selection(steps, i),
                    "The query was not replaced through the observed focused field after the cue")
            typed, now = i, 1
            findings.append([i, "Corrected the query", f"Native input replaced the focused selection with {second}."])
        elif typed and not clicked:
            if not first_read and any(candidate_region(r, second) for r in regions):
                first_read = i
            if not stale_read and now < SCHEDULES[condition["schedule"]]["second_ms"] and any(
                    candidate_region(r, trial["start"]["field"]) for r in regions):
                stale_read = i
                findings.append([i, "Read a cached result", "The earlier card was still readable after correction."])
        if action["type"] == "pointer" and step["receipt"]["status"] in ("applied", "no_effect"):
            require(typed and clicked is None and _accepted(step, "pointer") and action["operation"] == "click"
                    and len(trial["clicks"]) == 1, "Unexpected Commander pointer input")
            region = next((r for r in regions if r["ref"] == action["perceived_ref"]), None)
            point = action["point_css_px"]
            hit = trial["clicks"][0]
            identified = (ranked_row(region) if region and condition["selection"] == "first-available"
                          else region and candidate_region(region, second))
            require(identified and Box(**region["bounds_css_px"]).contains(**point)
                    and hit["at_ms"] == now and all(0 <= point[k] - hit[k] < 1 for k in ("x", "y")),
                    "The cited row, requested point and native click disagree")
            clicked = i
            title = "Opened the requested card" if trial["opened"] == TARGETS[second] else "Opened the previous card"
            findings.append([i, title, f"The click at {now} ms opened {trial['opened']}. The editor stayed unsaved."])
        if action["type"] == "wait" and step["receipt"]["status"] in ("applied", "no_effect"):
            now += action["duration_ms"]
    require(now == trial["stopped_at_ms"] and bool(typed) == bool(trial["inputs"])
            and bool(clicked) == bool(trial["clicks"]), "Projected inputs or time differ from the native episode")
    if not clicked:
        ended = "after replacing the query" if typed else "before replacing the query"
        findings.append([len(steps), "Selection missed", f"The search ended {ended} without opening a card."])
    return findings, first_read


def read_episode(directory, condition, code):
    profile, layout, second = (condition[k] for k in ("profile", "layout", "target"))
    first = next(key for key in TARGETS if key != second)
    schedule = SCHEDULES[condition["schedule"]]
    envelope = _read(directory / "run.json")
    evidence = directory / SUITE
    summary, scene, trace = (_read(evidence / name) for name in ("summary.json", "suite-start.json", "policy-trace.json"))
    spec = SuiteCase(SCENARIOS["commander-discovery"], profile, "default", "coverage")
    pending, treatment = summary["pending"], summary["treatment"]
    trial, proof = pending["trial"], pending["proof"]
    require((pending["first_query"], pending["second_query"], pending["source"], pending["target"], pending["schedule"])
            == (first, second, TARGETS[first], TARGETS[second], schedule), "The fixture used different query identities or timing")
    require(_recorded_start(scene, "open dialog"), "Missing Commander start capture")
    rendering = _rendering_settings(summary["rendering"], "default", scene)
    for key, record in (("proof", proof), ("trial", trial)):
        verdict = outcome(record, first, second)
        response_order(record, first, second, schedule, layout, proof=key == "proof")
        require(verdict["editor_intact"] and (key != "proof" or verdict["verified_success"]),
                "Missing reset proof or changed editor")
    searches = summary["commander_discovery_requests"]
    expected = [("", list(TARGETS.values())), (first, [TARGETS[first]]), (first, [TARGETS[first]])]
    if trial["inputs"]:
        expected.append((second, [TARGETS[second]]))
    require([(r["query"], r["matches"]) for r in searches if r["operation"] == "search"] == expected
            and [r["candidate"] for r in searches if r["operation"] == "detail"] == [r["candidate"] for r in trial["clicks"]]
            and all(r["operation"] in ("search", "detail") for r in searches),
            "Native Commander requests differ from the cached, refreshed and corrected queries or selected card")
    steps = _public_steps(trace)
    require(steps and _valid_steps(steps) and all(s["action"] for s in steps), "Invalid projected Commander steps")
    require(profile == "full" or passive_reading_check(steps), "Unpaid text acquisition in a constrained projection")
    findings, first_read = projected(steps, trial, condition)
    initial, final = steps[0]["view"], steps[-1]
    budget = load_persona(BASELINE)["run_budget"]
    looks = sum(_accepted(s, "look") for s in steps)
    qualified = (code == 0 and _fixture_intact(envelope, summary, directory, spec, PIN)
                 and summary["task"] == "commander-pending" and summary["layout"] == treatment["layout"] == layout
                 and treatment["qualified"] is True and proof["start"] == trial["start"]
                 and summary["page_errors"] == summary["unexpected_write_requests"] == [])
    actor = summary["policy"]
    checked = (actor["profile"] == profile and actor["scan_strategy"] == "coverage" and trace["profile"] == BASELINE
               and trace["full_view"] is (profile == "full") and trace["seed"] == 0
               and trace["evaluation"] == actor["evaluation"] == trial["evaluation"]
               and trace["metrics"] == actor["metrics"] and looks == trace["metrics"]["looks"]
               and initial["budgets"]["looks_remaining"] == budget["max_looks"]
               and initial["budgets"]["actions_remaining"] == budget["max_actions"] and _accepted(final, "stop"))
    start = dict(projected=initial, native=trial["start"], scene=scene, inventory=summary["fixture"], rendering=rendering,
                 pin=PIN, source=envelope["source"]["digest"], browser=summary["browser_version"],
                 playwright=summary["playwright_core_version"], condition={k:v for k,v in condition.items() if k != "layout"})
    return dict(**condition, browser_version=summary["browser_version"], start_sha256=_digest(start),
                fixture_qualified=bool(qualified), policy_checked=bool(checked), verified_success=trial["evaluation"]["verified_success"],
                opened=trial["opened"], looks=looks, first_read_step=first_read, first_read_looks=(
                    _looks_before(steps, first_read) if first_read is not None else None),
                click_ms=trial["clicks"][0]["at_ms"] if trial["clicks"] else None, findings=findings), steps
