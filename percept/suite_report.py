"""Export a DeckLab suite matrix and its projected steps as a portable decision brief."""

from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path

from .benchmark_report import _render_step
from .decklab import SUITE
from .replay import _public_steps, _valid_steps
from .suite_tasks import TASKS


def _episode_steps(root, episode, pair, side):
    directory = Path(episode["directory"])
    path = (root / directory / SUITE / "policy-trace.json").resolve()
    if directory.is_absolute() or not path.is_relative_to(root):
        raise ValueError("Expected an episode inside the saved suite directory")
    expected = episode.get("trace_sha256")
    if expected is None:
        if episode.get("policy_valid") or episode["verified_success"] is not None:
            raise ValueError("An evaluated policy needs its recorded trace")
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
    summary_file = path.with_name("summary.json").resolve()
    if not summary_file.is_relative_to(root):
        raise ValueError("Expected the fixture summary inside the saved suite directory")
    summary = json.loads(summary_file.read_bytes())
    try:
        task = TASKS[pair["task"]]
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
        if evaluation["verified_success"] and any(
            not m["verified"] or (m.get("citation_required") and not m["steps"]) for m in evidence["milestones"]
        ):
            raise ValueError("A successful run is missing required milestone evidence")
        for key in ("treatment_reached", "first_read_step", "first_read_looks"):
            if evidence[key] != episode[key]:
                raise ValueError("Reported milestone or reading disagrees with the saved task evidence")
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
    return " · ".join((renderings.get(pair["rendering"], pair["rendering"]),
                       profiles.get(pair["profile"], pair["profile"]),
                       pair["scan_strategy"].replace("-", " ")))


def _step_link(prefix, number, count):
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError("Unavailable cited projected step")
    return f'<a href="#{prefix}-{number}">Step {number}</a>'


def _episode(episode, root, pair_anchor, side, pair):
    steps = _episode_steps(root, episode, pair, side)
    count = len(steps)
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
    rows.append(f'<p>Opportunity to encounter the placement · {opportunity_label}.</p>')
    displacement = episode.get("displacement_css_px")
    if displacement is not None:
        dx, dy = displacement["x"], displacement["y"]
        rows.append(f'<p>Measured target displacement ({dx:+.1f}, {dy:+.1f}) CSS px.</p>')
    first, looks = episode["first_read_step"], episode["first_read_looks"]
    if (first is None) != (looks is None) or (looks is not None and (type(looks) is not int or looks < 0)):
        raise ValueError("Inconsistent evidence for first reading")
    reading = ("No verified reading." if first is None else
               f'{_step_link(prefix, first, count)} · {looks} admitted look{"s" if looks != 1 else ""}.')
    rows.append(f'<p>{escape(pair["target_label"])} · {reading}</p>')
    milestones = []
    for milestone in episode["milestones"]:
        if type(milestone["verified"]) is not bool:
            raise ValueError("Expected a verified milestone outcome")
        links = " · ".join(_step_link(prefix, number, count) for number in milestone["steps"])
        status = "Verified" if milestone["verified"] else "Unverified"
        milestones.append(f'<li>{escape(milestone["label"])} · {status}' + (f' · {links}' if links else '') + '</li>')
    if milestones:
        rows.append('<ul>' + ''.join(milestones) + '</ul>')
    if count:
        rows.append('<p>Episode start · ' + _step_link(prefix, 1, count) + ' · Episode end · '
                    + _step_link(prefix, count, count) + '</p>')
    else:
        rows.append('<p>Projected steps unavailable.</p>')
    title = f"{side_label} · {escape(_condition(pair))}"
    timeline = "".join(_render_step(prefix, title, index, steps, pair_anchor) for index in range(count))
    return '<div>' + ''.join(rows) + '</div>', timeline


def _pair_section(root, pair, number):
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
        card, timeline = _episode(run, root, anchor, side, pair)
        cards.append(card)
        timelines.append(timeline)
    reasons = ' '.join(escape(reason) for reason in pair["reasons"])
    control = f'<p>Authoring check · {_control_result(pair)}</p>' if pair["control"] else ''
    return (f'<section id="{anchor}" tabindex="-1"><h2>{escape(pair["title"])}</h2>'
            f'<p>{escape(condition)}</p>{control}<p><strong>{findings[outcome]}</strong> {reasons}</p>'
            f'<p>{reading}</p><div class="layouts">{"".join(cards)}</div>'
            '<a href="#decisions">Back to design decisions</a></section>'), ''.join(timelines)


def _decisions(indexed_pairs):
    first = indexed_pairs[0][1]
    title = escape(first["title"])
    current, proposed = escape(first["baseline_label"]), escape(first["candidate_label"])
    reached = [pair for _, pair in indexed_pairs if pair["comparable"] and all(
        side.get("treatment_reached") is True for side in (pair["baseline"], pair["candidate_run"]))]
    outcomes = {pair["outcome"] for pair in reached}
    scope = "conditions where both policies reached the placement"
    if not outcomes:
        advice = "Placement remains undecided. No qualified pair reached the placement on both layouts."
    elif {"gained", "lost"} <= outcomes:
        advice = f"{current} and {proposed} each preserve a completion the other loses in the {scope}."
    elif "gained" in outcomes:
        advice = f"Prefer {proposed} for verified completion in the {scope}."
    elif "lost" in outcomes:
        advice = f"Keep {current} to preserve verified completion in the {scope}."
    elif all(pair["baseline"]["verified_success"] is False for pair in reached):
        advice = f"Neither layout completed the task in the {scope}. A verified completion is still needed to choose between them."
    else:
        advice = f"Verified completions give no reason to change placement in the {scope}."
    if reached and len(reached) < len(indexed_pairs):
        advice += " The remaining conditions need further evidence."
    links = []
    for number, pair in indexed_pairs:
        unchanged = "Both completed" if pair["baseline"]["verified_success"] else "Neither completed"
        result = {"gained": "Gained completion", "lost": "Lost completion", "unchanged": unchanged,
                  "inconclusive": "Inconclusive"}[pair["outcome"]]
        if pair["comparable"]:
            layouts = ((pair["baseline_label"], pair["baseline"]),
                       (pair["candidate_label"], pair["candidate_run"]))
            missing = [escape(label) for label, run in layouts if run.get("treatment_reached") is False]
            if missing:
                result += " · Ended before the treatment on " + " and ".join(missing)
            elif any(side.get("treatment_reached") is None for side in (pair["baseline"], pair["candidate_run"])):
                result += " · Treatment opportunity unknown"
        links.append(f'<li><a href="#pair-{number}">{escape(_condition(pair))}</a> · {result}</li>')
    return (f'<article><h3>{title} · {escape(first["rendering"])} text</h3>'
            f'<p>{escape(first["question"])}</p><p><strong>{advice}</strong></p>'
            f'<p>{current} / {proposed} · {escape(first["priority"])}</p><ul>{"".join(links)}</ul></article>')


def _control_result(pair):
    if type(pair.get("control_expectation_met")) is not bool:
        raise ValueError("Expected the authoring control verdict")
    purpose = {"unchanged": "Unchanged deterministic repeat", "broken": "Expected fixture rejection"}
    return purpose[pair["control"]] + (" verified" if pair["control_expectation_met"] else " unverified")


def write_report(matrix_path: Path, output_dir: Path) -> Path:
    """Write one standalone, script-free index.html to a fresh output directory."""
    matrix_path = Path(matrix_path).resolve(strict=True)
    matrix = json.loads(matrix_path.read_bytes())
    if matrix.get("kind") != "percept-decklab-suite" or matrix.get("version") != 1 or not matrix.get("pairs"):
        raise ValueError("Expected a version 1 DeckLab suite matrix with layout pairs")
    if any(type(matrix.get(key)) is not bool for key in ("qualified_suite", "unchanged_inputs")):
        raise ValueError("Expected suite qualification and input stability")
    if not matrix["unchanged_inputs"] and any(pair["comparable"] for pair in matrix["pairs"]):
        raise ValueError("A comparison with changed inputs cannot qualify")
    if matrix["qualified_suite"] and (not matrix["unchanged_inputs"] or not all(
        pair["control_expectation_met"] if pair["control"] else pair["comparable"] for pair in matrix["pairs"]
    )):
        raise ValueError("The suite verdict disagrees with a required comparison or control")
    groups = defaultdict(list)
    sections, timelines, controls = [], [], []
    for number, pair in enumerate(matrix["pairs"], start=1):
        section, timeline = _pair_section(matrix_path.parent, pair, number)
        sections.append(section)
        timelines.append(timeline)
        if pair["control"] is None:
            groups[pair["task"], pair["candidate"], pair["rendering"]].append((number, pair))
        else:
            controls.append(f'<li><a href="#pair-{number}">{escape(pair["title"])} · '
                            f'{escape(_condition(pair))}</a> · {_control_result(pair)}</li>')
    decisions = ''.join(_decisions(pairs) for pairs in groups.values())
    if controls:
        decisions += f'<article><h3>Authoring controls</h3><ul>{"".join(controls)}</ul></article>'
    qualified = "passed" if matrix["qualified_suite"] else "incomplete"
    stability = "unchanged" if matrix["unchanged_inputs"] else "changed during execution"
    revision = matrix.get("pinned_decklab")
    source = f' · DeckLab <code>{escape(revision[:12])}</code>' if revision else ''
    status = f'<p>Suite checks <strong>{qualified}</strong> · Experiment inputs {stability}{source}.</p>'
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    page = template.replace("<!-- REPORT -->", '<section id="decisions"><h2>Design decisions</h2>' + status + decisions
                            + '</section>' + ''.join(sections) + ''.join(timelines), 1)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    output = output_dir / "index.html"
    output.write_text(page, encoding="utf-8")
    return output
