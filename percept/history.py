"""Save a qualified suite baseline and compare it with another measured revision."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory


EXPECTED = ("unchanged", "application-revision")
CONDITION = ("scenario", "task", "layout", "side", "profile", "rendering", "scan_strategy")
INPUTS = {
    "application_source": "application source digest",
    "fixture_version": "fixture version",
    "evaluator_version": "evaluator version",
    "policy_version": "policy version",
    "projection_version": "projection version",
    "toolchain": "toolchain",
    "rendering": "measured rendering",
    "budgets": "configured policy budgets",
    "fixture": "starting fixture data",
}


def _by_condition(snapshot, *, allow_empty=False):
    indexed = {}
    for episode in snapshot["episodes"]:
        key = tuple(episode[field] for field in CONDITION) + (episode.get("recovery_condition") or "",)
        if key in indexed:
            raise ValueError("Duplicate episode for the same scenario, layout and condition")
        indexed[key] = episode
    if not indexed and not allow_empty:
        raise ValueError("Select at least one design comparison to track")
    return indexed


def _input_changes(baseline, current, expected):
    changes = []
    if baseline["application"] != current["application"]:
        changes.append("The selected application changed.")
    if baseline["application_revision"] != current["application_revision"] and expected == "unchanged":
        changes.append("The application revision changed in an unchanged repeat.")
    left, right = baseline["input_sha256"], current["input_sha256"]
    changed = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
    if changed:
        changes.append("Frozen harness inputs changed (" + ", ".join(changed) + ").")
    for name, snapshot in (("Baseline", baseline), ("Current", current)):
        if snapshot["unchanged_inputs"] is not True:
            changes.append(f"{name} experiment inputs changed during execution.")
    return changes


def _link(prefix, episode, number):
    if type(number) is not int or not 1 <= number <= len(episode["steps"]):
        return None
    from .suite_report import replay_step_anchor
    anchor = replay_step_anchor(episode["ordinal"], episode["side"], number)
    return f'{prefix}/index.html#{anchor}'


def _divergence(old, new, changes):
    """Compare projected steps in chronological order. A shorter trace ends at its last receipt."""
    left, right = old["steps"], new["steps"]
    for index in range(max(len(left), len(right))):
        if index < min(len(left), len(right)) and left[index] == right[index]:
            continue
        if index >= len(left):
            kind = "The current episode continued after the baseline ended."
        elif index >= len(right):
            kind = "The baseline episode continued after the current episode ended."
        else:
            kind = "First differing projected view, action or receipt."
        return dict(description=kind, baseline_href=_link("baseline", old, min(index + 1, len(left))),
                    current_href=_link("current", new, min(index + 1, len(right))))
    if changes:
        # A trusted state check can differ even when the policy saw exactly the same steps.
        first = min(changes, key=lambda m: m["evidence_step"] or float("inf"))
        return dict(description=f'Independent evaluator divergence · {first["label"]}.',
                    baseline_href=first["baseline_href"], current_href=first["current_href"])
    if old["verified_success"] != new["verified_success"]:
        return dict(description="The final independent completion verdict changed.",
                    baseline_href=_link("baseline", old, len(left)), current_href=_link("current", new, len(right)))
    return None


def _milestone_changes(old, new):
    changes = []
    for before, after in zip(old["milestones"], new["milestones"]):
        if before["verified"] == after["verified"]:
            continue
        gained = after["verified"]
        milestone = after if gained else before
        # A milestone supported by several observations becomes established at the last citation.
        evidence_step = max(milestone["steps"], default=None)
        changes.append(dict(label=milestone["label"], change="gained" if gained else "lost", evidence_step=evidence_step,
                            baseline_href=_link("baseline", old, (evidence_step if not gained else None) or len(old["steps"])),
                            current_href=_link("current", new, (evidence_step if gained else None) or len(new["steps"]))))
    return changes


def _verdict(gain, loss):
    if gain and loss:
        return "trade-off"
    if loss:
        return "regression"
    return "improvement" if gain else "unchanged"


def _observed(episode, side):
    if episode is None:
        return None
    observation = {k: episode.get(k) for k in ("verified_success", "fixture_qualified", "first_read_looks",
                                                "first_read_step", "history_inputs")}
    observation["first_read_href"] = _link(side, episode, episode.get("first_read_step"))
    observation["episode_end_href"] = _link(side, episode, len(episode["steps"]))
    original, delta = episode.get("original_box"), episode.get("displacement_css_px")
    observation["target_origin_css_px"] = None
    if original and delta:
        observation["target_origin_css_px"] = {axis: original[axis] + delta[axis] for axis in ("x", "y")}
    return observation


def _budget_changes(before, after, prefix=""):
    for key in sorted(before.keys() | after.keys()):
        left, right = before.get(key), after.get(key)
        label = f"{prefix}.{key}" if prefix else key
        if isinstance(left, dict) and isinstance(right, dict):
            yield from _budget_changes(left, right, label)
        elif left != right:
            yield f"{label} from {left} to {right}"


def _compare_condition(old, new, global_changes, baseline_revision, current_revision, *, allow_trace_change=False):
    episode = old or new
    row = {k: episode[k] for k in (*CONDITION, "task_title", "layout_label")}
    if episode.get("recovery_condition") is not None:
        row["recovery_condition"] = episode["recovery_condition"]
    row["target_label"] = episode.get("target_label", episode["layout_label"])
    changes, failures = list(global_changes), []
    row.update(status="inconclusive", stable_repeat=None, gained=[], lost=[], milestone_changes=[],
               first_divergence=None, first_read_looks_delta=None, incompatibilities=changes, fixture_issues=failures,
               baseline=_observed(old, "baseline"), current=_observed(new, "current"))
    if old is None or new is None:
        source = "baseline" if old is None else "current"
        changes.append(f"The {source} run has no matching task, layout and experimental condition.")
        return row
    versions = (baseline_revision, current_revision)
    for name, item, revision in zip(("Baseline", "Current"), (old, new), versions):
        if item["fixture_qualified"] is not True:
            failures.append(f"{name} fixture did not qualify.")
        if item.get("pair_treatment_missing"):
            failures.append(f"{name} layout pair omitted the requested placement.")
        if item["policy_valid"] is not True or type(item["verified_success"]) is not bool:
            failures.append(f"{name} independent policy evaluation is unavailable.")
        if item["comparable"] is not True:
            failures.append(f"{name} layout pair did not qualify for comparison.")
        provenance = item.get("history_inputs") or {}
        if provenance.get("version") != 1 or provenance.get("application_revision") != revision:
            changes.append(f"{name} episode has missing or inconsistent revision provenance.")
        missing = [label for key, label in INPUTS.items() if not provenance.get(key)]
        if missing:
            changes.append(f"{name} episode lacks " + ", ".join(missing) + ".")
    left, right = old.get("history_inputs") or {}, new.get("history_inputs") or {}
    same_revision = baseline_revision == current_revision
    for field, label in INPUTS.items():
        if field not in left or field not in right or (field == "application_source" and not same_revision):
            continue
        if left[field] != right[field]:
            detail = ""
            if field == "budgets" and isinstance(left[field], dict) and isinstance(right[field], dict):
                detail = " (" + ", ".join(_budget_changes(left[field], right[field])) + ")"
            changes.append(f"The {label} changed{detail}.")
    labels = [m["label"] for m in old["milestones"]]
    if labels != [m["label"] for m in new["milestones"]] or len(labels) != len(set(labels)):
        changes.append("The task milestone definitions differ or contain duplicate labels.")
    if changes or failures:
        return row

    milestones = _milestone_changes(old, new)
    row["first_divergence"] = _divergence(old, new, milestones)
    if same_revision:
        repeat_fields = ("steps", "evaluation_sha256", "start_sha256", "original_box", "displacement_css_px",
                         "verified_success", "milestones", "first_read_step", "first_read_looks")
        changed = [key for key in repeat_fields if old[key] != new[key]]
        if old.get("recovery") != new.get("recovery"):
            changed.append("recovery")
        row["stable_repeat"] = not changed
        # Release requirements may survive a different search. A same-revision
        # repeat may differ only in its projected steps and their derived citations.
        trace_fields = {"steps", "milestones", "first_read_step", "first_read_looks"}
        trace_only = (allow_trace_change and "steps" in changed and not set(changed) - trace_fields
                      and all(a["verified"] == b["verified"] and a["citation_required"] == b["citation_required"]
                              for a, b in zip(old["milestones"], new["milestones"])))
        if changed and not trace_only:
            changes.append("The deterministic repeat differed (" + ", ".join(changed) + ").")
            return row
    row["milestone_changes"] = milestones
    for item in milestones:
        row[item["change"]].append(item["label"])
    gain = new["verified_success"] and not old["verified_success"]
    loss = old["verified_success"] and not new["verified_success"]
    row["status"] = _verdict(gain or row["gained"], loss or row["lost"])
    if None not in (old["first_read_looks"], new["first_read_looks"]):
        row["first_read_looks_delta"] = new["first_read_looks"] - old["first_read_looks"]
    return row


def compare_snapshots(baseline, current, expected):
    if expected not in EXPECTED:
        raise ValueError("Declare the expected input change")
    shared = _input_changes(baseline, current, expected)
    old, new = _by_condition(baseline), _by_condition(current)
    keys = sorted(old.keys() | new.keys())
    revisions = baseline["application_revision"], current["application_revision"]
    conditions = [_compare_condition(old.get(key), new.get(key), shared, *revisions) for key in keys]
    statuses = {row["status"] for row in conditions}
    suite_issues = []
    for name, snapshot in (("Baseline", baseline), ("Current", current)):
        if snapshot["qualified_suite"] is not True:
            suite_issues.append(f"{name} suite qualification is incomplete.")
    verdict = _verdict(bool(statuses & {"improvement", "trade-off"}), bool(statuses & {"regression", "trade-off"}))
    if "inconclusive" in statuses or suite_issues:
        verdict = "inconclusive"
    return dict(version=1, application=baseline["application"], expected=expected, baseline_revision=revisions[0],
                current_revision=revisions[1], verdict=verdict, suite_issues=suite_issues, conditions=conditions,
                baseline_inputs=baseline["input_sha256"], current_inputs=current["input_sha256"])


def _issues(report):
    reasons = [*report["suite_issues"]]
    for row in report["conditions"]:
        reasons.extend(row["fixture_issues"] + row["incompatibilities"])
    return " ".join(dict.fromkeys(reasons))


def _report(matrix, store, baseline, expected, output, requirements=None, *, adapter=None):
    from .history_store import build_snapshot, load_baseline
    previous, replay = load_baseline(store, baseline)
    output = Path(output).absolute()
    if output.exists() or output.resolve().is_relative_to(Path(store).resolve()):
        raise ValueError("Choose a fresh report directory outside the baseline store")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "report"
        current = build_snapshot(matrix, staging / "current", allow_controls_only=requirements is not None,
                                 adapter=adapter)
        (staging / "baseline").mkdir()
        shutil.copyfile(replay, staging / "baseline" / "index.html")
        if requirements is None:
            from .history_report import render
            result = compare_snapshots(previous, current, expected)
            filename = "history.json"
        else:
            from .release_review import review_paths
            from .release_report import render
            result = review_paths(previous, current, expected, requirements, baseline_name=baseline)
            filename = "review.json"
        (staging / filename).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        (staging / "index.html").write_text(render(result), encoding="utf-8")
        staging.rename(output)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("save", "record a qualified baseline"), ("compare", "write an offline revision brief"),
                            ("review", "check the paths a release must preserve"),
                            ("accept", "record a qualified revision under a new baseline name")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("matrix", type=Path, help="a completed revision-aware suite matrix.json")
        command.add_argument("--store", type=Path, required=True, help="directory of named baselines")
        command.add_argument("--adapter", type=Path, help="trusted local Python registration for an external app")
        if name in ("save", "accept"):
            command.add_argument("--name", required=True, help="a new, unique baseline name")
        if name != "save":
            command.add_argument("--baseline", required=True, help="the saved baseline to compare")
            command.add_argument("--expect", required=True, choices=EXPECTED, help="input allowed to change")
        if name in ("compare", "review"):
            command.add_argument("--output", type=Path, required=True, help="fresh directory for the portable brief")
        if name == "review":
            command.add_argument("--requirements", type=Path, required=True, help="JSON file naming the required paths")
    args = parser.parse_args(argv)
    try:
        from .suite_adapters import load_registration
        adapter = load_registration(args.adapter) if args.adapter else None
        if args.command in ("compare", "review"):
            requirements = None
            if args.command == "review":
                from .release_review import validate_requirements
                requirements = json.loads(args.requirements.read_bytes())
                validate_requirements(requirements)
            result = _report(args.matrix, args.store, args.baseline, args.expect, args.output, requirements,
                             adapter=adapter)
            print(f'{result["verdict"]} · {args.output / "index.html"}')
            return result.get("exit_code", 0)
        from .history_store import build_snapshot, load_baseline, save_baseline
        with TemporaryDirectory() as temp:
            replay_dir = Path(temp) / "replay"
            snapshot = build_snapshot(args.matrix, replay_dir, adapter=adapter)
            if snapshot["qualified_suite"] is not True or not snapshot["unchanged_inputs"]:
                raise ValueError("A baseline requires a qualified, input-stable design run")
            # A self-comparison also checks every design episode has complete version and outcome evidence.
            check = compare_snapshots(snapshot, snapshot, "unchanged")
            if check["verdict"] != "unchanged":
                raise ValueError(f"Incomplete episode provenance prevents saving this baseline. {_issues(check)}")
            if args.command == "accept":
                prior, _ = load_baseline(args.store, args.baseline)
                review = compare_snapshots(prior, snapshot, args.expect)
                if review["verdict"] == "inconclusive":
                    raise ValueError(f"This revision cannot be accepted under the declared comparison. {_issues(review)}")
            path = save_baseline(args.store, args.name, snapshot, replay_dir / "index.html",
                                 parent=getattr(args, "baseline", None), expected=getattr(args, "expect", None))
            print(f"Saved baseline {args.name} at {path}")
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"History {args.command} failed · {exc}", file=sys.stderr)
        return 2 if args.command == "review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
