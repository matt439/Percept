"""Publish frozen predictions and projected-step replays for two DeckLab design choices."""
from collections import defaultdict
from hashlib import sha256
from html import escape
from itertools import product
import json
from math import isfinite
from pathlib import Path

from .benchmark_report import _render_step
from .suite_adapters import get_adapter
from .suite_report import _episode_steps, _step_link


_CASES = {"baseline": "Original search conditions", "fixation": "Changed starting fixation",
          "paraphrase": "Paraphrased task", "distractor": "Additional distractor"}
_STRATEGIES = {"coverage": "Outward search", "top-to-bottom": "Top-to-bottom search",
               "cue-following": "Cue-following search"}
_TASKS = {
    "marwyn": ("raised-undo", "Original editor restored", "Undo recovery"),
    "commander-entry": ("commander-entry", "Marwyn selected", "Commander selection"),
}
_SIDES = (("baseline", "baseline"), ("candidate", "candidate_run"))


def _check_plan(plans, pairs, adapter):
    keys = set()
    if len(plans) != len(pairs):
        raise ValueError("The experiment omits a frozen layout pair")
    for plan, pair in zip(plans, pairs):
        task, case, strategy = key = (plan["task"], plan["case"], plan["strategy"])
        if (key in keys or task not in _TASKS or case not in _CASES or strategy not in _STRATEGIES
                or key != (pair["task"], pair["case"], pair["scan_strategy"])):
            raise ValueError("Reported task, condition or search differs from the frozen plan")
        keys.add(key)
        scenario = adapter.scenarios[_TASKS[task][0]]
        layouts = [scenario.task.baseline, scenario.candidate]
        if (plan["endpoint"] != _TASKS[task][1] or plan["scenario"] != scenario.id
                or pair["scenario"] != scenario.id or plan["layouts"] != layouts
                or pair["candidate"] != scenario.candidate or pair["profile"] != "reference"
                or pair["rendering"] != "default"):
            raise ValueError("Expected the frozen reference comparison at default text size")
        fixation = plan["fixation"]
        if (not isinstance(plan["prompt"], str) or not plan["prompt"].strip()
                or not isinstance(fixation, dict) or set(fixation) != {"x", "y"}
                or any(type(n) not in (int, float) or not isfinite(n) for n in fixation.values())):
            raise ValueError("Expected a frozen task and numeric fixation in viewport CSS pixels")
        for values in (plan["prediction"], pair["prediction"]):
            if not isinstance(values, list) or len(values) != 2 or any(type(v) is not bool for v in values):
                raise ValueError("Expected one frozen outcome prediction per layout")
        if pair["prediction"] != plan["prediction"]:
            raise ValueError("A prediction differs from the one frozen before execution")
    if keys != set(product(_TASKS, _CASES, _STRATEGIES)):
        raise ValueError("The experiment omits a required task, condition or search")


def _endpoint(row, label):
    if not row["policy_valid"]:
        return None
    hits = [m for m in row["milestones"] if m["label"] == label]
    if len(hits) != 1 or type(hits[0]["verified"]) is not bool:
        raise ValueError("The task lacks its independent outcome")
    if hits[0]["verified"] and not hits[0]["steps"]:
        raise ValueError("A verified task outcome lacks its projected citation")
    return hits[0]["verified"]


def _observed(values, labels):
    if None in values:
        return "Outcome unavailable"
    if values == [True, True]:
        return "Both layouts"
    if values == [False, False]:
        return "Neither layout"
    return labels[0 if values[0] else 1] + " only"


def _decision(pair, outcomes, labels):
    if not pair["comparable"] or None in outcomes:
        return "The comparison is inconclusive because the fixture or policy evidence is incomplete."
    rows = [pair[name] for _, name in _SIDES]
    if any(row["treatment_reached"] is not True for row in rows):
        return "At least one episode ended before the placement was available. Its effect remains open here."
    if outcomes == [False, False]:
        return "Both policies reached the changed screen and missed the required outcome."
    if outcomes == [True, True]:
        return "Either layout preserves this outcome for this search."
    return f"Keep {labels[0] if outcomes[0] else labels[1]} to preserve the required outcome for this search."


def _stability_summary(pairs):
    """Compare the two measured layout outcomes under each single change to the same search at baseline."""
    outcomes = []
    controls = {}
    for i, pair in enumerate(pairs, 1):
        endpoint = _TASKS[pair["task"]][1]
        measured = [_endpoint(pair[side], endpoint) for _, side in _SIDES]
        value = measured if pair["comparable"] and None not in measured else None
        outcomes.append(value)
        if pair["case"] == "baseline" and value is not None:
            controls[pair["task"], pair["scan_strategy"]] = i, value

    tested = repeated = forecast_tests = matched = held_back = 0
    differences = []
    for i, (pair, observed) in enumerate(zip(pairs, outcomes), 1):
        if pair["case"] == "baseline":
            continue
        held_back += 1
        if observed is None:
            continue
        forecast_tests += 1
        matched += observed == pair["prediction"]
        control = controls.get((pair["task"], pair["scan_strategy"]))
        if control is None:
            continue
        baseline, original = control
        tested += 1
        if observed == original:
            repeated += 1
            continue
        labels = [pair["baseline_label"], pair["candidate_label"]]
        title = " · ".join((_TASKS[pair["task"]][2], _STRATEGIES[pair["scan_strategy"]], _CASES[pair["case"]]))
        differences.append(f'<li>{title} · <a href="#pair-{baseline}">Original conditions</a> '
                           f'({escape(_observed(original, labels))}) · <a href="#pair-{i}">Held-back conditions</a> '
                           f'({escape(_observed(observed, labels))}).</li>')
    result = ([f"{repeated} of {tested} held-back pairs reproduced the observed outcomes of their baseline search. "
               "This counts repeated misses on both layouts."] if tested else
              ["No held-back pair had a qualified baseline and outcome for comparison."])
    if tested < held_back:
        result.append(f"Baseline comparison unavailable for {held_back - tested} of {held_back} held-back pairs.")
    if forecast_tests:
        result.append(f"{matched} of {forecast_tests} qualified held-back pairs matched their frozen prediction.")
    if forecast_tests < held_back:
        result.append(f"Prediction comparison unavailable for {held_back - forecast_tests} of {held_back} held-back pairs.")
    changes = '<ul>' + ''.join(differences) + '</ul>' if differences else ''
    return '<p>' + ' '.join(result) + '</p>' + changes


def _search_links(root, evidence_dir, row, plan, steps, link):
    if not row["policy_valid"]:
        return ""
    if row["prompt"] is None and row["fixture_qualified"] is False:
        return "<p>The fixture could not confirm the declared search condition.</p>"
    evidence = root / row["directory"] / evidence_dir
    trace = json.loads((evidence / "policy-trace.json").read_bytes())
    witness = json.loads((evidence / "summary.json").read_bytes())["search_condition"]
    search = trace["search"]
    if (witness["case"] != plan["case"] or witness["distractor_qualified"] is not True
            or search["prompt"] != plan["prompt"] or search["strategy"] != plan["strategy"]
            or search["initial_fixation"] != steps[0]["view"]["fixation_css_px"]
            or row["search_decisions"] != search["decisions"] or row["prompt"] != search["prompt"]
            or row["fixation"] != search["initial_fixation"] or row["fixation"] != plan["fixation"]):
        raise ValueError("The recorded search differs from the frozen task or projected steps")
    allowed = {
        "coverage": {"outward coverage"},
        "top-to-bottom": {"outward coverage", "top-to-bottom sweep"},
        "cue-following": {"follow visible control cue", "sweep after unproductive cue", "sweep for a cue"},
    }[plan["strategy"]]
    admitted = [i for i, step in enumerate(steps, 1) if (step["action"] or {}).get("type") == "look"
                and step["receipt"]["status"] == "applied"]
    if [decision["step"] for decision in search["decisions"]] != admitted:
        raise ValueError("Each search decision must identify its admitted look in order")
    seen = {}
    previous = None
    for decision in search["decisions"]:
        index, reason = decision["step"], decision["reason"]
        if type(index) is not int or reason not in allowed:
            raise ValueError("Unexpected reason for an admitted look under the frozen search")
        if reason == "sweep after unproductive cue" and previous != "follow visible control cue":
            raise ValueError("A fallback sweep needs a preceding cue-following look")
        seen.setdefault(reason, index)
        previous = reason
    return "".join(f"<p>{reason.capitalize()} · {link(index)}</p>" for reason, index in seen.items())


def _episode(root, number, side, row, plan, pair, adapter):
    expected = "/".join((plan["task"], plan["case"], plan["strategy"], row["layout"]))
    if row["directory"] != expected:
        raise ValueError("The episode directory belongs to a different frozen condition")
    steps = _episode_steps(root, row, pair, side, adapter, adapter.pin)
    def link(step):
        return _step_link(number, side, step, len(steps))

    label = pair[side + "_label"]
    title = " · ".join([_TASKS[plan["task"]][2], _CASES[plan["case"]], _STRATEGIES[plan["strategy"]], label])
    anchor = f"pair-{number}"
    fixture = "qualified" if row["fixture_qualified"] else "unqualified"
    verdict = {True: "passed", False: "missed", None: "unavailable"}[row["verified_success"]]
    card = [f"<div><h3>{escape(label)}</h3><p>Fixture <strong>{fixture}</strong> · "
            f"Independent whole-task verdict <strong>{verdict}</strong>.</p>"]
    milestones = [m for m in row["milestones"] if m["verified"] and m["steps"]]
    if milestones:
        items = [f'<li>{escape(m["label"])} · {" · ".join(link(n) for n in m["steps"])}</li>' for m in milestones]
        card.append(f'<ul>{"".join(items)}</ul>')
    if row["treatment_reached"] is False:
        card.append("<p>The episode ended before the policy reached the changed screen.</p>")
    if row["first_read_step"] is not None:
        card.append(f'<p>First target reading after {row["first_read_looks"]} admitted looks '
                    f'· {link(row["first_read_step"])}</p>')
    elif row["policy_valid"]:
        card.append("<p>No target reading was verified.</p>")
    card.append(_search_links(root, adapter.evidence_dir, row, plan, steps, link))
    if steps:
        card.append(f"<p>Episode end · {link(len(steps))}</p>")
    card.append("</div>")
    timeline = "".join(_render_step(f"{anchor}-{side}", escape(title), i, steps, anchor) for i in range(len(steps)))
    return "".join(card), timeline


def build_report(output_root, destination):
    """Recheck the frozen plan and its episode citations before writing one portable HTML file."""
    from .heldback_search import check_saved_controls

    root = Path(output_root).resolve(strict=True)
    frozen = (root / "freeze.json").read_bytes()
    experiment = json.loads((root / "experiment.json").read_bytes())
    digest = sha256(frozen).hexdigest()
    if experiment["freeze_sha256"] != digest:
        raise ValueError("The frozen experiment differs from the recorded input")
    declaration = json.loads(frozen)
    plans, pairs = declaration["pairs"], experiment["pairs"]
    adapter = get_adapter("decklab")
    if (declaration["application_revision"] != adapter.pin or experiment["application_revision"] != adapter.pin
            or any(type(experiment[key]) is not bool for key in ("qualified", "unchanged_inputs"))
            or (not experiment["unchanged_inputs"] and any(pair["comparable"] for pair in pairs))
            or experiment["qualified"] != (experiment["unchanged_inputs"] and all(p["comparable"] for p in pairs))):
        raise ValueError("The experiment qualification disagrees with its pinned source, inputs or paired fixtures")
    _check_plan(plans, pairs, adapter)
    check_saved_controls(root, declaration, pairs)
    sections, timelines, summaries = [], [], defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for number, (plan, pair) in enumerate(zip(plans, pairs), 1):
        task = plan["task"]
        _, endpoint, task_name = _TASKS[task]
        case, strategy = _CASES[plan["case"]], _STRATEGIES[plan["strategy"]]
        rows = [pair[name] for _, name in _SIDES]
        labels = [adapter.scenarios[plan["scenario"]].task.layouts[key] for key in plan["layouts"]]
        if ([pair["baseline_label"], pair["candidate_label"]] != labels
                or [row["layout"] for row in rows] != plan["layouts"]):
            raise ValueError("Episode labels differ from the frozen layouts")
        if type(pair["comparable"]) is not bool or (pair["comparable"] and
                (pair["reasons"] or any(not row["fixture_qualified"] or not row["policy_valid"] for row in rows)
                 or rows[0]["start_sha256"] is None or rows[0]["start_sha256"] != rows[1]["start_sha256"])):
            raise ValueError("A qualified comparison needs matching qualified episodes")
        observed = [_endpoint(row, endpoint) for row in rows]
        forecast = _observed(plan["prediction"], labels)
        outcome = _observed(observed, labels)
        agreement = ("Inconclusive" if not pair["comparable"] or None in observed else
                     "Prediction matched" if observed == plan["prediction"] else "Prediction missed")
        advice = _decision(pair, observed, labels)
        counts = [row["first_read_looks"] for row in rows]
        delta = counts[1] - counts[0] if pair["comparable"] and None not in counts else None
        if delta != pair["observed_look_delta"]:
            raise ValueError("Paired reading difference disagrees with the observed first readings")
        difference = ("Paired first-reading difference unavailable." if delta is None else
                      f"Candidate minus native at first target reading · {delta:+d} looks.")
        cards = []
        for (side, _), row in zip(_SIDES, rows):
            card, timeline = _episode(root, number, side, row, plan, pair, adapter)
            cards.append(card)
            timelines.append(timeline)
        fixation = plan["fixation"]
        sections.append(f'<section id="pair-{number}"><h2>{task_name} · {case}</h2><p>{strategy} · '
                        f'Initial fixation ({fixation["x"]}, {fixation["y"]}) CSS px.</p>'
                        f'<p>Task given to the policy · {escape(plan["prompt"])}</p>'
                        f'<p><strong>{escape(agreement)}</strong> · Predicted {escape(forecast)}. '
                        f'Observed {escape(outcome)}.</p><p>{escape(advice)} {difference}</p>'
                        f'<div class="layouts">{"".join(cards)}</div><a href="#decisions">Back to findings</a></section>')
        summaries[task][strategy][advice].append(f'<a href="#pair-{number}">{case}</a> ({agreement.lower()})')
    groups = []
    for task, searches in summaries.items():
        entries = []
        for strategy, choices in searches.items():
            choices_html = "".join(f'<li>{escape(advice)} {" · ".join(conditions)}</li>'
                                   for advice, conditions in choices.items())
            entries.append(f'<h4>{strategy}</h4><ul>{choices_html}</ul>')
        groups.append(f'<article><h3>{_TASKS[task][2]}</h3><p>Required outcome · {_TASKS[task][1]}.</p>'
                      f'{"".join(entries)}</article>')
    qualified = sum(pair["comparable"] for pair in pairs)
    stability = "unchanged" if experiment["unchanged_inputs"] else "changed during measurement"
    intro = ('<section id="decisions"><h2>Which placements survived a different search?</h2>'
             '<p>Each pair uses the reference profile at default text size in two fresh DeckLab fixtures. '
             'The original conditions and each single change use the same frozen search policies. '
             'The outcome records whether the original editor was restored or Marwyn was selected.</p>'
             f'<p>{qualified} of {len(pairs)} pairs qualified · Frozen inputs {stability} · '
             f'DeckLab revision <code>{adapter.pin[:12]}</code> · Frozen plan SHA-256 <code>{digest}</code>.</p>'
             f'{_stability_summary(pairs)}{"".join(groups)}</section>')
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    page = template.replace("<!-- APPLICATION -->", "Held-back search").replace(
        "<!-- REPORT -->", intro + "".join(sections) + "".join(timelines), 1)
    output = Path(destination)
    output.mkdir(parents=True, exist_ok=False)
    path = output / "index.html"
    path.write_text(page, encoding="utf-8")
    return path
