"""Execute and qualify matched pairs using the selected application's fixture adapter."""
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from hashlib import sha256
from importlib.metadata import version
import json
from math import isclose, isfinite
from pathlib import Path
import platform
import re
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .demo import BASELINE, NARROW, load_persona
from .matrix import measured_box, shifted
from .recovery_evidence import recovery_evidence
from .replay import _valid_steps
from .suite_adapters import DEFAULT_APPLICATION, get_adapter
from .suite_resume import SIDES, case_plan, finish_episode, frozen_cases, inventory, load_frozen, pair_directory


def _role_patterns(adapter, recovery=False):
    projection = ("percept/core.py", "percept/browser_adapter.py", "contracts/*.schema.json", "contracts/personas/*.json")
    shared = ("step_evidence.py", "suite_matrix.py", "suite_resume.py", "suite_types.py", "suite_tasks.py", "suite_adapters.py", "suite.py",
              "matrix.py", "replay.py", "benchmark.py")

    def source_files(names):
        if adapter.registration:
            return tuple(name if name.startswith("percept/") else f"adapter/{name}" for name in names)
        return tuple(f"percept/{name}" for name in names)

    patterns = {
        "projection_version": projection,
        "fixture_version": source_files(adapter.fixture_files),
        "policy_version": ("percept/demo.py", *source_files(adapter.policy_files)),
        "evaluator_version": tuple(f"percept/{name}" for name in shared) + source_files(adapter.evaluator_files),
    }
    if adapter.registration:
        registration = f"adapter/{adapter.registration.name}"
        patterns["fixture_version"] += (registration, f"adapter/{adapter.launcher}", "percept/external_launcher.py")
        patterns["policy_version"] += (registration,)
        patterns["evaluator_version"] += (registration,)
    if recovery:
        patterns["fixture_version"] += ("percept/recovery_interruption.cjs",)
        patterns["policy_version"] += ("percept/recovery_policy.py",)
        patterns["evaluator_version"] += ("percept/recovery_plan.py", "percept/recovery_evidence.py")
    return patterns


def input_hashes(adapter=None, *, recovery=False):
    adapter = adapter or get_adapter()
    files = {}
    for pattern in {p for patterns in _role_patterns(adapter, recovery).values() for p in patterns}:
        external = pattern.startswith("adapter/")
        root = adapter.registration.parent if external else ROOT
        glob = pattern.removeprefix("adapter/") if external else pattern
        if not glob or Path(glob).anchor or ".." in Path(glob).parts or "\\" in glob:
            raise ValueError(f"Expected a relative POSIX input pattern: {pattern}")
        matches = [path for path in root.glob(glob) if path.is_file()]
        if adapter.registration and not matches:
            raise ValueError(f"No implementation files matched {pattern}")
        for path in matches:
            if not path.resolve().is_relative_to(root):
                raise ValueError(f"Implementation file outside its declared source: {pattern}")
            name = path.relative_to(root).as_posix()
            files[f"adapter/{name}" if external else name] = path
    return {name: sha256(path.read_bytes()).hexdigest() for name, path in sorted(files.items())}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _role_versions(adapter, inputs, recovery):
    patterns = _role_patterns(adapter, recovery)
    if adapter.id == "decklab" and "percept/csv_template_evidence.py" not in inputs:
        # Before the CSV template comparison, this script belonged only to the
        # fixture. Reconstruct that release's roles from its frozen file set.
        patterns["evaluator_version"] = tuple(
            p for p in patterns["evaluator_version"] if p != "percept/csv_treatment.cjs"
        )
    return {role: _digest({path: digest for path, digest in inputs.items()
                          if any(fnmatchcase(path, pattern) for pattern in group)})
            for role, group in patterns.items()}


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


def _fixture_intact(envelope, case, directory, spec, revision):
    source, cleanup = envelope["source"], envelope["cleanup"]
    image = any(p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for p in directory.rglob("*") if p.is_file())
    milestones = case["milestones"]
    required = {"no_persistent_write_requested": True, **spec.task.fixture_checks}
    check_fixture = getattr(spec.task, "fixture_evidence", None)
    return (envelope["completed"] is True and case["completed"] is True and envelope["interrupted"] is False
            and source["pinned_archive_commit"] == revision and bool(re.fullmatch("[0-9a-f]{64}", source["digest"]))
            and envelope["source_changed_during_run"] is False
            and all(cleanup[key] is True for key in ("complete", "browsers_closed", "fixture_temporary_data_removed"))
            and all(case["cleanup"][key] is True for key in ("browser_closed", "contexts_closed", "controls_restored"))
            and all(type(milestones.get(key)) is type(value) and milestones[key] == value
                    for key, value in required.items()) and not image
            and (check_fixture is None or check_fixture(case, directory)))


def _treatment(case, layout, native, check=None):
    proof = case["treatment"]
    before, after = (measured_box(proof.get(key)) for key in ("before", "after"))
    if before is None or after is None or proof.get("layout") != layout:
        raise ValueError("Missing placement measurements")
    dx, dy = after.x - before.x, after.y - before.y
    if check is None:
        stationary = shifted(before, after, 0)
        matches = stationary if layout == native else max(abs(dx), abs(dy)) >= 1
        omitted = layout != native and stationary and proof.get("reason") == "requested-placement-absent"
    else:
        matches, omitted = check(case)
    return dict(original_box=vars(before), displacement_css_px=dict(x=dx, y=dy),
                treatment_verified=proof.get("qualified") is True and matches,
                expected_treatment_missing=proof.get("qualified") is False and omitted)


def _persona(profile, max_looks):
    config = load_persona(NARROW if profile == "narrow" else BASELINE)
    if max_looks is not None:
        if type(max_looks) is not int or not 1 <= max_looks <= config["run_budget"]["max_looks"]:
            raise ValueError("The look limit must be positive and within the persona budget")
        config["run_budget"]["max_looks"] = max_looks
    return config


def _policy_evidence(case, trace, spec, max_looks):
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
    budget = _persona(spec.profile, max_looks)["run_budget"]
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


def read_episode(directory, relative, spec, layout, code, *, adapter=None, revision=None, max_looks=None,
                 input_sha256=None, toolchain=None):
    adapter = adapter or get_adapter()
    revision = adapter.pin if revision is None else revision
    row = dict(directory=relative, layout=layout, returncode=code, fixture_qualified=False,
               fixture_intact=False, treatment_verified=False, expected_treatment_missing=False,
               displacement_css_px=None, original_box=None, start_sha256=None, policy_valid=False,
               verified_success=None, treatment_reached=None, milestones=[], first_read_step=None,
               first_read_looks=None, trace_sha256=None, history_inputs=None, evidence_errors=[])
    if spec.recovery_condition is not None:
        row["recovery"] = None
    if spec.scenario.viewport_width is not None:
        row["viewport_observation"] = None
    evidence = directory / adapter.evidence_dir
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
        row.update(_policy_evidence(case, trace, spec, max_looks), trace_sha256=sha256(raw_trace).hexdigest())
    except _UNREADABLE:
        row["evidence_errors"].append("Missing or contradictory projected trace and policy verdict.")
    issue = "Incomplete fixture source, workflow checks or cleanup."
    try:
        row["fixture_intact"] = _fixture_intact(envelope, case, directory, spec, revision)
        if not row["fixture_intact"]:
            row["evidence_errors"].append(issue)
        issue = "Missing or invalid placement measurements."
        row.update(_treatment(case, layout, spec.task.baseline, getattr(spec.task, "treatment_check", None)))
        issue = "Missing or incomplete pre-treatment browser capture."
        start = _read(evidence / "suite-start.json")
        if not _recorded_start(start, spec.task.start_scope):
            raise ValueError("Incomplete capture")
        issue = "Missing browser version or rendering measurements."
        rendering = _rendering_settings(case["rendering"], spec.rendering, start)
        if spec.scenario.viewport_width is not None:
            from .auradream_viewport import viewport_observation
            issue = "Missing or incorrect gallery viewport, text, field extent or hit-test measurement."
            row["viewport_observation"] = viewport_observation(
                case, spec.scenario.viewport_width, spec.rendering, start, spec.profile)
        elif "gallery_layout" in case:
            raise ValueError("Gallery viewport experiment is absent from the selected condition")
        if not all(isinstance(case[key], str) and case[key].strip()
                   for key in ("browser_version", "playwright_core_version")):
            raise ValueError("Missing browser toolchain")
        issue = "Missing or contradictory recovery checkpoint, browser witness or projected interruption."
        if spec.recovery_condition is not None:
            if not row["policy_valid"]:
                raise ValueError("A recovery checkpoint requires a valid policy trace")
            row["recovery"] = recovery_evidence(spec.recovery_condition, spec.task.id, trace, case)
        elif case.get("recovery_condition") is not None:
            raise ValueError("The fixture ran an undeclared recovery condition")
        if input_sha256 is not None and toolchain is not None:
            persona = _persona(spec.profile, max_looks)
            roles = _role_versions(adapter, input_sha256, spec.recovery_condition is not None)
            row["history_inputs"] = dict(
                version=1, application_revision=envelope["source"]["pinned_archive_commit"],
                application_source=envelope["source"]["digest"], **roles,
                toolchain=dict(**toolchain, fixture_dependencies=envelope.get("toolchain", {}),
                               browser=case["browser_version"], playwright=case["playwright_core_version"]),
                rendering=rendering, budgets=dict(run=persona["run_budget"], reading=persona["enforced_sensor"]["reading"],
                                                  memory=persona["memory"]),
                fixture=dict(start=spec.task.start, seed_data=case.get("fixture"),
                             checks={key: case["milestones"][key] for key in spec.task.fixture_checks}))
        row["fixture_qualified"] = code == 0 and row["fixture_intact"] and row["treatment_verified"]
        if row["policy_valid"]:
            initial = trace["trace"][0]["view"]
            if initial["viewport_css_px"] == {key: start[key] for key in ("width", "height")}:
                if spec.task.treatment_at_start:
                    # The first view already shows the two different designs. The capture is
                    # measured before placement, while these settings are layout independent.
                    initial = {key: initial[key] for key in ("schema_version", "channel", "viewport_css_px",
                                                              "geometry_grid_css_px", "fixation_css_px")}
                    initial["run_budget"] = _persona(spec.profile, max_looks)["run_budget"]
                row["start_sha256"] = _digest(dict(capture=start, fixture=case.get("fixture"), initial_view=initial,
                                                   seed=trace["seed"], rendering=rendering, browser=case["browser_version"],
                                                   playwright=case["playwright_core_version"],
                                                   fixture_dependencies=envelope.get("toolchain", {}),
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
    if spec.scenario.viewport_width is not None:
        left, right = baseline.get("viewport_observation"), candidate.get("viewport_observation")
        if not left or not right or any(left[key] != right[key] for key in (
                "native", "viewport", "font_css_px", "aperture_css_px", "reading_area_css_px", "layout_direction")):
            reasons.append("Gallery rendering or pre-placement measurements did not match.")
    if spec.recovery_condition is not None:
        left, right = baseline.get("recovery"), candidate.get("recovery")
        if not left or not right or any(r["name"] != spec.recovery_condition for r in (left, right)):
            reasons.append("The requested recovery condition lacks verified checkpoint evidence.")
        elif left["checkpoint_step"] is None or right["checkpoint_step"] is None:
            reasons.append("At least one policy ended before reaching the recovery checkpoint.")
        elif left["prefix_sha256"] != right["prefix_sha256"]:
            reasons.append("The policy's steps before the recovery opportunity did not match.")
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
                outcome=outcome, observed_look_delta=delta, reasons=reasons,
                **({"diagnostic_scope": task.diagnostic_scope} if task.diagnostic_scope else {}),
                **({"recovery_condition": spec.recovery_condition} if spec.recovery_condition else {}))


def _toolchain(fixture_python):
    def runtime(command):
        try:
            return subprocess.check_output(command, cwd=ROOT, text=True, timeout=15).strip()
        except subprocess.SubprocessError as exc:
            raise ValueError(f"Could not identify the runtime for {command[0]}") from exc

    return dict(python=platform.python_version(), fixture_python=runtime([str(fixture_python), "--version"]),
                node=runtime(["node", "--version"]), jsonschema=version("jsonschema"))


def run_suite(output, decklab, cases=None, *, fixture_python=sys.executable, browser=None, jobs=1,
              application=DEFAULT_APPLICATION, revision=None, max_looks=None, playwright=None, adapter=None,
              resume_from=None):
    # The second parameter retains its original keyword for existing Python callers.
    output, checkout = Path(output).absolute(), Path(decklab).resolve()
    previous = Path(resume_from).resolve(strict=True) if resume_from is not None else None
    prior = load_frozen(previous) if previous is not None else None
    adapter = adapter or get_adapter(prior["application"] if prior else application)
    if prior is not None:
        if output.resolve().is_relative_to(previous):
            raise ValueError("Choose a new output outside the previous suite directory")
        if revision is not None and prior.get("application_revision") != revision:
            raise ValueError("The requested revision differs from the frozen suite")
        if max_looks is not None and prior.get("max_looks") != max_looks:
            raise ValueError("The requested look budget differs from the frozen suite")
        revision, max_looks = prior["application_revision"], prior["max_looks"]
        if cases is None:
            cases = frozen_cases(prior, adapter)
    revision = adapter.pin if revision is None else revision
    adapter.validate(revision, max_looks, playwright)
    cases = tuple(cases or ())
    if not cases or type(jobs) is not int or jobs < 1:
        raise ValueError("Select at least one comparison and a positive number of jobs")
    for spec in cases:
        if adapter.scenarios.get(spec.scenario.id) != spec.scenario:
            raise ValueError(f"Scenario {spec.scenario.id} is outside the selected application")
        _persona(spec.profile, max_looks)
    if checkout in (output.resolve(), *output.resolve().parents) or any(
        path.is_symlink() or getattr(path, "is_junction", lambda: False)() for path in (output, *output.parents)
    ):
        raise ValueError("Choose a new evidence directory outside the application checkout without directory links")
    recovery = any(spec.recovery_condition is not None for spec in cases)
    inputs = input_hashes(adapter, recovery=recovery)
    toolchain = _toolchain(fixture_python)
    manifest = dict(version=2, application=adapter.id, application_revision=revision, input_sha256=inputs,
                    toolchain=toolchain, max_looks=max_looks)
    launch = {key: str(Path(value).resolve()) if value is not None else None for key, value in
              (("fixture_python", fixture_python), ("browser", browser), ("playwright", playwright))}
    frozen = dict(**manifest, pairs=[case_plan(c) for c in cases], launcher_sha256=_digest(launch))
    if prior is not None and _digest(prior) != _digest(frozen):
        raise ValueError("The frozen application, conditions, implementation, launcher or toolchain differs. "
                         "Start a fresh suite for changed inputs.")
    output.mkdir(exist_ok=False, parents=True)
    save(output / "frozen-inputs.json", frozen)
    frozen_sha256 = _digest(frozen)

    def read(path, relative, spec, side, status):
        layout = spec.task.baseline if side == "baseline" else spec.candidate
        return read_episode(path, relative, spec, layout, status, adapter=adapter, revision=revision,
                            max_looks=max_looks, input_sha256=inputs, toolchain=toolchain)

    episodes = inventory(previous, output, cases, frozen_sha256, read) if previous is not None else {}

    def measure(item):
        number, side = item
        spec = cases[number]
        layout = spec.task.baseline if side == "baseline" else spec.candidate
        relative = f"{pair_directory(number, spec)}/{side}"
        destination = output / relative
        cmd = adapter.command(checkout, destination, spec, layout, fixture_python=fixture_python, browser=browser,
                              revision=revision, max_looks=max_looks, playwright=playwright,
                              omit_placement=(spec.control == "broken" and side == "candidate"))
        status = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        row = read(destination, relative, spec, side, status)
        if inputs == input_hashes(adapter, recovery=recovery) and toolchain == _toolchain(fixture_python):
            finish_episode(destination, relative, status, frozen_sha256)
        return item, row

    work = [(number, side) for number in range(len(cases)) for side in SIDES if (number, side) not in episodes]
    if previous is not None:
        print(f"Reused {len(episodes) // 2} complete pairs. Running {len(work)} fresh fixtures.", flush=True)
    if jobs == 1:
        episodes.update(map(measure, work))
    else:
        executor = ThreadPoolExecutor(max_workers=jobs)
        try:
            episodes.update(executor.map(measure, work))
        finally:
            executor.shutdown(wait=True, cancel_futures=True)
    stable = inputs == input_hashes(adapter, recovery=recovery) and toolchain == _toolchain(fixture_python)
    if previous is not None and len(work) < len(episodes):
        # A browser or fixture dependency can update in place between runs.
        # Compare the actual runtimes from the old and new fixtures before
        # claiming they belong to the same experiment.
        measured_tools = {_digest(row["history_inputs"]["toolchain"]) for row in episodes.values()
                          if row["history_inputs"] is not None}
        if len(measured_tools) > 1:
            print("The measured browser, Playwright or fixture dependencies differ across resumed pairs.", flush=True)
            stable = False
    pairs = [compare(spec, episodes[i, "baseline"], episodes[i, "candidate"], stable) for i, spec in enumerate(cases)]
    qualified = all(pair["control_expectation_met"] if pair["control"] else pair["comparable"] for pair in pairs)
    report = dict(kind="percept-suite", **manifest,
                  unchanged_inputs=stable, qualified_suite=qualified, pairs=pairs)
    save(output / "matrix.json", report)
    return report
