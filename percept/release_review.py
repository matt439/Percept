"""Evaluate a named set of release requirements against two verified suite snapshots."""
from .history import CONDITION, EXPECTED, _by_condition, _compare_condition, _input_changes, _link


EXIT_CODES = {"preserved": 0, "trace-changed": 0, "lost": 1, "inconclusive": 2}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_requirements(document):
    if (not isinstance(document, dict) or set(document) != {"name", "application", "paths"}
            or not _text(document["name"]) or not _text(document["application"])
            or not isinstance(document["paths"], list) or not document["paths"]):
        raise ValueError("Requirements need a name, application and nonempty list of paths")
    names = set()
    required = {"name", *CONDITION}
    for path in document["paths"]:
        if (not isinstance(path, dict) or not required.issubset(path)
                or set(path) - required - {"milestone", "recovery_condition"}
                or not all(_text(path[key]) for key in required)
                or path["side"] not in ("baseline", "candidate")
                or any(path.get(key) is not None and not _text(path[key])
                       for key in ("milestone", "recovery_condition"))):
            raise ValueError("Each named path needs a scenario, task, layout, side (baseline or candidate), "
                             "profile, rendering and scan_strategy, with optional milestone and recovery_condition")
        if path["name"] in names:
            raise ValueError(f"Duplicate path name {path['name']!r}")
        names.add(path["name"])


def _witness(episode, milestone, prefix):
    """Link to the last supporting citation, or to episode end for an independent verdict or miss."""
    if not episode or not episode["policy_valid"]:
        return None, None
    step = len(episode["steps"])
    verified = episode["verified_success"]
    if milestone is not None:
        selected = next((m for m in episode["milestones"] if m["label"] == milestone), None)
        if selected is None:
            return None, None
        verified = selected["verified"]
        if verified and selected["steps"]:
            step = max(selected["steps"])
        elif verified and selected["citation_required"]:
            return None, None
    href = _link(prefix, episode, step)
    return (verified, href) if href else (None, None)


def _review_path(requirement, old, new, global_issues, revisions):
    milestone = requirement.get("milestone")
    row = dict(requirement, milestone=milestone, status="inconclusive", reason_codes=[], issues=[],
               first_divergence=None, driving_milestones=[])
    for side, episode in (("baseline", old), ("current", new)):
        row[f"{side}_fixture_qualified"] = episode["fixture_qualified"] if episode else None
        row[f"{side}_verified_success"] = episode["verified_success"] if episode and episode["policy_valid"] else None
    before, baseline_href = _witness(old, milestone, "baseline")
    after, current_href = _witness(new, milestone, "current")
    witness = dict(label=milestone or "Independent completion", change="inconclusive",
                   baseline_verified=before, baseline_href=baseline_href,
                   current_verified=after, current_href=current_href)
    row["driving_milestones"].append(witness)
    if old is None or new is None:
        for label, episode in (("Baseline", old), ("Current", new)):
            if episode is None:
                row["issues"].append(f"{label} suite has no design episode for the required task and condition.")
        row["reason_codes"].append("missing-condition")
        return row

    comparison = _compare_condition(old, new, global_issues, *revisions, allow_trace_change=True)
    for key, code in (("fixture_issues", "broken-fixture"), ("incompatibilities", "incompatible-inputs")):
        if comparison[key]:
            row["issues"].extend(comparison[key])
            row["reason_codes"].append(code)
    row["first_divergence"] = comparison["first_divergence"]
    if row["issues"]:
        return row
    if before is None or after is None:
        row["reason_codes"].append("missing-milestone")
        row["issues"].append("The required outcome is absent or lacks its supporting evidence.")
    elif not before:
        row["reason_codes"].append("baseline-unverified")
        row["issues"].append("The accepted baseline did not verify the outcome requested for preservation.")
    elif not after:
        row["status"] = witness["change"] = "lost"
    else:
        witness["change"] = "preserved"
        row["status"] = "trace-changed" if old["steps"] != new["steps"] else "preserved"
    return row


def review_paths(baseline, current, expected, requirements, *, baseline_name=None):
    """Assess only the specified design episodes, with each episode's paired fixture qualification."""
    validate_requirements(requirements)
    if expected not in EXPECTED:
        raise ValueError("Declare the expected input change")
    global_issues = _input_changes(baseline, current, expected)
    if requirements["application"] != baseline["application"]:
        global_issues.append("The required paths belong to a different application than the accepted baseline.")
    revisions = baseline["application_revision"], current["application_revision"]
    old, new = _by_condition(baseline), _by_condition(current, allow_empty=True)
    paths = []
    for path in requirements["paths"]:
        key = tuple(path[field] for field in CONDITION) + (path.get("recovery_condition") or "",)
        paths.append(_review_path(path, old.get(key), new.get(key), global_issues, revisions))
    statuses = {row["status"] for row in paths}
    verdict = next(value for value in ("lost", "inconclusive", "trace-changed", "preserved") if value in statuses)
    return dict(version=1, name=requirements["name"], application=requirements["application"],
                expected=expected, baseline_name=baseline_name, baseline_revision=revisions[0],
                current_revision=revisions[1], baseline_inputs=baseline["input_sha256"],
                current_inputs=current["input_sha256"], issues=global_issues,
                verdict=verdict, exit_code=EXIT_CODES[verdict], paths=paths)
