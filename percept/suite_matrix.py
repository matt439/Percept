"""Run fresh fixture pairs and qualify DeckLab suite comparisons."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
import re
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SUITE
from .demo import BASELINE, NARROW, load_persona
from .matrix import measured_box, shifted
from .replay import _valid_steps


def input_hashes():
    files = {ROOT / "percept" / name for name in (
        "core.py", "demo.py", "browser_policy.py", "decklab_worker.cjs", "decklab.py",
        "matrix.py", "undo_evidence.py", "replay.py", "external_policy.py", "llm_policy.py",
        "suite_tasks.py", "suite_evidence.py", "suite_matrix.py",
    )}
    for pattern in ("percept/*_treatment.cjs", "contracts/*.schema.json", "contracts/personas/*.json"):
        files.update(ROOT.glob(pattern))
    return {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in sorted(files)}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _positive(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def _recorded_start(scene, scope):
    return (scene["scope"] == scope and isinstance(scene["controls"], list) and bool(scene["controls"])
            and all(measured_box(control["bounds"]) and type(control["disabled"]) is bool
                    for control in scene["controls"])
            and isinstance(scene["text"], list) and bool(scene["text"])
            and all(_positive(line["font_css_px"]) and isinstance(line["words"], list) and line["words"]
                    and all(isinstance(word["text"], str) and word["text"] and measured_box(word["box"])
                            for word in line["words"]) for line in scene["text"]))


def _rendering_settings(proof, name, start):
    """Check actual browser measurements; label positions may differ by placement."""
    scale = {"default": 1, "enlarged": 1.25}[name]
    if (proof["qualified"] is not True or proof["name"] != name
            or not _positive(proof["scale"]) or proof["scale"] != scale):
        raise ValueError("Unverified rendering")
    before, after = proof["default"], proof["actual"]
    viewport = {key: start[key] for key in ("width", "height", "dpr")}
    if (not all(map(_positive, viewport.values()))
            or before["viewport"] != viewport or after["viewport"] != viewport
            or not _positive(before["root_font_css_px"]) or not _positive(after["root_font_css_px"])
            or not isclose(after["root_font_css_px"], before["root_font_css_px"] * scale, abs_tol=.05)
            or not before["labels"] or before["labels"].keys() != after["labels"].keys()):
        raise ValueError("Missing rendering measurements")
    fonts = {}
    for key, label in before["labels"].items():
        original, actual = label["font_css_px"], after["labels"][key]["font_css_px"]
        if not (_positive(original) and _positive(actual) and isclose(actual, original * scale, abs_tol=.05)):
            raise ValueError("Unverified label size")
        fonts[key] = (original, actual)
    return dict(name=name, scale=scale, viewport=viewport, root_font_css_px=after["root_font_css_px"], fonts=fonts)


def _fixture_intact(envelope, case, directory, spec):
    source, cleanup = envelope["source"], envelope["cleanup"]
    image = any(p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for p in directory.rglob("*") if p.is_file())
    milestones = case["milestones"]
    required = {"no_persistent_write_requested": True, **spec.task.fixture_checks}
    return (envelope["completed"] is True and case["completed"] is True and envelope["interrupted"] is False
            and source["pinned_archive_commit"] == PIN and bool(re.fullmatch("[0-9a-f]{64}", source["digest"]))
            and envelope["source_changed_during_run"] is False
            and all(cleanup[key] is True for key in ("complete", "browsers_closed", "fixture_temporary_data_removed"))
            and all(case["cleanup"][key] is True for key in ("browser_closed", "contexts_closed", "controls_restored"))
            and all(type(milestones.get(key)) is type(value) and milestones[key] == value
                    for key, value in required.items()) and not image)


def _treatment(case, layout, native):
    proof = case["treatment"]
    before, after = (measured_box(proof.get(key)) for key in ("before", "after"))
    if before is None or after is None or proof.get("layout") != layout:
        raise ValueError("Missing placement measurements")
    dx, dy = after.x - before.x, after.y - before.y
    stationary = shifted(before, after, 0)
    geometry_matches = stationary if layout == native else max(abs(dx), abs(dy)) >= 1
    return dict(original_box=vars(before), displacement_css_px=dict(x=dx, y=dy),
                treatment_verified=proof.get("qualified") is True and geometry_matches,
                expected_treatment_missing=(layout != native and stationary and proof.get("qualified") is False
                                            and proof.get("reason") == "requested-placement-absent"))


def _policy_evidence(case, trace, spec):
    policy = case["policy"]
    evaluation, steps = trace["evaluation"], trace["trace"]
    persona = NARROW if spec.profile == "narrow" else BASELINE
    if (policy["profile"] != spec.profile or policy["scan_strategy"] != spec.scan_strategy
            or trace["profile"] != persona or trace["full_view"] is not (spec.profile == "full")
            or type(trace["seed"]) is not int or trace["seed"] != 0
            or "external" in trace or not steps or not _valid_steps(steps)
            or any(step["action"]["type"] not in spec.task.actions for step in steps
                   if step["receipt"]["status"] == "applied")
            or evaluation != policy["evaluation"] or trace["metrics"] != policy["metrics"]
            or type(evaluation["verified_success"]) is not bool
            or any(type(evaluation[key]) is not bool for key in spec.task.completion_checks)
            or (evaluation["verified_success"] and not all(evaluation[key] for key in spec.task.completion_checks))):
        raise ValueError("Invalid policy trace or evaluator verdict")
    start = steps[0]["view"]
    budget = load_persona(persona)["run_budget"]
    if (start["budgets"]["actions_remaining"] != budget["max_actions"]
            or start["budgets"]["looks_remaining"] != budget["max_looks"]):
        raise ValueError("Unused budget differs from persona")
    evidence = spec.task.evidence(trace, evaluation, case)
    if evaluation["verified_success"]:
        final = steps[-1]
        if (final["action"].get("type") != "stop" or final["action"].get("report_status") != "complete"
                or final["receipt"]["status"] != "applied" or evidence["first_read_step"] is None
                or not all(m["verified"] and (m["steps"] or not m["citation_required"])
                           for m in evidence["milestones"])):
            raise ValueError("Completion has no supporting trace")
    return dict(**evidence,
                policy_valid=True, verified_success=evaluation["verified_success"],
                projected_trace_sha256=_digest(steps), evaluation_sha256=_digest(evaluation),
                seed=trace["seed"], budgets=start["budgets"], looks=trace["metrics"]["looks"])


_UNREADABLE = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)


def read_episode(directory, relative, spec, layout, code):
    row = dict(directory=relative, layout=layout, returncode=code, fixture_qualified=False,
               fixture_intact=False, treatment_verified=False, expected_treatment_missing=False,
               displacement_css_px=None, original_box=None, start_sha256=None, policy_valid=False,
               verified_success=None, treatment_reached=None, milestones=[], first_read_step=None,
               first_read_looks=None, trace_sha256=None, evidence_errors=[])
    evidence = directory / SUITE
    try:
        envelope, case = _read(directory / "run.json"), _read(evidence / "summary.json")
        if case["task"] != spec.task.id or case["layout"] != layout:
            raise ValueError("Unexpected episode identity")
    except _UNREADABLE:
        row["evidence_errors"].append("Missing or mismatched fixture summary.")
        return row
    try:
        raw_trace = (evidence / "policy-trace.json").read_bytes()
        trace = json.loads(raw_trace)
        row.update(_policy_evidence(case, trace, spec), trace_sha256=sha256(raw_trace).hexdigest())
    except _UNREADABLE:
        row["evidence_errors"].append("Missing or contradictory projected trace and policy verdict.")
    issue = "Incomplete fixture source, workflow checks or cleanup."
    try:
        row["fixture_intact"] = _fixture_intact(envelope, case, directory, spec)
        if not row["fixture_intact"]:
            row["evidence_errors"].append(issue)
        issue = "Missing or invalid placement measurements."
        row.update(_treatment(case, layout, spec.task.baseline))
        issue = "Missing or incomplete pre-treatment browser capture."
        start = _read(evidence / "suite-start.json")
        if not _recorded_start(start, spec.task.start_scope):
            raise ValueError("Incomplete capture")
        issue = "Missing browser version or rendering measurements."
        rendering = _rendering_settings(case["rendering"], spec.rendering, start)
        if not all(isinstance(case[key], str) and case[key].strip()
                   for key in ("browser_version", "playwright_core_version")):
            raise ValueError("Missing browser toolchain")
        row["fixture_qualified"] = code == 0 and row["fixture_intact"] and row["treatment_verified"]
        if row["policy_valid"]:
            initial = trace["trace"][0]["view"]
            if initial["viewport_css_px"] == {key: start[key] for key in ("width", "height")}:
                row["start_sha256"] = _digest(dict(capture=start, fixture=case.get("fixture"), initial_view=initial,
                                                   seed=trace["seed"], rendering=rendering, browser=case["browser_version"],
                                                   playwright=case["playwright_core_version"],
                                                   source=envelope["source"]["digest"]))
    except _UNREADABLE:
        row["evidence_errors"].append(issue)
    return row


def compare(spec, baseline, candidate, stable):
    task = spec.task
    reasons = []
    if not stable:
        reasons.append("Experiment inputs changed during the run.")
    if not (baseline["fixture_intact"] and candidate["fixture_intact"]):
        reasons.append("Fixture completion, pinned source or cleanup could not be verified.")
    if not (baseline["policy_valid"] and candidate["policy_valid"]):
        reasons.append("The policy trace or independent evaluation could not be verified.")
    if baseline["start_sha256"] is None or baseline["start_sha256"] != candidate["start_sha256"]:
        reasons.append("Starting state, policy settings, rendering or toolchain could not be matched.")
    original_match = shifted(measured_box(baseline["original_box"]), measured_box(candidate["original_box"]), 0)
    if not original_match:
        reasons.append("The pre-treatment target geometry did not match.")
    matched = not reasons
    if not (baseline["fixture_qualified"] and candidate["fixture_qualified"]):
        reasons.append("The requested placement did not qualify in both fixtures.")
    for side, row in (("Baseline", baseline), ("Candidate", candidate)):
        reasons.extend(f"{side}: {issue}" for issue in row["evidence_errors"])
    control_met = None
    if spec.control == "broken":
        control_met = (matched and baseline["fixture_qualified"] and not candidate["fixture_qualified"]
                       and candidate["returncode"] == 1 and candidate["expected_treatment_missing"])
        if not control_met:
            reasons.append("The deliberate placement omission could not be confirmed.")
    if spec.control == "unchanged":
        control_met = not reasons and all(baseline[key] == candidate[key] for key in (
            "projected_trace_sha256", "evaluation_sha256", "displacement_css_px",
        ))
        if not control_met:
            reasons.append("The unchanged control did not reproduce its geometry, trace and verdict.")
    comparable = not reasons and spec.control != "broken"
    outcome, delta = "inconclusive", None
    if comparable:
        was, now = baseline["verified_success"], candidate["verified_success"]
        outcome = "unchanged" if was == now else "gained" if now else "lost"
        counts = baseline["first_read_looks"], candidate["first_read_looks"]
        if None not in counts:
            delta = counts[1] - counts[0]
    return dict(scenario=spec.scenario.id, title=spec.scenario.title, task=task.id, task_title=task.title,
                question=task.question, priority=task.priority, target_label=task.target_label,
                baseline_label=task.layouts[task.baseline], candidate_label=task.layouts[spec.candidate],
                candidate=spec.candidate, profile=spec.profile, scan_strategy=spec.scan_strategy,
                rendering=spec.rendering, control=spec.control, control_expectation_met=control_met,
                baseline=baseline, candidate_run=candidate, comparable=comparable,
                outcome=outcome, observed_look_delta=delta, reasons=reasons)


def run_suite(output, decklab, cases, *, fixture_python=sys.executable, browser=None, jobs=1):
    output, decklab = Path(output).absolute(), Path(decklab).resolve()
    cases = tuple(cases)
    if not cases or type(jobs) is not int or jobs < 1:
        raise ValueError("Select at least one comparison and a positive number of jobs")
    if decklab in (output.resolve(), *output.resolve().parents) or any(
        path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (output, *output.parents)
    ):
        raise ValueError("Choose a new evidence directory outside DeckLab without directory links")
    inputs = input_hashes()
    output.mkdir(exist_ok=False, parents=True)
    plan = [dict(scenario=c.scenario.id, task=c.task.id, baseline=c.task.baseline, candidate=c.candidate,
                 profile=c.profile, scan_strategy=c.scan_strategy, rendering=c.rendering, control=c.control)
            for c in cases]
    save(output / "frozen-inputs.json", dict(pinned_decklab=PIN, input_sha256=inputs, pairs=plan))

    def measure(item):
        number, side = item
        spec = cases[number]
        layout = spec.task.baseline if side == "baseline" else spec.candidate
        relative = f"pair-{number+1:03}-{spec.scenario.id}/{side}"
        destination = output / relative
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(decklab),
               "--fixture-python", str(fixture_python), "--output", str(destination),
               "--task", spec.task.id, "--policy", spec.profile, "--scan-strategy", spec.scan_strategy,
               "--layout", layout, "--rendering", spec.rendering]
        if browser:
            cmd.extend(("--browser", str(browser)))
        if spec.control == "broken" and side == "candidate":
            cmd.append("--broken-fixture")
        status = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        return read_episode(destination, relative, spec, layout, status)

    work = [(number, side) for number in range(len(cases)) for side in ("baseline", "candidate")]
    with ThreadPoolExecutor(max_workers=jobs) as executor:
        episodes = list(executor.map(measure, work))
    stable = inputs == input_hashes()
    pairs = [compare(spec, episodes[i * 2], episodes[i * 2 + 1], stable) for i, spec in enumerate(cases)]
    qualified = all(pair["control_expectation_met"] if pair["control"] else pair["comparable"] for pair in pairs)
    report = dict(kind="percept-decklab-suite", version=1, pinned_decklab=PIN, input_sha256=inputs,
                  unchanged_inputs=stable, qualified_suite=qualified, pairs=pairs)
    save(output / "matrix.json", report)
    return report
