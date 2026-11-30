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
                or set(path) - required - {"milestone", "recovery_condition", "max_first_read_looks"}
                or not all(_text(path[key]) for key in required)
                or path["side"] not in ("baseline", "candidate")
                or any(path.get(key) is not None and not _text(path[key])
                       for key in ("milestone", "recovery_condition"))):
            raise ValueError("Each named path needs a scenario, task, layout, side (baseline or candidate), "
                             "profile, rendering and scan_strategy. Optional fields are milestone, "
                             "recovery_condition and max_first_read_looks")
        if "max_first_read_looks" in path:
            limit = path["max_first_read_looks"]
            if type(limit) is not int or limit < 0:
                raise ValueError("max_first_read_looks must be a nonnegative integer")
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


def _reading(episode, prefix):
    """Use the task's verified first reading, or the final projected step for a qualified miss."""
    if (episode and episode["policy_valid"] and episode["steps"]
            and "first_read_step" in episode and "first_read_looks" in episode):
        step, looks = episode["first_read_step"], episode["first_read_looks"]
        if step is None and looks is None:
            return dict(state="unread", looks=None, href=_link(prefix, episode, len(episode["steps"])))
        href = _link(prefix, episode, step)
        if href and type(looks) is int and 0 <= looks < step:
            return dict(state="read", looks=looks, href=href)
    return dict(state="unavailable", looks=None, href=None)


def _review_path(requirement, old, new, global_issues, revisions):
    milestone = requirement.get("milestone")
    row = dict(requirement, milestone=milestone, status="inconclusive", reason_codes=[], issues=[],
               first_divergence=None, driving_milestones=[])
    for side, episode in (("baseline", old), ("current", new)):
        row[f"{side}_fixture_qualified"] = episode["fixture_qualified"] if episode else None
        row[f"{side}_verified_success"] = episode["verified_success"] if episode and episode["policy_valid"] else None
    ceiling = requirement.get("max_first_read_looks")
    milestones = [milestone]
    if ceiling is not None:
        episode = old or new or {}
        row["reading_cost"] = dict(target_label=episode.get("target_label", "Task target"),
                                   baseline=_reading(old, "baseline"), current=_reading(new, "current"))
        if milestone is not None:
            milestones.append(None)  # Cost requirements also require independent task completion.
    for selected in milestones:
        before, baseline_href = _witness(old, selected, "baseline")
        after, current_href = _witness(new, selected, "current")
        row["driving_milestones"].append(dict(label=selected or "Independent completion", change="inconclusive",
                                              baseline_verified=before, baseline_href=baseline_href,
                                              current_verified=after, current_href=current_href))
    if old is None or new is None:
        for label, episode in (("Baseline", old), ("Current", new)):
            if episode is None:
                row["issues"].append(f"{label} suite has no design episode for the required task and condition.")
        row["reason_codes"].append("missing-condition")
        return row

    if ceiling is not None and any(row["reading_cost"][side]["state"] == "unavailable"
                                   for side in ("baseline", "current")):
        row["issues"].append("The first-reading measurement lacks verified projected trace evidence.")
        row["reason_codes"].append("missing-reading-evidence")
        return row
    comparison = _compare_condition(old, new, global_issues, *revisions, allow_trace_change=True)
    for key, code in (("fixture_issues", "broken-fixture"), ("incompatibilities", "incompatible-inputs")):
        if comparison[key]:
            row["issues"].extend(comparison[key])
            row["reason_codes"].append(code)
    row["first_divergence"] = comparison["first_divergence"]
    if row["issues"]:
        return row
    witnesses = row["driving_milestones"]
    if any(w[f"{side}_verified"] is None for w in witnesses for side in ("baseline", "current")):
        row["reason_codes"].append("missing-milestone")
        row["issues"].append("The required outcome is absent or lacks its supporting evidence.")
        return row
    if not all(w["baseline_verified"] for w in witnesses):
        row["reason_codes"].append("baseline-unverified")
        row["issues"].append("The accepted baseline did not verify the outcome requested for preservation.")
        return row
    if ceiling is not None:
        baseline = row["reading_cost"]["baseline"]
        if baseline["state"] != "read" or baseline["looks"] > ceiling:
            row["reason_codes"].append("baseline-unverified")
            row["issues"].append(f"The accepted baseline did not establish a first reading within {ceiling} paid looks.")
            return row
        current = row["reading_cost"]["current"]
        if current["state"] == "unread":
            row["reason_codes"].append("target-unread")
            row["issues"].append("The policy ended without reading the required target.")
        elif current["looks"] > ceiling:
            row["reason_codes"].append("reading-ceiling-exceeded")
            row["issues"].append(f'The first reading took {current["looks"]} paid looks, above the maximum of {ceiling}.')
        if not new["verified_success"]:
            row["reason_codes"].append("completion-lost")
            row["issues"].append("The independent evaluator did not verify task completion.")
    for witness in witnesses:
        witness["change"] = "preserved" if witness["current_verified"] else "lost"
    if row["reason_codes"] or any(w["change"] == "lost" for w in witnesses):
        row["status"] = "lost"
    else:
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
