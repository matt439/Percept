"""Export a suite matrix and its projected steps as a portable decision brief."""

from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

from .benchmark_report import _render_step
from .auradream_caption_report import (
    ACTION_ORDERS, ORDERS as CAPTION_ORDERS, ROW_PLACEMENT_ORDERS,
    caption_action_decision, caption_decision, caption_row_placement_decision,
)
from .auradream_caption_search_evidence import SEARCH_ORDERS, caption_search_decision
from .auradream_viewport_report import rendering_measurements, viewport_decisions
from .csv_template_evidence import csv_template_advice, render_template_geometry
from .replay import _public_steps, _valid_steps
from .suite_adapters import get_adapter


def _episode_steps(root, episode, pair, side, adapter, revision):
    directory = Path(episode["directory"])
    episode_root = (root / directory).resolve()
    folder = (episode_root / adapter.evidence_dir).resolve()
    path = (folder / "policy-trace.json").resolve()
    if (directory.anchor or ".." in directory.parts or not directory.parts or not episode_root.is_relative_to(root)
            or folder.parent != episode_root or path.parent != folder):
        raise ValueError("Expected an episode inside the saved suite directory")
    if revision is not None and episode["fixture_qualified"]:
        envelope = (episode_root / "run.json").resolve()
        if envelope.parent != episode_root:
            raise ValueError("Expected source evidence within the episode directory")
        source = json.loads(envelope.read_bytes()).get("source")
        if not isinstance(source, dict) or source.get("pinned_archive_commit") != revision:
            raise ValueError("Reported application revision disagrees with the qualified fixture")
    task = adapter.scenarios[pair["scenario"]].task
    fixture_check = getattr(task, "fixture_evidence", None) if episode["fixture_qualified"] else None
    expected = episode.get("trace_sha256")
    if expected is None:
        if (episode.get("policy_valid") or episode["verified_success"] is not None or episode["milestones"]
                or any(episode.get(key) is not None for key in ("treatment_reached", "first_read_step", "first_read_looks"))):
            raise ValueError("An evaluated policy needs its recorded trace")
        if episode.get("csv_template_geometry") is not None:
            raise ValueError("CSV geometry requires a saved episode")
        if fixture_check is None:
            return []
    summary_file = (folder / "summary.json").resolve()
    if summary_file.parent != folder:
        raise ValueError("Expected the fixture summary inside the saved suite directory")
    summary = json.loads(summary_file.read_bytes())
    if fixture_check and not fixture_check(summary, episode_root):
        raise ValueError("Saved fixture evidence no longer qualifies this episode")
    if expected is None:
        return []
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Saved policy trace differs from the trace used in the matrix")
    trace = json.loads(raw)
    steps = _public_steps(trace)
    if not _valid_steps(steps) or not steps:
        raise ValueError("Invalid or discontinuous projected trace")
    # Rebuild the author's citations privately. Only labels and verified step
    # numbers from this check are shown alongside the public projections.
    try:
        layout = task.baseline if side == "baseline" else pair["candidate"]
        if (summary["task"] != pair["task"] or summary["layout"] != layout or episode["layout"] != layout
                or pair[side + "_label"] != task.layouts[layout]
                or summary["policy"]["profile"] != pair["profile"]
                or summary["policy"]["scan_strategy"] != pair["scan_strategy"]
                or (pair["comparable"] and summary["rendering"]["name"] != pair["rendering"])):
            raise ValueError("Reported layout or condition disagrees with the saved fixture")
        evaluation = trace["evaluation"]
        if (summary["policy"]["evaluation"] != evaluation
                or type(evaluation["verified_success"]) is not bool
                or episode["verified_success"] is not evaluation["verified_success"]):
            raise ValueError("Reported policy verdict disagrees with the saved evaluation")
        evidence = task.evidence(trace, evaluation, summary)
        fields = ("label", "verified", "steps")
        verified = [tuple(m[key] for key in fields) for m in evidence["milestones"]]
        reported = [tuple(m[key] for key in fields) for m in episode["milestones"]]
        if verified != reported:
            raise ValueError("Reported milestone disagrees with the saved task evidence")
        if json.dumps(evidence.get("routes"), sort_keys=True) != json.dumps(episode.get("routes"), sort_keys=True):
            raise ValueError("Reported recovery routes disagree with the saved task evidence")
        if json.dumps(evidence.get("csv_template_geometry"), sort_keys=True) != json.dumps(
                episode.get("csv_template_geometry"), sort_keys=True):
            raise ValueError("Reported CSV template geometry disagrees with the saved fixture measurements")
        if evaluation["verified_success"] and any(
            not m["verified"] or (m.get("citation_required") and not m["steps"]) for m in evidence["milestones"]
        ):
            raise ValueError("A successful run is missing required milestone evidence")
        for key in ("treatment_reached", "first_read_step", "first_read_looks"):
            if evidence[key] != episode[key]:
                raise ValueError("Reported milestone or reading disagrees with the saved task evidence")
        condition = pair.get("recovery_condition")
        if condition is None:
            if summary.get("recovery_condition") is not None or episode.get("recovery") is not None:
                raise ValueError("Recorded recovery condition is absent from the pair")
        elif episode["fixture_qualified"] or episode.get("recovery") is not None:
            from .recovery_evidence import recovery_evidence
            if episode.get("recovery") != recovery_evidence(condition, task.id, trace, summary):
                raise ValueError("Recovery checkpoint or interruption disagrees with the recorded evidence")
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise ValueError("Could not verify the saved task evaluation and citations") from error
    number = episode["first_read_step"]
    if number is not None:
        if type(number) is not int or not 1 <= number <= len(steps):
            raise ValueError("Unavailable cited projected step")
        looks = sum(step["action"] is not None and step["action"]["type"] == "look"
                    and step["receipt"]["status"] == "applied" for step in steps[:number - 1])
        if looks != episode["first_read_looks"]:
            raise ValueError("Reported look count differs from the accepted actions before first reading")
    return steps


def _condition(pair):
    profiles = {"full": "Full structured", "reference": "Foveated reference", "narrow": "Narrow field"}
    renderings = {"default": "Default text", "enlarged": "125% text"}
    conditions = [renderings.get(pair["rendering"], pair["rendering"]),
                  profiles.get(pair["profile"], pair["profile"]), pair["scan_strategy"].replace("-", " ")]
    if "viewport_observation" in pair["baseline"]:
        conditions.insert(0, pair["title"])
    if pair.get("recovery_condition") is not None:
        conditions.append({"uninterrupted": "Uninterrupted", "interrupted": "Interrupted"}[pair["recovery_condition"]])
    return " · ".join(conditions)


def _step_link(pair_number, side, number, count):
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError("Unavailable cited projected step")
    return f'<a href="#{replay_step_anchor(pair_number, side, number)}">Step {number}</a>'


def replay_step_anchor(pair_number, side, step):
    """Public address of a projected step in the standalone suite replay."""
    if (type(pair_number) is not int or pair_number < 1 or side not in ("baseline", "candidate")
            or type(step) is not int or step < 1):
        raise ValueError("Invalid suite replay step address")
    return f"pair-{pair_number}-{side}-{step}"


def _route_readings(routes, pair_number, side, count):
    rows = []
    for name, label in (("native", "Native control"), ("secondary", "Second control")):
        if name not in routes:
            continue
        route = routes[name]
        first = route["first_read_step"]
        if first is None:
            detail = "No verified reading"
        else:
            link = _step_link(pair_number, side, first, count)
            looks = route["first_read_looks"]
            detail = f'First read at {link} after {looks} paid look{"s" if looks != 1 else ""}'
        activation = route["activation_step"]
        if activation is not None:
            detail += f'. Activated at {_step_link(pair_number, side, activation, count)}'
        rows.append(f'<li><strong>{label}</strong> · {detail}.</li>')
    return '<ul>' + ''.join(rows) + '</ul>'


def _episode(episode, steps, pair_number, side, pair):
    count = len(steps)
    pair_anchor = f"pair-{pair_number}"
    prefix = f"{pair_anchor}-{side}"
    success = episode["verified_success"]
    if success is not None and type(success) is not bool:
        raise ValueError("Expected an independent policy verdict")
    verdict = "Unavailable" if success is None else "Passed" if success else "Missed"
    qualified = episode["fixture_qualified"]
    if type(qualified) is not bool:
        raise ValueError("Expected a fixture qualification")
    side_label = f'{side.capitalize()} · {escape(pair[side + "_label"])}'
    rows = [f'<h3>{side_label}</h3>',
            f'<p>Fixture <strong>{"qualified" if qualified else "unqualified"}</strong>'
            f' · Independent policy verdict <strong>{verdict}</strong></p>']
    opportunity = episode.get("treatment_reached")
    if opportunity is not None and type(opportunity) is not bool:
        raise ValueError("Expected a measured treatment opportunity")
    opportunity_label = {True: "Reached", False: "Episode ended before the placement was available",
                         None: "Unknown"}[opportunity]
    if pair.get("diagnostic_scope"):
        rows.append(f'<p>{escape(pair["diagnostic_scope"])}</p>')
    else:
        rows.append(f'<p>Opportunity to encounter the placement · {opportunity_label}.</p>')
    displacement = episode.get("displacement_css_px")
    routes = episode.get("routes")
    if displacement is not None:
        dx, dy = displacement["x"], displacement["y"]
        if routes and "secondary" in routes:
            rows.append(f'<p>Second control offset from native ({dx:+.1f}, {dy:+.1f}) CSS px.</p>')
        elif routes:
            rows.append('<p>Only the native control was measured.</p>')
        else:
            rows.append(f'<p>Measured target displacement ({dx:+.1f}, {dy:+.1f}) CSS px.</p>')
    if episode.get("viewport_observation") is not None:
        rows.append(rendering_measurements(episode["viewport_observation"]))
    if episode.get("csv_template_geometry") is not None:
        rows.append(render_template_geometry(episode["csv_template_geometry"]))
    first, looks = episode["first_read_step"], episode["first_read_looks"]
    if (first is None) != (looks is None) or (looks is not None and (type(looks) is not int or looks < 0)):
        raise ValueError("Inconsistent evidence for first reading")
    reading = ("No verified reading." if first is None else
               f'{_step_link(pair_number, side, first, count)} · {looks} admitted look{"s" if looks != 1 else ""}.')
    rows.append(f'<p>{escape(pair["target_label"])} · {reading}</p>')
    if routes:
        rows.append(_route_readings(routes, pair_number, side, count))
    milestones = []
    for milestone in episode["milestones"]:
        if type(milestone["verified"]) is not bool:
            raise ValueError("Expected a verified milestone outcome")
        links = " · ".join(_step_link(pair_number, side, number, count) for number in milestone["steps"])
        status = "Verified" if milestone["verified"] else "Unverified"
        milestones.append(f'<li>{escape(milestone["label"])} · {status}' + (f' · {links}' if links else '') + '</li>')
    if milestones:
        rows.append('<ul>' + ''.join(milestones) + '</ul>')
    if count:
        rows.append('<p>Episode start · ' + _step_link(pair_number, side, 1, count) + ' · Episode end · '
                    + _step_link(pair_number, side, count, count) + '</p>')
    else:
        rows.append('<p>Projected steps unavailable.</p>')
    recovery = episode.get("recovery")
    if recovery:
        links = [_step_link(pair_number, side, recovery[key], count) + f' {label}' for key, label in (
            ("checkpoint_step", "recovery checkpoint"), ("modal_step", "interruption shown"),
            ("dismiss_step", "dismissal"), ("resume_step", "recovery search"))
            if recovery[key] is not None]
        if links:
            rows.append('<p>' + ' · '.join(links) + '</p>')
    title = f"{side_label} · {escape(_condition(pair))}"
    timeline = "".join(_render_step(prefix, title, index, steps, pair_anchor) for index in range(count))
    return '<div>' + ''.join(rows) + '</div>', timeline


def _pair_section(root, pair, number, adapter, revision, on_episode):
    anchor = f"pair-{number}"
    condition = _condition(pair)
    baseline, candidate = pair["baseline"], pair["candidate_run"]
    labels = (pair["baseline_label"], pair["candidate_label"])
    current, proposed = (escape(label) for label in labels)
    if pair["comparable"]:
        if (not all(run["fixture_qualified"] and type(run["verified_success"]) is bool for run in (baseline, candidate))
                or pair["reasons"]):
            raise ValueError("A comparable pair needs qualified fixtures and independent verdicts")
        delta = int(candidate["verified_success"]) - int(baseline["verified_success"])
        outcome = {1: "gained", -1: "lost", 0: "unchanged"}[delta]
    else:
        outcome = "inconclusive"
    if outcome != pair["outcome"]:
        raise ValueError("Comparison outcome disagrees with its evidence")
    findings = {
        "gained": f"{proposed} gained a verified completion.",
        "lost": f"Only {current} completed the task.",
        "unchanged": ("Both layouts completed the task." if baseline["verified_success"]
                      else "Neither layout completed the task."),
        "inconclusive": "Inconclusive. This pair cannot support a layout choice.",
    }
    expected_delta = None
    left, right = baseline["first_read_looks"], candidate["first_read_looks"]
    if pair["comparable"] and left is not None and right is not None:
        expected_delta = right - left
    look_delta = pair["observed_look_delta"]
    if look_delta != expected_delta or (look_delta is not None and type(look_delta) is not int):
        raise ValueError("First-reading difference disagrees with its paired observations")
    reading = (f'Paired first-reading difference · {look_delta:+d} looks (candidate minus baseline).'
               if look_delta is not None else 'Paired first-reading difference unavailable.')

    cards, timelines = [], []
    for side, run in (("baseline", baseline), ("candidate", candidate)):
        steps = _episode_steps(root, run, pair, side, adapter, revision)
        card, timeline = _episode(run, steps, number, side, pair)
        if on_episode is not None:
            on_episode(number, side, steps)
        cards.append(card)
        timelines.append(timeline)
    # A fixture can fail with arbitrary private diagnostics. Use only the
    # structured public outcomes in its portable explanation.
    reasons = []
    if not all(run["fixture_qualified"] for run in (baseline, candidate)):
        reasons.append("At least one fixture failed qualification.")
    if not all(run.get("policy_valid") for run in (baseline, candidate)):
        reasons.append("A projected trace or independent verdict could not be verified.")
    if not reasons and pair["reasons"]:
        reasons.append("The starting conditions or evidence checks did not match.")
    reasons = " ".join(reasons)
    control = f'<p>Authoring check · {_control_result(pair)}</p>' if pair["control"] else ''
    return (f'<section id="{anchor}" tabindex="-1"><h2>{escape(pair["title"])}</h2>'
            f'<p>{escape(condition)}</p>{control}<p><strong>{findings[outcome]}</strong> {reasons}</p>'
            f'<p>{reading}</p><div class="layouts">{"".join(cards)}</div>'
            '<a href="#decisions">Back to design decisions</a></section>'), ''.join(timelines)


def _decisions(indexed_pairs, scenario):
    first = indexed_pairs[0][1]
    title = escape(first["title"])
    current, proposed = escape(first["baseline_label"]), escape(first["candidate_label"])
    compare_costs = getattr(scenario, "route_priority", None) == "recovery-then-looks"
    reached = [pair for _, pair in indexed_pairs if pair["comparable"] and all(
        side.get("treatment_reached") is True for side in (pair["baseline"], pair["candidate_run"]))]
    outcomes = {pair["outcome"] for pair in reached}
    scope = "conditions where both policies reached the placement"
    if diagnostic := first.get("diagnostic_scope"):
        advice = escape(diagnostic)
    elif first["task"] == "csv-template":
        advice = csv_template_advice(indexed_pairs)
    elif not outcomes:
        advice = "Placement remains undecided. No qualified pair reached the placement on both layouts."
    elif {"gained", "lost"} <= outcomes:
        advice = f"{current} and {proposed} each preserve a completion the other loses in the {scope}."
    elif "gained" in outcomes:
        advice = f"Prefer {proposed} for verified completion in the {scope}."
    elif "lost" in outcomes:
        advice = f"Keep {current} to preserve verified completion in the {scope}."
    elif all(pair["baseline"]["verified_success"] is False for pair in reached):
        advice = f"Neither layout completed the task in the {scope}. A verified completion is still needed to choose between them."
    elif compare_costs:
        advice = "Compare the paid looks to first reading on the paths where both designs recovered."
    else:
        advice = f"Verified completions give no reason to change placement in the {scope}."
    if not diagnostic and first["task"] != "csv-template" and reached and len(reached) < len(indexed_pairs):
        advice += " The remaining conditions need further evidence."
    links = []
    for number, pair in indexed_pairs:
        unchanged = "Both completed" if pair["baseline"]["verified_success"] else "Neither completed"
        result = {"gained": "Gained completion", "lost": "Lost completion", "unchanged": unchanged,
                  "inconclusive": "Inconclusive"}[pair["outcome"]]
        if pair["comparable"]:
            if compare_costs and all(pair[side]["verified_success"] for side in ("baseline", "candidate_run")):
                before, after = (pair[side]["first_read_looks"] for side in ("baseline", "candidate_run"))
                if before is not None and after is not None:
                    result += f" · First reading took {before} looks with {current} and {after} with {proposed}"
            layouts = ((pair["baseline_label"], pair["baseline"]),
                       (pair["candidate_label"], pair["candidate_run"]))
            missing = [escape(label) for label, run in layouts if run.get("treatment_reached") is False]
            if missing:
                result += " · Ended before the treatment on " + " and ".join(missing)
            elif any(side.get("treatment_reached") is None for side in (pair["baseline"], pair["candidate_run"])):
                result += " · Treatment opportunity unknown"
        links.append(f'<li><a href="#pair-{number}">{escape(_condition(pair))}</a> · {result}</li>')
    condition = first.get("recovery_condition")
    qualifier = f' · {escape(condition)}' if condition else ''
    return (f'<article><h3>{title} · {escape(first["rendering"])} text{qualifier}</h3>'
            f'<p>{escape(first["question"])}</p><p><strong>{advice}</strong></p>'
            f'<p>{current} / {proposed} · {escape(first["priority"])}</p><ul>{"".join(links)}</ul></article>')


def _control_result(pair):
    if type(pair.get("control_expectation_met")) is not bool:
        raise ValueError("Expected the authoring control verdict")
    purpose = {"unchanged": "Unchanged deterministic repeat", "broken": "Expected fixture rejection"}
    return purpose[pair["control"]] + (" verified" if pair["control_expectation_met"] else " unverified")


def _application(matrix, selected=None):
    format_version = matrix.get("kind"), matrix.get("version")
    if type(format_version[1]) is not int:
        raise ValueError("Expected a supported suite matrix version")
    if format_version == ("percept-decklab-suite", 1):
        app, revision = "decklab", matrix.get("pinned_decklab")
    elif format_version == ("percept-suite", 2):
        app, revision = matrix["application"], matrix["application_revision"]
    else:
        raise ValueError("Expected a supported suite matrix with layout pairs")
    if revision is not None or format_version[1] == 2:
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Expected a pinned application revision")
    if selected is not None and selected.id != app:
        raise ValueError("The selected application registration disagrees with the saved matrix")
    return selected or get_adapter(app), revision


def _check_authored_metadata(pair, adapter):
    """Only task-authored public labels and declared conditions enter the HTML."""
    scenario = adapter.scenarios.get(pair["scenario"])
    if scenario is None:
        raise ValueError("Unknown suite scenario for this application")
    task = scenario.task
    expected = dict(task=task.id, title=scenario.title, task_title=task.title, question=task.question,
                    priority=task.priority, target_label=task.target_label, control=scenario.control,
                    baseline_label=task.layouts[task.baseline], candidate=scenario.candidate,
                    candidate_label=task.layouts[scenario.candidate])
    if (any(pair[key] != value for key, value in expected.items())
            or pair.get("diagnostic_scope") != task.diagnostic_scope):
        raise ValueError("Reported task or layout disagrees with its authored definition")
    if (pair["scan_strategy"] not in task.strategies or pair["profile"] not in task.profiles
            or pair["rendering"] not in task.renderings):
        raise ValueError("The reported condition is absent from the task definition")
    if pair.get("recovery_condition") not in (None, "interrupted", "uninterrupted"):
        raise ValueError("Unknown recovery condition")
    if getattr(scenario, "viewport_width", None) is None and any(
        run.get("viewport_observation") is not None for run in (pair["baseline"], pair["candidate_run"])
    ):
        raise ValueError("Viewport measurements require an authored viewport experiment")


def write_report(matrix_path: Path, output_dir: Path, *, on_episode=None, adapter=None) -> Path:
    """Export standalone HTML; optionally pass its verified public steps to a history writer."""
    matrix_path = Path(matrix_path).resolve(strict=True)
    matrix = json.loads(matrix_path.read_bytes())
    adapter, revision = _application(matrix, adapter)
    if not matrix.get("pairs"):
        raise ValueError("Expected a suite matrix with layout pairs")
    if any(type(matrix.get(key)) is not bool for key in ("qualified_suite", "unchanged_inputs")):
        raise ValueError("Expected suite qualification and input stability")
    if not matrix["unchanged_inputs"] and any(pair["comparable"] for pair in matrix["pairs"]):
        raise ValueError("A comparison with changed inputs cannot qualify")
    if matrix["qualified_suite"] and (not matrix["unchanged_inputs"] or not all(
        pair["control_expectation_met"] if pair["control"] else pair["comparable"] for pair in matrix["pairs"]
    )):
        raise ValueError("The suite verdict disagrees with a required comparison or control")
    external = getattr(adapter, "registration", None)
    scenarios = [adapter.scenarios.get(pair["scenario"]) for pair in matrix["pairs"]]
    has_captions = getattr(adapter, "id", None) == "auradream" and any(
        p["task"] in CAPTION_ORDERS or p["task"] in ACTION_ORDERS for p in matrix["pairs"])
    if external or has_captions or any(getattr(scenario, "viewport_width", None) is not None or
                       getattr(scenario, "route_priority", None) or getattr(scenario, "control_for", None)
                       for scenario in scenarios):
        from .history_store import _frozen_run, _verified_episodes
        _verified_episodes(matrix_path.parent, matrix, _frozen_run(matrix_path.parent, matrix), adapter=adapter)
    groups = defaultdict(list)
    viewport_groups = defaultdict(list)
    captions = []
    row_placements = []
    caption_actions = []
    caption_searches = []
    sections, timelines, controls = [], [], []
    for number, pair in enumerate(matrix["pairs"], start=1):
        _check_authored_metadata(pair, adapter)
        # Older exports only required the trace and its summary beside the matrix.
        required_pin = revision if matrix["version"] >= 2 else None
        section, timeline = _pair_section(matrix_path.parent, pair, number, adapter, required_pin, on_episode)
        sections.append(section)
        timelines.append(timeline)
        scenario = adapter.scenarios[pair["scenario"]]
        width = getattr(scenario, "viewport_width", None)
        if pair["control"] is not None:
            controls.append(f'<li><a href="#pair-{number}">{escape(pair["title"])} · '
                            f'{escape(_condition(pair))}</a> · {_control_result(pair)}</li>')
        elif width is not None and not scenario.route_priority:
            viewport_groups[pair["profile"], pair["scan_strategy"]].append((width, number, pair))
        elif has_captions and pair["scenario"] in CAPTION_ORDERS:
            captions.append((number, pair))
        elif has_captions and pair["scenario"] in ROW_PLACEMENT_ORDERS:
            row_placements.append((number, pair))
        elif has_captions and pair["scenario"] in ACTION_ORDERS:
            caption_actions.append((number, pair))
        elif has_captions and pair["scenario"] in SEARCH_ORDERS:
            caption_searches.append((number, pair))
        else:
            groups[pair["scenario"], pair["rendering"], pair.get("recovery_condition")].append((number, pair))
    decisions = ''.join(_decisions(pairs, adapter.scenarios[key[0]]) for key, pairs in groups.items())
    decisions += ''.join(viewport_decisions(pairs) for pairs in viewport_groups.values())
    if captions:
        decisions += caption_decision(captions)
    if row_placements:
        decisions += caption_row_placement_decision(row_placements)
    if caption_actions:
        decisions += caption_action_decision(caption_actions)
    if caption_searches:
        decisions += caption_search_decision(caption_searches)
    if controls:
        decisions += f'<article><h3>Authoring controls</h3><ul>{"".join(controls)}</ul></article>'
    qualified = "passed" if matrix["qualified_suite"] else "incomplete"
    stability = "unchanged" if matrix["unchanged_inputs"] else "changed during execution"
    app_name = escape(adapter.title)
    source = f' · {app_name} <code>{revision[:12]}</code>' if revision else ''
    status = f'<p>Suite checks <strong>{qualified}</strong> · Experiment inputs {stability}{source}.</p>'
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    body = ('<section id="decisions"><h2>Design decisions</h2>' + status + decisions
            + '</section>' + ''.join(sections) + ''.join(timelines))
    page = template.replace("<!-- APPLICATION -->", app_name).replace("<!-- REPORT -->", body, 1)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    output = output_dir / "index.html"
    output.write_text(page, encoding="utf-8")
    return output
