"""Choose between one recovery control and two using saved, independently evaluated suite runs."""
import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .history_store import build_snapshot
from .suite_adapters import get_adapter, load_registration
from .suite_report import replay_step_anchor


def _episode(row, ordinal, side, replay, count):
    def citation(step):
        if step is None:
            return None
        if type(step) is not int or not 1 <= step <= count:
            raise ValueError("A recovery finding refers to an unavailable projected step")
        return {"step": step, "href": f"{replay}#{replay_step_anchor(ordinal, side, step)}"}

    routes = {}
    measured = row.get("routes") or {}
    if row["policy_valid"] and set(measured) not in ({"native"}, {"native", "secondary"}):
        raise ValueError("A route study requires measured native and optional secondary controls")
    for name, route in measured.items():
        routes[name] = dict(first_read=citation(route["first_read_step"]), first_read_looks=route["first_read_looks"],
                            activation=citation(route["activation_step"]))
    activations = [route for route in routes.values() if route["activation"]]
    recovered = bool(activations) if row["policy_valid"] else None
    if (len(activations) > 1 or (recovered and row["treatment_reached"] is not True)
            or (row["verified_success"] is True and not recovered)):
        raise ValueError("Independent task verdict or opportunity disagrees with the witnessed recovery")
    milestones = [dict(label=m["label"], citations=[citation(n) for n in m["steps"]])
                  for m in row["milestones"] if m["verified"] and m["steps"]]
    inputs = row.get("history_inputs") or {}
    viewport = inputs.get("rendering", {}).get("viewport")
    return dict(fixture_qualified=row["fixture_qualified"], recovered=recovered, policy_passed=row["verified_success"],
                reached=row["treatment_reached"], first_read=citation(row["first_read_step"]),
                first_read_looks=row["first_read_looks"], routes=routes, milestones=milestones,
                max_looks=(row.get("budgets") or {}).get("looks_remaining"), viewport=viewport, end=citation(count or None))


def _condition(pair, ordinal, replay, lengths):
    left = _episode(pair["baseline"], ordinal, "baseline", replay, lengths["baseline"])
    right = _episode(pair["candidate_run"], ordinal, "candidate", replay, lengths["candidate"])
    reached = left["reached"] is True and right["reached"] is True
    if pair["comparable"] and (set(left["routes"]) != {"native"} or set(right["routes"]) != {"native", "secondary"}):
        raise ValueError("A qualified route comparison requires one measured native control against two controls")
    if not pair["comparable"]:
        outcome = "unqualified"
    elif not reached:
        outcome = "prerequisite"
    elif not left["recovered"] and not right["recovered"]:
        outcome = "neither"
    elif left["recovered"] and right["recovered"]:
        outcome = "both"
    else:
        outcome = "gain" if right["recovered"] else "loss"
    return dict(profile=pair["profile"], strategy=pair["scan_strategy"], rendering=pair["rendering"],
                outcome=outcome, baseline=left, candidate=right, first_read_difference=pair["observed_look_delta"],
                href=f"{replay}#pair-{ordinal}")


def _recommend(paths, issues, costs_break_tie):
    if issues or any(row["outcome"] in ("missing", "unqualified") for row in paths):
        return "inconclusive", "The required comparisons or controls are incomplete."
    if any(row["outcome"] == "prerequisite" for row in paths):
        return "prerequisite", "Recovery placement remains open on paths that ended before the controls appeared."
    left = all(row["baseline"]["recovered"] for row in paths)
    right = all(row["candidate"]["recovered"] for row in paths)
    if right and not left:
        return "add", "Add the second control. The two-control layout recovered on every required path."
    if left and not right:
        return "keep", "Keep the native control alone. Adding the second control lost a required recovery."
    if not left:
        return "unmet", "Both designs missed at least one required recovery."
    if costs_break_tie:
        deltas = [row["first_read_difference"] for row in paths]
        if None in deltas:
            return "inconclusive", "Both layouts recovered, but first-reading evidence is incomplete."
        if min(deltas) < 0 and max(deltas) > 0:
            return "trade-off", "Both layouts recovered. Different searches found each layout sooner."
        if min(deltas) < 0:
            return "add", "Add the second control. Both layouts recovered and the two-control layout took fewer looks."
        if max(deltas) > 0:
            return "keep", "Keep the native control alone. Both layouts recovered and the native layout took fewer looks."
        return "tie", "Both layouts recovered after the same number of looks. There is no measured reason to add the control."
    return "tie", "Both layouts recovered on every required path. Recovery gives no reason to add the second control."


def _provenance(matrix, pair):
    identity = {key: matrix[key] for key in ("application_revision", "input_sha256", "toolchain", "max_looks")}
    for field in ("baseline", "candidate_run"):
        inputs = pair[field].get("history_inputs")
        if inputs:
            yield json.dumps([identity, inputs["application_source"], inputs["toolchain"]], sort_keys=True)


def _decision(adapter, scenario, sources):
    costs_break_tie = scenario.route_priority == "recovery-then-looks"
    task = scenario.task
    if "full" not in task.profiles or not any(p != "full" for p in task.profiles):
        raise ValueError("A route study requires full structured and constrained search conditions")
    measured, controls = defaultdict(list), defaultdict(list)
    provenance, revisions = set(), set()
    for matrix, snapshot, replay in sources:
        lengths = {(e["ordinal"], e["side"]): len(e["steps"]) for e in snapshot["episodes"]}
        for ordinal, pair in enumerate(matrix["pairs"], 1):
            authored = adapter.scenarios[pair["scenario"]]
            if ((authored.id != scenario.id and authored.control_for != scenario.id)
                    or pair["task"] != task.id or pair.get("recovery_condition") is not None):
                continue
            revisions.add(matrix["application_revision"])
            provenance.update(_provenance(matrix, pair))
            if pair["control"]:
                # Both authoring controls use the catalog's default full-structured path.
                control = pair["control"]
                expected_layout = scenario.candidate if control == "broken" else task.baseline
                if (pair["candidate"] != expected_layout
                        or (pair["profile"], pair["rendering"], pair["scan_strategy"]) != (
                            "full", task.renderings[0], task.strategies[0])):
                    continue
                candidate = pair["candidate_run"]
                native_routes = candidate.get("routes") or {}
                native_recovery = ((native_routes.get("native") or {}).get("activation_step") is not None
                                   if candidate["policy_valid"] else None)
                controls[control].append(dict(verified=(pair["control_expectation_met"] is True
                                                        and set(native_routes) == {"native"} and native_recovery is True
                                                        and candidate["verified_success"] is True),
                                              candidate_qualified=candidate["fixture_qualified"],
                                              candidate_recovered=native_recovery,
                                              candidate_policy_passed=candidate["verified_success"],
                                              href=f"{replay}#pair-{ordinal}"))
            elif pair["scenario"] == scenario.id:
                sizes = {side: lengths[ordinal, side] for side in ("baseline", "candidate")}
                key = pair["rendering"], pair["profile"], pair["scan_strategy"]
                measured[key].append(_condition(pair, ordinal, replay, sizes))
    issues = []
    if len(provenance) > 1:
        issues.append("The comparisons or authoring controls use incompatible frozen inputs or browser toolchains.")
    for control in ("unchanged", "broken"):
        if not controls[control] or not all(item["verified"] for item in controls[control]):
            issues.append(f"The {control} authoring control is missing or unverified.")
    renderings = []
    for rendering in task.renderings:
        required, full = [], []
        for profile, strategy in product(task.profiles, task.strategies):
            rows = measured[rendering, profile, strategy]
            row = (rows[0] if len(rows) == 1 else
                   dict(profile=profile, strategy=strategy, rendering=rendering, outcome="missing",
                        reason="Multiple measurements for this condition" if rows else "Missing condition"))
            (full if profile == "full" else required).append(row)
        scoped_issues = list(issues)
        viewports = {json.dumps(row[side]["viewport"], sort_keys=True)
                     for row in required + full if row["outcome"] != "missing" for side in ("baseline", "candidate")
                     if row[side]["viewport"]}
        if len(viewports) > 1:
            scoped_issues.append("The required comparisons use different viewports at this rendering.")
        if any(row["outcome"] != "both" for row in full):
            scoped_issues.append("At least one full structured comparison lacks a verified recovery on both layouts.")
        status, advice = _recommend(required, scoped_issues, costs_break_tie)
        if status == "prerequisite" and any(m["label"] == "Temporary draft applied" for row in required
                                             for m in row["baseline"]["milestones"] + row["candidate"]["milestones"]):
            missed = [f'{row["profile"]} {_strategy_name(row["strategy"])}' for row in required
                      if row["outcome"] == "prerequisite"]
            advice = "Recovery placement remains open because a policy ended before Apply on " + ", ".join(missed) + "."
        viewport = json.loads(next(iter(viewports))) if len(viewports) == 1 else None
        renderings.append(dict(rendering=rendering, viewport=viewport, status=status, recommendation=advice, issues=scoped_issues,
                               required=required, full=full))
    return dict(application=adapter.id, title=adapter.title, source_revisions=sorted(revisions),
                scenario=scenario.id, question=task.question, baseline=task.layouts[task.baseline],
                candidate=task.layouts[scenario.candidate], discovery_breaks_tie=costs_break_tie,
                controls=dict(controls), renderings=renderings)


def _link(citation, label):
    return f'<a href="{escape(citation["href"])}">{escape(label)}</a>'


def _episode_cell(episode, application):
    if episode["recovered"] is None:
        verdict = "Recovery unverified"
    else:
        verdict = "Recovered" if episode["recovered"] else "Recovery missed"
    qualified = "qualified" if episode["fixture_qualified"] else "unqualified"
    policy = {True: "passed", False: "missed", None: "unavailable"}[episode["policy_passed"]]
    lines = [f"<strong>{verdict}</strong> · Fixture {qualified} · Policy {policy}"]
    if episode["max_looks"] is not None:
        lines.append(f'Search budget · {episode["max_looks"]} looks')
    if viewport := episode["viewport"]:
        lines.append(f'Viewport · {viewport["width"]} × {viewport["height"]} CSS px')
    if episode["reached"] is False:
        lines.append("Ended before Apply" if application == "decklab" else "Recovery opportunity unreached")
    for name, route in episode["routes"].items():
        first, active = route["first_read"], route["activation"]
        label = escape(name.capitalize()) + " route"
        if first:
            reading = _link(first, f'read at step {first["step"]}')
            label += f' {reading} after {route["first_read_looks"]} looks'
        else:
            label += " unread"
        if active:
            label += " · " + _link(active, f'activated at step {active["step"]}')
        lines.append(label)
    for milestone in episode["milestones"]:
        lines.append(escape(milestone["label"]) + " · " + ", ".join(
            _link(citation, f'Step {citation["step"]}') for citation in milestone["citations"]))
    if episode["end"]:
        lines.append(_link(episode["end"], f'Episode end at step {episode["end"]["step"]}'))
    return "<br>".join(lines)


def _strategy_name(strategy):
    return {"coverage": "outward", "top-to-bottom": "top-to-bottom"}.get(strategy, strategy)


def _table(rows, app):
    outcomes = {"gain": "Gained recovery", "loss": "Lost recovery", "both": "Both recovered",
                "neither": "Both missed recovery", "unqualified": "Pair unqualified",
                "prerequisite": "Prerequisite unreached"}
    body = []
    for row in rows:
        strategy = _strategy_name(row["strategy"]) if app["application"] == "decklab" else row["strategy"]
        condition = f'{row["profile"].capitalize()} · {strategy}'
        if row["outcome"] == "missing":
            body.append(f'<tr><th>{escape(condition)}</th><td colspan="2">{escape(row["reason"])}</td></tr>')
            continue
        delta = row["first_read_difference"]
        reading = "Paired reading difference unavailable" if delta is None else f"First reading {delta:+d} looks vs native"
        heading = _link(row, condition) + "<br>" + outcomes[row["outcome"]] + "<br>" + reading
        body.append(f'<tr><th scope="row">{heading}</th><td>{_episode_cell(row["baseline"], app["application"])}</td>'
                    f'<td>{_episode_cell(row["candidate"], app["application"])}</td></tr>')
    return ('<div class="scroll"><table><thead><tr><th scope="col">Path</th>'
            f'<th scope="col">{escape(app["baseline"])}</th><th scope="col">{escape(app["candidate"])}</th>'
            f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def _html(decision):
    title = "Should recovery have a second control?"
    parts = [f"<h1>{title}</h1>"]
    for app in decision["applications"]:
        parts.append(f'<h2>{escape(app["title"])}</h2><p>{escape(app["question"])}</p>')
        for rendering in app["renderings"]:
            label = {"default": "Default text", "enlarged": "125% text"}.get(rendering["rendering"], rendering["rendering"])
            if viewport := rendering["viewport"]:
                label += f' · {viewport["width"]} × {viewport["height"]} CSS px'
            parts.append(f'<h3>{escape(label)}</h3><p><strong>{escape(rendering["recommendation"])}</strong></p>')
            parts.extend(f'<p>{escape(issue)}</p>' for issue in rendering["issues"])
            parts.append(_table(rendering["required"], app))
            parts.append('<h4>Full structured control</h4>' + _table(rendering["full"], app))
        parts.append("<h3>Authoring controls</h3>")
        for kind, rows in app["controls"].items():
            label = "Unchanged native repeat" if kind == "unchanged" else "Omitted second route"
            for row in rows:
                fixture = "qualified" if row["candidate_qualified"] else "unqualified"
                verdict = {True: "verified", False: "missed", None: "unavailable"}[row["candidate_recovered"]]
                policy = {True: "passed", False: "missed", None: "unavailable"}[row["candidate_policy_passed"]]
                check = "verified" if row["verified"] else "unverified"
                parts.append(f'<p>{_link(row, label)} · Control {check} · Candidate fixture {fixture} · '
                             f'Recovery {verdict} · Policy {policy}</p>')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{title}</title><style>'
            'body{font:1rem/1.5 system-ui,sans-serif;color:#17362c;max-width:80rem;margin:2rem auto;padding:0 1rem}'
            '.scroll{overflow:auto}table{border-collapse:collapse;width:100%}td,th{border:1px solid #becdc5;'
            'padding:.6rem;text-align:left;vertical-align:top}th{background:#e7f0e9}a{color:#135876}'
            '</style><main>' + ''.join(parts) + '</main></html>')


def write_choice(matrix_paths, output, *, registrations=(), scenario_ids=()):
    paths = sorted({Path(path).resolve(strict=True) for path in matrix_paths})
    if not paths:
        raise ValueError("Select a saved suite containing a recovery-route comparison")
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory")
    adapters = {}
    for path in registrations:
        adapter = load_registration(path)
        if adapter.id in adapters:
            raise ValueError(f"Multiple registrations declare the same application {adapter.id}")
        adapters[adapter.id] = adapter
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix=".route-choice-", dir=output.parent) as tmp:
        staging = Path(tmp) / "report"
        staging.mkdir()
        sources = defaultdict(list)
        manifests = []
        studies = set()
        for number, path in enumerate(paths, 1):
            raw = path.read_bytes()
            matrix = json.loads(raw)
            app = matrix.get("application")
            if app not in adapters:
                adapters[app] = get_adapter(app)
            adapter = adapters[app]
            folder = f"source-{number}"
            snapshot = build_snapshot(path, staging / folder, allow_controls_only=True, adapter=adapter)
            if raw != path.read_bytes():
                raise ValueError("The source matrix changed during verification")
            selected = set()
            for pair in matrix["pairs"]:
                definition = adapter.scenarios[pair["scenario"]]
                design = adapter.scenarios.get(definition.control_for) if definition.control else definition
                if design and design.route_priority:
                    selected.add((app, design.id))
            if not selected:
                raise ValueError("Select a suite containing an authored recovery-route comparison or its controls")
            studies.update(selected)
            replay = f"{folder}/index.html"
            sources[app].append((matrix, snapshot, replay))
            manifests.append(dict(application=app, matrix_sha256=sha256(raw).hexdigest(),
                                  replay_sha256=snapshot["replay_sha256"], replay=replay))
        if set(adapters) != set(sources):
            raise ValueError("An explicitly selected registration has no matching source matrix")
        if scenario_ids:
            selection = set()
            for key in scenario_ids:
                matches = {s for s in studies if key in (s[1], "/".join(s))}
                if len(matches) != 1:
                    raise ValueError(f"Select one measured scenario using APP/SCENARIO: {key}")
                selection.update(matches)
            studies = selection
        applications = [_decision(adapters[app], adapters[app].scenarios[name], sources[app])
                        for app, name in sorted(studies)]
        decision = dict(version=1, applications=applications,
                        sources=manifests)
        (staging / "decision.json").write_text(json.dumps(decision, indent=2), encoding="utf-8")
        (staging / "index.html").write_text(_html(decision), encoding="utf-8")
        staging.rename(output)
    return output / "index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path, nargs="+", help="saved route suite matrices beside their frozen inputs and episodes")
    parser.add_argument("--adapter", type=Path, action="append", default=[], help="trusted local app registration (repeatable)")
    parser.add_argument("--scenario", action="append", default=[], help="select a measured scenario by ID or APP/SCENARIO")
    parser.add_argument("--output", type=Path, required=True, help="fresh directory for the portable decision and replays")
    args = parser.parse_args(argv)
    try:
        page = write_choice(args.matrix, args.output, registrations=args.adapter, scenario_ids=args.scenario)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Recovery route comparison failed: {error}\n")
    print(f"Open {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
