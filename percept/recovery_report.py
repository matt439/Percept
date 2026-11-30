"""Build an offline recovery decision from both conditions and their original fixture evidence."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .history_store import build_snapshot
from .recovery_plan import APPLICATIONS, CONDITIONS, DECISION_RULE, cases_for
from .suite_adapters import get_adapter
from .suite_report import replay_step_anchor


_SIDES = (("baseline", "baseline"), ("candidate", "candidate_run"))


def _profile(profile, strategy):
    if profile == "full":
        return "Full structured control"
    search = {"coverage": "outward search", "top-to-bottom": "top-to-bottom search"}[strategy]
    return f"Foveated reference, {search}"


def _index(application, pairs):
    cases = cases_for(application)
    expected = {(case.profile, case.scan_strategy, case.recovery_condition): case for case in cases}
    indexed = {}
    for ordinal, pair in enumerate(pairs, 1):
        key = pair["profile"], pair["scan_strategy"], pair.get("recovery_condition")
        case = expected.get(key)
        if (case is None or pair["scenario"] != case.scenario.id or pair["rendering"] != case.rendering
                or pair["task"] != case.task.id or pair["candidate"] != case.candidate or pair["control"] is not None):
            raise ValueError("An unexpected comparison falls outside the predeclared recovery experiment")
        if key in indexed:
            raise ValueError("Duplicate recovery condition")
        indexed[key] = (ordinal, pair)
    return list(dict.fromkeys(key[:2] for key in expected)), indexed


def _matching_issue(uninterrupted, interrupted):
    for _, field in _SIDES:
        left, right = uninterrupted[field], interrupted[field]
        for key in ("history_inputs", "start_sha256", "original_box", "displacement_css_px"):
            if left.get(key) is None or left[key] != right.get(key):
                return "The source, starting scene, placement, rendering, policy settings or toolchain differed."
        a, b = left.get("recovery") or {}, right.get("recovery") or {}
        if not a.get("prefix_sha256") or a["prefix_sha256"] != b.get("prefix_sha256"):
            return "The two policies reached the interruption point along different paths."
    return None


def _issues(strategies, indexed):
    issues = []
    for profile, strategy in strategies:
        name = _profile(profile, strategy)
        matched = []
        for condition in CONDITIONS:
            record = indexed.get((profile, strategy, condition))
            if record is None:
                issues.append(f"{name}, {condition} comparison is missing.")
                continue
            pair = record[1]
            if not pair["comparable"]:
                issues.append(f"{name}, {condition} comparison did not qualify.")
                continue
            if any((pair[field].get("recovery") or {}).get("resume_step") is None for _, field in _SIDES):
                issues.append(f"{name}, {condition} search did not reach the recovery placement on both layouts.")
                continue
            matched.append(pair)
        if len(matched) == 2:
            problem = _matching_issue(*matched)
            if problem:
                issues.append(f"{name}. {problem}")
    return issues


def _advice(indexed, problems, native, candidate):
    if problems:
        return "Inconclusive. The required comparisons do not support a placement choice."
    interrupted = [pair for (*_, condition), (_, pair) in indexed.items() if condition == "interrupted"]
    uninterrupted = [pair for (*_, condition), (_, pair) in indexed.items() if condition == "uninterrupted"]
    if not any(pair[field]["verified_success"] for pair in interrupted for _, field in _SIDES):
        return "Inconclusive. Neither layout produced a verified recovery after interruption."
    gained = any(pair["outcome"] == "gained" for pair in interrupted)
    lost = any(pair["outcome"] == "lost" for pair in interrupted)
    guardrail_loss = any(pair["outcome"] == "lost" for pair in uninterrupted)
    guardrail_gain = any(pair["outcome"] == "gained" for pair in uninterrupted)

    def searches(pairs, outcome):
        names = []
        for pair in pairs:
            if pair["outcome"] == outcome:
                if pair["profile"] == "full":
                    names.append("the full structured control")
                else:
                    order = "outward" if pair["scan_strategy"] == "coverage" else "top-to-bottom"
                    names.append(f"the reference policy’s {order} search")
        return " and ".join(names)

    if gained and lost:
        return (f"Placement depends on the search strategy. After interruption, {candidate} preserves "
                f"recovery for {searches(interrupted, 'gained')}. {native} preserves it for {searches(interrupted, 'lost')}.")
    if gained and guardrail_loss:
        return (f"There is a trade-off. {candidate} gains an interrupted recovery, "
                f"but moving the control loses an uninterrupted recovery that {native} preserves.")
    if lost and guardrail_gain:
        return (f"There is a trade-off. {native} preserves an interrupted recovery that moving the control loses. "
                f"{candidate} gains a recovery during an uninterrupted search.")
    if gained:
        return f"Prefer {candidate}. It gains an interrupted recovery and preserves every verified native recovery."
    if lost:
        return f"Keep {native}. Moving the control loses a verified interrupted recovery and adds none after interruption."
    if guardrail_gain and guardrail_loss:
        return (f"Interrupted recoveries tie. Placement depends on the uninterrupted search strategy. "
                f"{native} preserves recovery for {searches(uninterrupted, 'lost')}. "
                f"{candidate} preserves it for {searches(uninterrupted, 'gained')}.")
    if guardrail_loss:
        return f"Keep {native}. Interrupted outcomes match and moving the control loses an uninterrupted recovery."
    if guardrail_gain:
        return (f"Prefer {candidate} to preserve the additional uninterrupted recovery. "
                "Interrupted recoveries tie across placements.")
    return f"Keep {native}. Moving the control gives no verified recovery gain after interruption."


def _episode_cell(application, ordinal, side, row, steps):
    def link(step, label):
        if type(step) is not int or not 1 <= step <= len(steps):
            raise ValueError("Recovery finding refers to an unavailable projected step")
        return f'<a href="{application}/index.html#{replay_step_anchor(ordinal, side, step)}">{escape(label)}</a>'

    verdict = {True: "Recovered", False: "Missed", None: "Verdict unavailable"}[row["verified_success"]]
    fixture = "Fixture qualified" if row["fixture_qualified"] else "Fixture unqualified"
    notes = []
    recovery = row.get("recovery") or {}
    if recovery.get("modal_step") is not None:
        notes.append(link(recovery["modal_step"], "Interruption shown"))
    if recovery.get("dismiss_step") is not None:
        notes.append(link(recovery["dismiss_step"], "Dismiss interruption"))
    if recovery.get("resume_step") is not None and recovery.get("name") == "interrupted":
        notes.append(link(recovery["resume_step"], "Resumed view"))
    first = row.get("first_read_step")
    if first is not None:
        count = row["first_read_looks"]
        notes.append(link(first, f'First read after {count} look' + ('' if count == 1 else 's')))
    if row["verified_success"]:
        restored = row["milestones"][-1]
        if not restored["verified"] or not restored["steps"]:
            raise ValueError("A verified recovery requires a cited state change")
        notes.append(link(restored["steps"][-1], "Verified recovery action"))
    elif steps:
        notes.append(link(len(steps), "Ended without reading the target" if first is None and row["policy_valid"]
                          else "Episode end"))
    return f'<strong>{verdict}</strong><br>{fixture}' + ''.join(f'<br>{note}' for note in notes)


def _outcome_change(uninterrupted, interrupted):
    if not uninterrupted["comparable"] or not interrupted["comparable"]:
        return ""
    interrupted_result = {
        "gained": f'Only {interrupted["candidate_label"]} recovered after interruption.',
        "lost": f'Only {interrupted["baseline_label"]} recovered after interruption.',
        "unchanged": ("Both placements recovered after interruption." if interrupted["baseline"]["verified_success"]
                      else "Neither placement recovered after interruption."),
    }[interrupted["outcome"]]
    changes = []
    for side, field in _SIDES:
        before, after = uninterrupted[field]["verified_success"], interrupted[field]["verified_success"]
        if before != after:
            change = "lost recovery" if before else "gained recovery"
            changes.append(f'{uninterrupted[side + "_label"]} {change} compared with its uninterrupted run.')
    return " ".join([interrupted_result, *changes]) if changes else interrupted_result + " The uninterrupted result matched."


def _application_section(root, export, application, saved_plan):
    adapter = get_adapter(application)
    path = root / application / "matrix.json"
    if not path.exists():
        return (f'<section id="{application}"><h2>{adapter.title}</h2>'
                '<p><strong>Inconclusive.</strong> The application matrix is missing.</p></section>')
    recorded = path.read_bytes()
    matrix = json.loads(recorded)
    if matrix.get("application") != application or matrix.get("application_revision") != adapter.pin:
        raise ValueError("The recovery comparison must use its predeclared application and pinned revision")
    strategies, indexed = _index(application, matrix["pairs"])
    snapshot = build_snapshot(path, export / application)
    if path.read_bytes() != recorded:
        raise ValueError("The recovery matrix changed while its evidence was verified")
    steps = {(row["ordinal"], row["side"]): row["steps"] for row in snapshot["episodes"]}
    problems = _issues(strategies, indexed)
    if matrix.get("max_looks") is not None:
        problems.append("The look budget differs from the predeclared persona setting.")
    if not saved_plan:
        plan_hash = sha256(Path(__file__).with_name("recovery_plan.py").read_bytes()).hexdigest()
        if matrix["input_sha256"].get("percept/recovery_plan.py") != plan_hash:
            problems.append("The frozen plan cannot establish the current decision rule. Replay with the source used for the run.")
    first = cases_for(application)[0]
    native, proposed = first.task.layouts[first.task.baseline], first.task.layouts[first.candidate]
    advice = _advice(indexed, problems, native, proposed)
    parts = [f'<section id="{application}"><h2>{escape(adapter.title)}</h2><p><strong>{escape(advice)}</strong></p>']
    if problems:
        parts.append('<ul>' + ''.join(f'<li>{escape(text)}</li>' for text in problems) + '</ul>')
    for profile, strategy in strategies:
        rows = []
        conditions = [indexed.get((profile, strategy, condition)) for condition in CONDITIONS]
        for condition, record in zip(CONDITIONS, conditions):
            if record is None:
                rows.append(f'<tr><th scope="row">{condition.capitalize()}</th><td colspan="2">Missing comparison</td></tr>')
                continue
            ordinal, pair = record
            cells = [_episode_cell(application, ordinal, side, pair[field], steps[ordinal, side])
                     for side, field in _SIDES]
            anchor = f'{application}/index.html#pair-{ordinal}'
            rows.append(f'<tr><th scope="row"><a href="{anchor}">{condition.capitalize()}</a></th>'
                        + ''.join(f'<td>{cell}</td>' for cell in cells) + '</tr>')
        observation = ''
        if all(conditions) and not any(problem.startswith(_profile(profile, strategy)) for problem in problems):
            observation = _outcome_change(conditions[0][1], conditions[1][1])
        parts.append(f'<h3>{escape(_profile(profile, strategy))}</h3>'
                     + (f'<p>{escape(observation)}</p>' if observation else '')
                     + f'<table><thead><tr><th scope="col">Condition</th><th scope="col">{escape(native)}</th>'
                     f'<th scope="col">{escape(proposed)}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')
    parts.append(f'<p><a href="{application}/index.html">Open the full {adapter.title} replay</a> · '
                 f'Source <code>{adapter.pin[:12]}</code></p></section>')
    return ''.join(parts)


def write_recovery_report(root, output):
    """Requalify the saved matrices and export a relocatable decision and cited replays."""
    root, output = Path(root).resolve(strict=True), Path(output).absolute()
    plan_path = root / "plan.json"
    saved_plan = plan_path.exists()
    if saved_plan:
        from .recovery_plan import plan_manifest
        if json.loads(plan_path.read_bytes()) != plan_manifest():
            raise ValueError("The saved recovery selection or decision rule differs from the predeclared plan")
    if output.exists():
        raise FileExistsError(f"Choose a new report directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        export = Path(temp) / "report"
        export.mkdir()
        sections = ''.join(_application_section(root, export, app, saved_plan) for app in APPLICATIONS)
        template = Path(__file__).with_name("recovery_viewer.html").read_text("utf-8")
        page = template.replace("<!-- RULE -->", escape(DECISION_RULE), 1).replace("<!-- DECISIONS -->", sections, 1)
        (export / "index.html").write_text(page, encoding="utf-8")
        export.rename(output)
    return output / "index.html"
