"""Choose among an application's declared layouts using qualified, saved comparisons."""
import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .history_store import build_snapshot
from .suite_adapters import load_registration
from .suite_report import replay_step_anchor


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _identity(row):
    # Two independently repeated baselines must have the same projected episode,
    # measured geometry, initial state, inputs and independent evaluation.
    return _digest({key: row[key] for key in (
        "history_inputs", "start_sha256", "original_box", "displacement_css_px", "evaluation_sha256",
        "milestones", "verified_success", "first_read_step", "first_read_looks", "steps",
    )})


def provenance(snapshot, inputs):
    return _digest(dict(application=snapshot["application_revision"], hashes=snapshot["input_sha256"],
                        source=inputs.get("application_source"), toolchain=inputs.get("toolchain"),
                        max_looks=snapshot.get("max_looks")))


def evaluate_condition(condition, pairs, *, baseline, layouts, result):
    """Compare qualified pairs to one measured baseline in a single task and condition."""
    issues, sources, baseline_ids = [], set(), set()
    seen, outcomes, links = {}, {}, set()
    for native, candidate, provenance, replay in sorted(pairs, key=lambda p: (p[3], p[0]["ordinal"], p[1]["layout"])):
        links.add(f'{replay}#pair-{native["ordinal"]}')
        layout = candidate["layout"]
        if (native["layout"] != baseline or layout not in layouts or layout == baseline
                or not all(row["comparable"] and row["fixture_qualified"] for row in (native, candidate))
                or not native["history_inputs"] or native["history_inputs"] != candidate["history_inputs"]
                or not native["start_sha256"] or native["start_sha256"] != candidate["start_sha256"]):
            issues.append(f"The {baseline} and {layout} pair lacks matching, qualified inputs.")
            continue
        sources.add(provenance)
        baseline_ids.add(_identity(native))
        for row in (native, candidate):
            name = row["layout"]
            signature = _identity(row)
            if name in seen:
                if seen[name] != signature and name != baseline:
                    issues.append(f"Repeated {name} measurements disagree.")
                continue
            seen[name] = signature
            outcomes[name] = result(row, replay)
    if len(sources) > 1:
        issues.append("The paired comparisons use incompatible application, implementation or toolchain inputs.")
    if len(baseline_ids) > 1:
        issues.append(f"The repeated {baseline} baseline differs in measured inputs, geometry, projected steps or evaluation.")
    missing = [name for name in layouts if name not in seen]
    if missing:
        issues.append("Missing qualified evidence for " + ", ".join(missing) + ".")
    if not issues:
        original = outcomes[baseline]["first_read_looks"]
        for name in layouts:
            if name != baseline:
                cost = outcomes[name]["first_read_looks"]
                outcomes[name][f"look_delta_from_{baseline}"] = None if cost is None or original is None else cost - original
    return dict(condition=condition, issues=sorted(set(issues)), pair_links=sorted(links),
                layouts={} if issues else outcomes), sources


def verdict(required_rows, layouts, issues):
    """Return eligibility and every measured missed condition for each layout."""
    missed = {name: [row["condition"] for row in required_rows
                     if not row["issues"] and not row["layouts"][name]["met"]] for name in layouts}
    if issues or any(row["issues"] for row in required_rows):
        return "inconclusive", [], missed
    selected = [name for name in layouts if not missed[name]]
    status = "recommend" if len(selected) == 1 else "tie" if selected else "unmet"
    return status, selected, missed


def _catalog(adapter, choice):
    tasks = {}
    designs = None
    for requirement in sorted(choice.tasks, key=lambda req: req.task):
        task = adapter.tasks.get(requirement.task)
        if not task or task.id in tasks or not requirement.outcome.strip():
            raise ValueError("Declare each registered task once with its outcome milestone")
        scenarios = [adapter.scenarios.get(name) for name in requirement.scenarios]
        if (len(scenarios) < 2 or any(s is None or s.task != task or s.control or s.candidate == task.baseline
                                     for s in scenarios) or len({s.candidate for s in scenarios}) != len(scenarios)):
            raise ValueError("Declare separate design scenarios with one common task and baseline")
        layouts = (task.baseline, *sorted(s.candidate for s in scenarios))
        if designs and designs != layouts:
            raise ValueError("Compare the same candidate layouts and baseline across neighbouring tasks")
        designs = layouts
        conditions = set(requirement.conditions)
        supported = {f"{r}/{p}/{s}" for r in task.renderings for p in task.profiles for s in task.strategies}
        if not conditions or not conditions <= supported:
            raise ValueError(f"Expected supported rendering/profile/strategy conditions for {task.id}")
        tasks[task.id] = requirement
    if not choice.required_tasks or not set(choice.required_tasks) <= tasks.keys():
        raise ValueError("Select at least one of the declared tasks as required")
    return tasks, designs


def _observations(adapter, tasks, sources):
    grouped = defaultdict(list)
    for snapshot, replay in sources:
        if snapshot["application"] != adapter.id:
            raise ValueError("The selected comparison and suite evidence must belong to the same application")
        pairs = defaultdict(dict)
        for row in snapshot["episodes"]:
            requirement = tasks.get(row["task"])
            if requirement and row["scenario"] in requirement.scenarios and row.get("recovery_condition") is None:
                pairs[row["ordinal"]][row["side"]] = row
        for pair in pairs.values():
            native, candidate = pair["baseline"], pair["candidate"]
            condition = "/".join(native[key] for key in ("task", "rendering", "profile", "scan_strategy"))
            inputs = native["history_inputs"] or {}
            grouped[condition].append((native, candidate, provenance(snapshot, inputs), replay))
    return grouped


def _outcome(row, replay, label):
    milestones = {m["label"]: m for m in row["milestones"]}
    if label not in milestones:
        raise ValueError(f"The task evidence does not define the declared outcome {label!r}")
    milestone = milestones[label]
    met = row["verified_success"] and milestone["verified"] and bool(milestone["steps"])
    citations = []

    def cite(name, step):
        anchor = replay_step_anchor(row["ordinal"], row["side"], step)
        citations.append(dict(label=name, step=step, href=f"{replay}#{anchor}"))

    if row["first_read_step"] is not None:
        cite(row["target_label"], row["first_read_step"])
    for step in milestone["steps"] if milestone["verified"] else ():
        cite(label, step)
    cite("Episode end", len(row["steps"]))
    return dict(met=met, fixture_qualified=row["fixture_qualified"], policy_passed=row["verified_success"],
                first_read_looks=row["first_read_looks"], citations=citations)


def decide(adapter, choice, sources):
    """Evaluate verified snapshots using the application author's declared tasks and requirements."""
    tasks, layouts = _catalog(adapter, choice)
    grouped = _observations(adapter, tasks, sources)
    conditions, required_sources = [], set()
    optional_sources = defaultdict(set)
    for task, requirement in tasks.items():
        for path in sorted(set(requirement.conditions)):
            name = f"{task}/{path}"
            row, used = evaluate_condition(name, grouped[name], baseline=layouts[0], layouts=layouts,
                                           result=lambda r, replay: _outcome(r, replay, requirement.outcome))
            row.update(task=task, outcome=requirement.outcome, required=task in choice.required_tasks)
            conditions.append(row)
            if row["required"]:
                required_sources.update(used)
            else:
                optional_sources[task].update(used)
    issues = ["The required conditions span incompatible frozen inputs."] if len(required_sources) > 1 else []
    for row in conditions:
        if (not row["required"] and optional_sources[row["task"]]
                and len(optional_sources[row["task"]] | required_sources) > 1):
            row["issues"].append("This neighbouring task cannot be compared across the different frozen inputs.")
            row["layouts"] = {}
    status, selected, missed = verdict([r for r in conditions if r["required"]], layouts, issues)
    return dict(version=1, title=choice.title, baseline=layouts[0], status=status, selected=selected,
                requirements=[r["condition"] for r in conditions if r["required"]], missed=missed,
                issues=issues, conditions=conditions)


def _report(decision, adapter):
    task = adapter.tasks[decision["conditions"][0]["task"]]
    names = task.layouts
    baseline = decision["baseline"]
    results = {
        "recommend": "Choose " + ", ".join(names[s] for s in decision["selected"])
                     + ". It alone met the outcome on every required path.",
        "tie": ", ".join(names[s] for s in decision["selected"]) + " meet every required outcome.",
        "unmet": "Every tested layout misses at least one required outcome.",
        "inconclusive": "The required paths lack comparable evidence.",
    }
    title = escape(decision["title"])
    parts = [f'<h1>{title}</h1><p><strong>{escape(results[decision["status"]])}</strong></p>']
    for issue in decision["issues"]:
        parts.append(f'<p>{escape(issue)}</p>')
    rows_by_name = {r["condition"]: r for r in decision["conditions"]}

    def path_link(row, layout):
        result = row["layouts"][layout]
        # The last citation always opens the episode end. A measured success also
        # cites its admitted action immediately before that final citation.
        citation = result["citations"][-2 if result["met"] else -1]
        path = row["condition"].split("/", 1)[1].replace("/", " · ")
        label = f'{adapter.tasks[row["task"]].title} ({path})'
        return f'<a href="{escape(citation["href"])}">{escape(label)}</a>'

    if decision["status"] in ("recommend", "tie", "unmet"):
        for layout, missing in decision["missed"].items():
            if missing:
                links = ", ".join(path_link(rows_by_name[path], layout) for path in missing)
                parts.append(f'<p>{escape(names[layout])} missed {links}.</p>')
        for key in sorted({row["task"] for row in decision["conditions"]}):
            task_rows = [r for r in decision["conditions"] if r["task"] == key]
            if all(row["layouts"] and all(res["met"] for res in row["layouts"].values()) for row in task_rows):
                count = "the measured path" if len(task_rows) == 1 else f"all {len(task_rows)} measured paths"
                parts.append(f'<p>Every design met “{escape(task_rows[0]["outcome"])}” '
                             f'on {count}.</p>')
    for row in decision["conditions"]:
        task = adapter.tasks[row["task"]]
        path = row["condition"].split("/", 1)[1].replace("/", " · ")
        required = "Required" if row["required"] else "Additional measured path"
        parts.append(f'<h2>{escape(task.title)} · {escape(path)}</h2><p>{required} · {escape(row["outcome"])}</p>')
        if row["issues"]:
            links = " · ".join(f'<a href="{escape(link)}">Source pair {i}</a>'
                               for i, link in enumerate(row["pair_links"], 1))
            parts.append("<p>" + escape(" ".join(row["issues"])) + " " + links + "</p>")
            continue
        parts.append('<div class="table"><table><thead><tr><th>Design</th><th>Task outcome</th><th>Paid looks to first reading</th>'
                     '<th>Projected steps</th></tr></thead><tbody>')
        for layout in (baseline, *sorted(set(row["layouts"]) - {baseline})):
            result = row["layouts"][layout]
            status = "Met" if result["met"] else "Missed"
            if result["met"] != row["layouts"][baseline]["met"]:
                status += " · gain over baseline" if result["met"] else " · loss from baseline"
            policy = "passed" if result["policy_passed"] else "missed"
            looks = result["first_read_looks"]
            count = "Unread" if looks is None else str(looks)
            delta = result.get(f"look_delta_from_{baseline}")
            if delta is not None:
                count += f" ({delta:+d} vs baseline)"
            citations = " · ".join(f'<a href="{escape(c["href"])}">{escape(c["label"])} ({c["step"]})</a>'
                                   for c in result["citations"])
            parts.append(f'<tr><th scope="row">{escape(task.layouts[layout])}</th><td>{status}<br>'
                         f'Fixture qualified · Policy {policy}</td><td>{count}</td><td>{citations}</td></tr>')
        parts.append('</tbody></table></div>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1"><title>{title}</title>'
            '<style>body{font:1rem/1.45 system-ui,sans-serif;max-width:70rem;margin:auto;padding:1rem}'
            '.table{overflow-x:auto}table{border-collapse:collapse}th,td{border:1px solid #bdc8c4;text-align:left;'
            'padding:.5rem;vertical-align:top}h2{margin-top:2rem}a{color:#175979}</style><main>'
            + "".join(parts) + '</main></html>')


def write_choice(matrix_paths, output, *, adapter, choice):
    """Requalify each saved comparison and publish a portable decision with its cited replays."""
    if choice not in adapter.choices:
        raise ValueError(f"Choose one of the registered decisions: {', '.join(sorted(adapter.choices))}")
    paths = sorted({Path(path).resolve(strict=True) for path in matrix_paths})
    output = Path(output).absolute()
    if not paths or output.exists():
        raise ValueError("Select at least one saved matrix and a fresh output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".choice-", dir=output.parent) as tmp:
        staging = Path(tmp) / "report"
        staging.mkdir()
        sources = []
        for number, path in enumerate(paths, 1):
            folder = f"source-{number}"
            snapshot = build_snapshot(path, staging / folder, adapter=adapter, include_suite_budget=True)
            sources.append((snapshot, f"{folder}/index.html"))
        decision = decide(adapter, adapter.choices[choice], sources)
        (staging / "decision.json").write_text(json.dumps(decision, indent=2), encoding="utf-8")
        (staging / "index.html").write_text(_report(decision, adapter), encoding="utf-8")
        staging.rename(output)
    return output / "index.html"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path, nargs="+", help="saved suite matrices with their episode directories")
    parser.add_argument("--adapter", required=True, type=Path, help="trusted application registration")
    parser.add_argument("--choice", required=True, help="decision name declared by the application")
    parser.add_argument("--output", required=True, type=Path, help="fresh directory for the portable brief")
    args = parser.parse_args(argv)
    try:
        page = write_choice(args.matrix, args.output, adapter=load_registration(args.adapter), choice=args.choice)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Design choice failed: {error}\n")
    print(f"Open {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
