"""Render a saved DeckLab review and its feature-level coverage ledger."""

from collections import Counter, defaultdict
from html import escape
import json
from pathlib import Path, PurePosixPath
from urllib.parse import quote


POLICY_VERDICTS = {
    "pass": "Passed",
    "read-only": "Read only",
    "miss": "Missed",
    "wrong-effect": "Wrong effect",
    "error": "Error",
    "not-run": "Unrun",
    "unclassified": "Unclassified",
}
PROFILE_NAMES = {"full": "Full structured", "reference": "Reference", "narrow": "Narrow"}
SEVERITY_ORDER = {
    "blocker": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "coverage gap": 4,
    "investigate": 5,
}
FEATURE_SCOPES = {
    "player-browser": "Player browser",
    "admin-browser": "Administrator browser",
    "operator-cli": "Command line",
    "operator-infrastructure": "Hosting and operations",
    "development": "Development only",
}


def _text(value):
    """Keep prose and table cells literal when they contain product text."""
    escaped = escape(" ".join(str(value).split()), quote=False)
    for token in ("\\", "`", "*", "_", "[", "]", "|"):
        escaped = escaped.replace(token, "\\" + token)
    return escaped


def _relative(value):
    if not isinstance(value, str) or not value or "\\" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or any(":" in part for part in path.parts):
        return None
    return path


def _link(label, path, *, prefix=""):
    path = _relative(path)
    if path is None:
        return _text(label)
    return f"[{_text(label)}]({quote(PurePosixPath(prefix, path).as_posix(), safe='/')})"


def _revision(inventory, discovery, qualification):
    revision = inventory["revision"]
    for source in (discovery, qualification):
        reported = source.get("revision", source.get("pinned_revision"))
        if reported is not None and reported != revision:
            raise ValueError("Evidence revision differs from the feature inventory")
    return revision


def _ranked_trials(inventory, discovery):
    ranks = {workflow["rank"] for workflow in inventory["workflows"]}
    ranked = defaultdict(list)
    for trial in discovery.get("trials", []):
        if trial["rank"] not in ranks:
            raise ValueError(f"Discovery trial uses a rank outside the inventory: {trial['rank']}")
        ranked[trial["rank"]].append(trial)
    return ranked


def _policy_verdict(trial):
    outcome = trial.get("policy_outcome")
    return outcome if isinstance(outcome, str) else "unclassified" if outcome else "not-run"


def _trial_counts(trials):
    counts = Counter(_policy_verdict(trial) for trial in trials if trial.get("state") == "qualified")
    return ", ".join(f"{count} {POLICY_VERDICTS.get(verdict, verdict).lower()}"
                     for verdict, count in counts.items())


def _text_scale(scale):
    if scale is None:
        return "Unrecorded"
    percent = round(scale * 100) if isinstance(scale, (int, float)) and scale <= 3 else scale
    return f"{percent}%"


def _condition(trial):
    label = trial.get("condition", "unknown profile")
    rendering = [PROFILE_NAMES.get(label, label)]
    if width := trial.get("viewport_width"):
        rendering.append(f"{width} px")
    if trial.get("text_scale") is not None:
        rendering.append(f"{_text_scale(trial['text_scale'])} text")
    return ", ".join(rendering)


def _suite_status(run):
    if not run:
        return "unrun"
    if run.get("qualified") is True:
        return "qualified"
    return run.get("status") or "unqualified"


def _suite_label(suite, suites):
    run = suites.get(suite)
    label = f"{suite} ({_suite_status(run)})"
    if not run:
        return _text(label)
    return _link(label, run.get("summary") if run.get("completed") else run.get("run"),
                 prefix="qualification")


def _check_status(check):
    status = check.get("status")
    if status is True or status in {"pass", "passed", "qualified", "ok"}:
        return "pass"
    if status is False or status in {"fail", "failed", "error", "unqualified"}:
        return "fail"
    return "unverified"


def _check_counts(run):
    counts = Counter(_check_status(check) for check in run.get("checks", []))
    return ", ".join(f"{count} {verdict}" for verdict, count in sorted(counts.items())) or "No case data"


def _step_result(step):
    target = step.get("target") or step.get("goal") or "Decision point"
    label = _text(" / ".join(target) if isinstance(target, list) else target)
    verdict = step.get("verdict", "unrun")
    parts = [_text(POLICY_VERDICTS.get(verdict, verdict))]
    if step.get("looks") is not None:
        parts.append(f"{step['looks']} looks")
    if step.get("actions") is not None:
        parts.append(f"{step['actions']} actions")
    if type(step.get("evidence_step")) is int:
        parts.append(f"projected step {step['evidence_step']}")
    return f"**{label}** ({', '.join(parts)})"


def _decision_points(trial):
    if steps := trial.get("steps"):
        return "<br>".join(_step_result(step) for step in steps)
    proof = trial.get("proof") or {}
    sighting = proof.get("observation") or {}
    metrics = trial.get("metrics") or {}
    if sighting:
        return _step_result({
            "target": sighting.get("label"),
            "verdict": "effect verified" if proof.get("passed") is True else "read",
            "looks": sighting.get("look"),
            "actions": metrics.get("actions"),
            "evidence_step": sighting.get("step"),
        })
    if metrics:
        return _step_result({"target": "Episode totals", "verdict": _policy_verdict(trial),
                             "looks": metrics.get("looks"), "actions": metrics.get("actions")})
    return "—"


def _policy_note(trial):
    verdict = _policy_verdict(trial)
    if verdict in {"miss", "read-only"}:
        reason = (trial.get("policy") or {}).get("stop_reason")
        return {
            "look_budget": "Look budget exhausted.",
            "search_exhausted": "The search exhausted its look and scroll positions.",
        }.get(reason, "")
    if verdict == "wrong-effect":
        clicked = [event.get("label") or "" for event in ((trial.get("proof") or {}).get("actual_clicks") or [])]
        if labels := " / ".join(dict.fromkeys(label for label in clicked if label)):
            return f"The required effect was absent after clicking {_text(labels[:120])}."
    return ""


def _findings(findings):
    lines = ["## Findings", ""]
    if not findings:
        return lines + ["The evidence tables below list observed outcomes. No reviewed findings were supplied.", ""]
    ordered = sorted(findings, key=lambda item: (SEVERITY_ORDER.get(item["severity"].lower(), 6),
                                                 item.get("rank") or 0, item["title"]))
    for item in ordered:
        detail = f"{_text(item['severity'])} · {_text(item['title'])}"
        if rank := item.get("rank"):
            detail += f" · Workflow {rank}"
        links = " · ".join(_link(ref["label"], ref["path"]) for ref in item.get("evidence", []))
        observation = _text(item["observation"])
        lines.append(f"- **{detail}.** {observation}")
        if recommendation := item.get("recommendation"):
            lines[-1] += f" {_text(recommendation)}"
        if links:
            lines[-1] += f" {links}"
    return lines + [""]


def _workflow_row(workflow, trials, suites):
    rank = workflow["rank"]
    qualified = sum(trial.get("state") == "qualified" for trial in trials)
    verdicts = _trial_counts(trials) or "No qualified verdict"
    native = ", ".join(_suite_label(suite, suites) for suite in workflow.get("suggested_suites", [])) or "—"
    return (f"| {rank} | [{_text(workflow['name'])}](#workflow-{rank}) "
            f"| {qualified}/{len(trials)} | {_text(verdicts)} | {native} |")


def _workflow_detail(workflow, trials):
    rank = workflow["rank"]
    lines = [f"### Workflow {rank}", "", f"**{_text(workflow['name'])}**", ""]
    if not trials:
        return lines + ["No Percept trial was recorded for this workflow.", ""]
    lines += [
        "| Decision path | Condition | Fixture | Trusted scene control | Policy | Decision points and evidence |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for trial in trials:
        steps = _decision_points(trial)
        if note := _policy_note(trial):
            steps += "<br>" + note
        if message := trial.get("error") or trial.get("trace_error") or trial.get("failure"):
            steps += "<br>" + _text(message)
        if trace := trial.get("trace"):
            steps += "<br>" + _link("Projected trace", trace)
        if earlier := trial.get("prior_unqualified"):
            steps += "<br>" + _link("Earlier unqualified trace", earlier.get("trace"))
        if trial.get("adapter"):
            steps += "<br>Synthetic saved-history reply."
        state = trial.get("state", "unrun")
        control = (trial.get("control") or {}).get("state", "unrun").replace("_", " ")
        verdict = _policy_verdict(trial)
        title = trial.get("title") or trial["scenario_id"]
        context = "<br>" + _text(trial["start"]) if trial.get("start") else ""
        lines.append(f"| {_text(title)}{context} | {_text(_condition(trial))} | {_text(state)} | {_text(control)} "
                     f"| {_text(POLICY_VERDICTS.get(verdict, verdict))} | {steps} |")
    return lines + [""]


def _suite_details(suites, qualification):
    lines = [
        "## Browser fixture suites",
        "",
        "DeckLab’s scripted suites drive the isolated application directly. A suite can check an end state "
        "even when the observation-only policy misses the way there. Cases are counted when the saved native "
        "report provides individual results. A single script-level result can cover multiple assertions.",
        "",
        "| Suite | Result | Cleanup confirmed | Named checks | Evidence |",
        "| --- | --- | --- | --- | --- |",
    ]
    for suite, run in sorted(suites.items()):
        cleanup = "Yes" if run.get("cleaned_up") and run.get("fixture_temporary_data_removed") else "Unconfirmed"
        links = " · ".join(_link(label, run[field], prefix="qualification")
                           for label, field in (("Cases", "summary"), ("Run", "run")) if run.get(field)) or "—"
        attempts = run.get("attempts", [])
        if len(attempts) > 1:
            records = [_link(f"Attempt {i}", attempt.get("run"), prefix="qualification")
                       for i, attempt in enumerate(attempts, 1) if attempt.get("run")]
            if records:
                links += "<br>" + " · ".join(records)
        lines.append(f"| {_text(suite)} | {_text(_suite_status(run))} | {cleanup} "
                     f"| {_text(_check_counts(run))} | {links} |")
    if not suites:
        lines.append("| No suite evidence supplied | — | — | — | — |")
    lines.append("")
    exceptions = []
    for suite, run in sorted(suites.items()):
        for note in [run.get("failure"), *run.get("limitations", [])]:
            if note:
                exceptions.append(f"- **{_text(suite)}.** {_text(note)}")
        if run.get("strict_console") is False:
            exceptions.append(f"- **{_text(suite)}.** Selected run used DeckLab’s ordinary console mode.")
        if adjustment := run.get("diagnostic_adjustment"):
            exceptions.append(f"- **{_text(suite)}.** Archived fixture diagnostic. {_text(adjustment['reason'])}")
    if exceptions:
        lines += ["### Exceptions", "", *exceptions, ""]
    if limits := qualification.get("limits"):
        lines += ["### Suite scope", "", *(f"- {_text(note)}" for note in limits), ""]
    return lines


def _feature_checks(feature, suites):
    exact, mapped = [], []
    ran = False
    for ref in feature.get("suite_checks", []):
        suite_name = ref["suite"]
        suite = suites.get(suite_name, {})
        name = ref.get("check")
        coverage = ref.get("coverage", "mapped").capitalize()
        assertion = _text(ref.get("assertion", name or suite_name))
        named = [check for check in [*suite.get("checks", []), *suite.get("named_checks", [])]
                 if check.get("name") == name]
        qualified = suite.get("qualified") is True
        ran = ran or qualified
        if len(named) == 1 and qualified and _check_status(named[0]) == "pass":
            evidence = _link(f"{suite_name} / {name}", suite.get("summary"), prefix="qualification")
            exact.append(f"{coverage}. {assertion} {evidence}")
            continue
        locator = f" ({_text(ref['source'])})" if ref.get("source") else ""
        mapped.append(f"{coverage}. {assertion} {_suite_label(suite_name, suites)}{locator}")
    return exact, mapped, ran


def render_feature_coverage(inventory, qualification, components=None):
    """List all inventory rows and the exact native checks attached to each row."""
    _revision(inventory, {}, qualification)
    components = components or {}
    _revision(inventory, components, {})
    suites = {run["suite"]: run for run in qualification.get("runs", [])}
    grouped = defaultdict(list)
    for feature in inventory["features"]:
        grouped[feature["area"]].append(feature)
    component_results = {result["feature_id"]: result for result in components.get("results", [])}
    lines = [
        "# DeckLab feature coverage",
        "",
        f"DeckLab revision `{inventory['revision']}`. [{len(inventory['workflows'])} ranked workflows](review.md).",
        "",
        "An individually confirmed check names the exact case that passed in a qualified suite. "
        "Source mappings identify assertions in the pinned suite code and report the suite’s aggregate result. "
        "Direct and partial indicate how much of a catalogued task the mapped assertion covers. "
        "Related workflows link to the separate policy measurements. Component checks exercise focused code "
        "or isolated fixtures outside the observation-only trials.",
        "",
        "| Catalogue area | Entries | Entries mapped to a qualified suite | Entries with an individually confirmed check | Entries with a passing component check |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    area_cases = {area: [_feature_checks(row, suites) for row in rows] for area, rows in grouped.items()}
    for area, rows in grouped.items():
        mapped = sum(ran for _, _, ran in area_cases[area])
        confirmed = sum(bool(exact) for exact, _, _ in area_cases[area])
        focused = sum(_check_status(component_results.get(row["id"], {})) == "pass" for row in rows)
        lines.append(f"| {_text(area)} | {len(rows)} | {mapped} | {confirmed} | {focused} |")
    for area, rows in grouped.items():
        lines += [
            "", f"## {_text(area)}", "",
            "| Catalogue task | Priority | Scope and branch dependencies | Individually confirmed | Source mappings and related workflows | Component checks |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for row, (exact, mapped, _) in zip(rows, area_cases[area]):
            cell = "<br>".join(exact) or "—"
            relations = [f"[Workflow {rank}](review.md#workflow-{rank})" for rank in row.get("workflow_ranks", [])]
            relations += [_suite_label(suite, suites) for suite in row.get("related_suites", [])]
            links = "<br>".join(mapped + relations) or "—"
            name = _text(row["name"])
            line = row.get("source_line")
            if type(line) is int:
                name += f" (line {line})"
            scope = row.get("scope", "Unclassified")
            detail = [_text(FEATURE_SCOPES.get(scope, scope)), *(_text(note) for note in row.get("dependencies", []))]
            result = component_results.get(row["id"])
            component = "<br>".join(f"{_text(check['status'])}. {_text(check['assertion'])}"
                                    for check in result["checks"]) if result else "—"
            lines.append(f"| {name} | {_text(row['importance'])} | {'<br>'.join(detail)} "
                         f"| {cell} | {links} | {component} |")
    return "\n".join(lines) + "\n"


def _profile_results(trials):
    scales = list(dict.fromkeys(trial.get("text_scale") for trial in trials))
    if not scales:
        return []
    rows = [
        "| Root text | Full structured | Reference | Narrow |",
        "| --- | --- | --- | --- |",
    ]
    for scale in scales:
        entries = []
        for profile in PROFILE_NAMES:
            relevant = [trial for trial in trials if trial.get("condition") == profile and trial.get("text_scale") == scale]
            unqualified = sum(trial.get("state") != "qualified" for trial in relevant)
            results = _trial_counts(relevant)
            if unqualified:
                results += (", " if results else "") + f"{unqualified} unqualified"
            entries.append(_text(results) if results else "—")
        rows.append(f"| {_text(_text_scale(scale))} | {' | '.join(entries)} |")
    return [*rows, ""]


def _browser_coverage(inventory, suites, components):
    browser_tasks = [
        feature for feature in inventory["features"] if feature.get("scope") in {"player-browser", "admin-browser"}
    ]
    observed = {item["feature_id"] for item in components if _check_status(item) == "pass"}
    covered = sum(feature["id"] in observed or _feature_checks(feature, suites)[2] for feature in browser_tasks)
    if browser_tasks:
        return [
            f"- {covered} of {len(browser_tasks)} browser catalogue entries had at least one branch mapped to "
            "a qualified browser suite or covered by a passing component check."
        ]
    return []


def render_review(inventory, discovery, qualification, *, components=None, components_link="components/index.json",
                  findings=(), evidence_links=()):
    """Build the readable ranked review from preserved run results."""
    revision = _revision(inventory, discovery, qualification)
    ranked = _ranked_trials(inventory, discovery)
    workflows = sorted(inventory["workflows"], key=lambda item: item["rank"])
    trials = discovery.get("trials", [])
    suites = {run["suite"]: run for run in qualification.get("runs", [])}
    qualified = [trial for trial in trials if trial.get("state") == "qualified"]
    ranks_qualified = len({trial["rank"] for trial in qualified})
    plans = len({(trial["rank"], trial["scenario_id"]) for trial in trials})
    suite_ok = sum(run.get("qualified") is True for run in suites.values())
    controls = {(trial["scenario_id"], trial["viewport_width"], trial["text_scale"]): trial["control"]["state"]
                for trial in trials if trial.get("control")}
    control_notes = []
    if controls:
        confirmed = sum(state == "confirmed" for state in controls.values())
        ambiguous = sum(state == "target_ambiguous" for state in controls.values())
        note = f"- Scripted scene controls confirmed {confirmed} of {len(controls)} scene, width and text-size combinations."
        if ambiguous:
            note += f" The control found multiple matching targets in {ambiguous} combinations."
        control_notes.append(note)
    focused = (components or {}).get("results", [])
    if focused:
        count = sum(_check_status(item) == "pass" for item in focused)
        component_line = (f"- Isolated component results passed for {count} of {len(focused)} mapped features. "
                          f"{_link('Component evidence', components_link)}")
    else:
        component_line = None
    source = inventory.get("source_archive")
    lines = [
        "# DeckLab UI review",
        "",
        f"DeckLab revision `{revision}`. Ordered by the "
        f"{_link('DeckLab feature inventory', source)}. "
        "The [coverage ledger](feature-coverage.md) tracks individual catalogue entries.",
        "",
        "## Coverage",
        "",
        f"- Percept attempted {plans} decision paths across {len(ranked)} of {len(workflows)} ranked workflows "
        f"in {len(trials)} total trials. The fixture qualified in {len(qualified)} trials across {ranks_qualified} workflows.",
        f"- Policy verdicts in qualified trials included {_text(_trial_counts(qualified) or 'no available verdicts')}.",
        *control_notes,
        f"- {suite_ok} of {len(suites)} recorded DeckLab browser fixture suites qualified.",
        f"- The coverage ledger accounts for {len(inventory['features'])} catalogue entries.",
        *_browser_coverage(inventory, suites, focused),
        *([component_line] if component_line else []),
        "",
        *_profile_results(trials),
        "The policy searches projected browser views for named task cues from each declared starting screen. "
        "A scenario can open a prerequisite menu or seed a draft before the policy begins. A trusted scene "
        "control uses a fresh context to verify the target and its expected effect. The fixture evaluator "
        "checks the policy’s resulting screen separately. A read-only outcome on a click task means the projected cue was "
        "read without the required effect. The full structured, reference and narrow profiles define observation "
        "limits on the same pinned UI in the main matrix. "
        "Measured looks show policy cost under these conditions. Native suites check persistence at specific "
        "steps they assert. The fixtures simulate household data, configured integrations and some error paths. "
        "Camera hardware, native printing and live engine or private account operation require separate evidence. "
        "This review contains no participant observations.",
        "",
        *_findings(findings),
        "## Ranked workflows",
        "",
        "| Rank | Workflow | Qualified Percept trials | Policy verdicts on qualified trials | Related DeckLab suites |",
        "| ---: | --- | ---: | --- | --- |",
        *(_workflow_row(item, ranked.get(item["rank"], []), suites) for item in workflows),
        "",
        "## Decision paths",
        "",
    ]
    for item in workflows:
        ordered = sorted(ranked.get(item["rank"], []), key=lambda trial: (
            trial["scenario_id"], trial.get("viewport_width", 0), _text_scale(trial.get("text_scale")),
            list(PROFILE_NAMES).index(trial["condition"]) if trial.get("condition") in PROFILE_NAMES else len(PROFILE_NAMES),
        ))
        lines.extend(_workflow_detail(item, ordered))
    lines.extend(_suite_details(suites, qualification))
    if evidence_links:
        links = " · ".join(_link(label, path) for label, path in evidence_links)
        lines += ["## Saved evidence", "", links, ""]
    return "\n".join(lines)


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_review(output, inventory, discovery, qualification, *, findings=(), evidence_links=()):
    """Write both reports into the saved review directory and return the main path."""
    output = Path(output)
    top_level = {
        "Discovery plan and input hashes": "discovery-plan.json",
        "Discovery outcomes": "discovery.json",
        "Feature catalogue and mappings": "inventory.json",
    }
    if evidence_links and not any(path == "discovery.json" for _, path in evidence_links):
        top_level["Initial discovery plan and input hashes"] = top_level.pop("Discovery plan and input hashes")
        top_level["Initial discovery outcomes"] = top_level.pop("Discovery outcomes")
    qualification_path = Path("qualification/qualified-index.json")
    if not (output / qualification_path).is_file():
        qualification_path = Path("qualification/index.json")
    top_level["Browser fixture outcomes"] = qualification_path.as_posix()
    components_paths = ("components-expanded/index.json", "components/index.json")
    components_link = next((path for path in components_paths if (output / path).is_file()), None)
    components = _read(output / components_link) if components_link else None
    links_by_path = {path: label for label, path in top_level.items() if (output / path).is_file()}
    links_by_path.update({path: label for label, path in evidence_links})
    links = [(label, path) for path, label in links_by_path.items()]
    review = render_review(inventory, discovery, qualification, components=components, components_link=components_link,
                           findings=findings, evidence_links=links)
    ledger = render_feature_coverage(inventory, qualification, components)
    (output / "feature-coverage.md").write_text(ledger, encoding="utf-8")
    path = output / "review.md"
    path.write_text(review, encoding="utf-8")
    return path
