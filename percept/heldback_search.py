"""Freeze and run two DeckLab design decisions under unfamiliar search conditions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SUITE
from .decklab_tasks import SCENARIOS
from .step_evidence import _accepted
from .suite_adapters import get_adapter
from .suite_matrix import _toolchain, compare, read_episode
from .suite_types import SuiteCase


CASES = ("baseline", "fixation", "paraphrase", "distractor")
STRATEGIES = ("coverage", "top-to-bottom", "cue-following")
# Order is native then candidate. Each unfamiliar condition is predicted to preserve
# the baseline *outcome*, including losses. A miss narrows the scope of that claim.
PREDICTIONS = {
    "raised-undo": {"coverage": (True, False), "top-to-bottom": (False, True),
                    "cue-following": (False, True)},
    "commander-entry": {"coverage": (True, False), "top-to-bottom": (False, True),
                        "cue-following": (True, False)},
}
ENDPOINTS = {"marwyn": "Original editor restored", "commander-entry": "Marwyn selected"}


def plan():
    from .heldback_policy import condition
    pairs = []
    for scenario, predictions in PREDICTIONS.items():
        task = SCENARIOS[scenario].task
        for case in CASES:
            prompt, fixation = condition(task.id, case)
            for strategy in STRATEGIES:
                pairs.append(dict(task=task.id, scenario=scenario, case=case, strategy=strategy,
                                  layouts=[task.baseline, SCENARIOS[scenario].candidate],
                                  endpoint=ENDPOINTS[task.id], prediction=list(predictions[strategy]),
                                  prompt=prompt, fixation=dict(zip(("x", "y"), fixation))))
    return pairs


def _sha(path):
    return sha256(path.read_bytes()).hexdigest()


def _sources(root):
    # The copied harness supplies the actual child processes. Other concurrent work
    # on the checkout cannot silently change any admitted action or evaluator.
    patterns = ("percept/*.py", "percept/*.cjs", "percept/*.html", "contracts/*.schema.json",
                "contracts/personas/*.json")
    return sorted(path.relative_to(root) for pattern in patterns for path in root.glob(pattern))


def _verified_freeze(root):
    manifest_file = root / "freeze.json"
    digest = _sha(manifest_file)
    if digest != (root / "freeze.sha256").read_text(encoding="ascii").strip():
        raise ValueError("The saved declaration changed after freezing")
    manifest = json.loads(manifest_file.read_bytes())
    frozen = root / "harness"
    actual = {p.as_posix(): _sha(frozen / p) for p in _sources(frozen)}
    if actual != manifest["input_sha256"] or manifest["application_revision"] != PIN:
        raise ValueError("The frozen executable inputs or pinned revision changed")
    return manifest, digest


def freeze(output):
    output = output.absolute()
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (output, *output.parents)):
        raise ValueError("Choose an evidence path without directory links")
    pairs = plan()
    output.mkdir(parents=True, exist_ok=False)
    frozen = output / "harness"
    hashes = {}
    for path in _sources(ROOT):
        dest = frozen / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / path).read_bytes())
        hashes[path.as_posix()] = _sha(dest)
    if not all(_sha(ROOT / path) == value for path, value in hashes.items()):
        raise ValueError("A source changed while copying the harness; freeze a fresh directory")
    save(output / "freeze.json", dict(version=1, application_revision=PIN, profile="reference",
                                      rendering="default", input_sha256=hashes, pairs=pairs))
    seal = _sha(output / "freeze.json")
    (output / "freeze.sha256").write_text(seal + "\n", encoding="ascii")
    _verified_freeze(output)
    print(f"Frozen {len(pairs)} predictions and {len(hashes)} executable inputs. SHA-256 {seal}")


def _directory(pair, layout):
    return f"{pair['task']}/{pair['case']}/{pair['strategy']}/{layout}"


def _check_fresh_execution(root):
    if any((root / name).exists() for name in ("started.json", "experiment.json", "replay", *ENDPOINTS)):
        raise ValueError("This directory already contains an execution. Use replay or freeze a fresh directory.")


def _episode(root, pair, spec, layout, code, manifest, toolchain):
    directory = _directory(pair, layout)
    folder = root / directory
    row = read_episode(folder, directory, spec, layout, code, input_sha256=manifest["input_sha256"],
                       toolchain=toolchain)
    row.update(fixation=None, prompt=None, search_decisions=[])
    try:
        evidence = folder / SUITE
        trace = json.loads((evidence / "policy-trace.json").read_bytes())
        summary = json.loads((evidence / "summary.json").read_bytes())
        witness = summary["search_condition"]
        search = trace["search"]
        steps = trace["trace"]
        paid = [i for i, step in enumerate(steps, 1) if _accepted(step, "look")]
        if (search["prompt"] != pair["prompt"] or search["strategy"] != pair["strategy"]
                or search["initial_fixation"] != pair["fixation"]
                or steps[0]["view"]["fixation_css_px"] != pair["fixation"]
                or [d["step"] for d in search["decisions"]] != paid
                or not all(isinstance(d["reason"], str) and d["reason"] for d in search["decisions"])
                or witness["case"] != pair["case"] or witness["distractor_qualified"] is not True):
            raise ValueError("Fixture or policy received a different search condition")
        milestone = next(m for m in row["milestones"] if m["label"] == pair["endpoint"])
        if milestone["verified"] and not milestone["steps"]:
            raise ValueError("The verified endpoint lacks a projected input citation")
        row.update(prompt=search["prompt"], fixation=search["initial_fixation"], search_decisions=search["decisions"])
    except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration):
        row["evidence_errors"].append("The cue, focus, instructions, search steps or endpoint could not be verified.")
        row["fixture_qualified"] = False
    return row


def _pre_treatment(root, row):
    evidence = root / row["directory"] / SUITE / "suite-start.json"
    try:
        return (_sha(evidence), row["original_box"], row["displacement_css_px"], row["history_inputs"])
    except OSError:
        return None


def _cross_case_reasons(root, pairs):
    """Compare a variant to the *qualified* original case, including the capture before any treatment."""
    baseline = {(p["task"], p["scan_strategy"]): p for p in pairs if p["case"] == "baseline"}
    observed = {row["directory"]: _pre_treatment(root, row) for pair in pairs
                for row in (pair["baseline"], pair["candidate_run"])}
    for pair in pairs:
        control = baseline.get((pair["task"], pair["scan_strategy"]))
        if pair["case"] == "baseline":
            # The two within-pair starts also include the projected initial view. For
            # the later fixation case only the trusted pre-treatment capture must match.
            yield []
        elif not control or not control["comparable"]:
            yield ["A qualified original search is required to isolate the unfamiliar condition."]
        elif any(observed[pair[side]["directory"]] is None
                 or observed[pair[side]["directory"]] != observed[control[side]["directory"]]
                 for side in ("baseline", "candidate_run")):
            yield ["The pre-treatment capture, placement, task data, budgets or runtime differed from the original search."]
        else:
            yield []


def _comparisons(root, manifest, episodes, stable):
    results = []
    for i, declared in enumerate(manifest["pairs"]):
        spec = SuiteCase(SCENARIOS[declared["scenario"]], "reference", "default", declared["strategy"])
        left, right = episodes[2*i:2*i+2]
        pair = compare(spec, left, right, stable)
        if not left["history_inputs"] or left["history_inputs"] != right["history_inputs"]:
            pair["reasons"].append("The two fixtures did not have matching runtime inputs.")
            pair.update(comparable=False, observed_look_delta=None, outcome="inconclusive")
        results.append(dict(**pair, case=declared["case"], prediction=declared["prediction"]))
    for pair, reasons in zip(results, _cross_case_reasons(root, results)):
        if reasons:
            pair["reasons"].extend(reasons)
            pair.update(comparable=False, observed_look_delta=None, outcome="inconclusive")
    return results


def check_saved_controls(root, manifest, pairs):
    """Recompute qualification and pre-treatment identity from the original per-episode files."""
    toolchain = json.loads((root / "started.json").read_bytes())["toolchain"]
    episodes = []
    for declared, pair in zip(manifest["pairs"], pairs):
        spec = SuiteCase(SCENARIOS[declared["scenario"]], "reference", "default", declared["strategy"])
        for index, side in enumerate(("baseline", "candidate_run")):
            recorded = pair[side]
            layout = declared["layouts"][index]
            expected = _directory(declared, layout)
            if recorded["directory"] != expected or not (root / expected / SUITE).resolve().is_relative_to(root):
                raise ValueError("Episode evidence is outside the registered layout directory")
            measured = _episode(root, declared, spec, layout, recorded["returncode"], manifest, toolchain)
            fields = ("original_box", "displacement_css_px", "start_sha256", "fixture_intact", "fixture_qualified",
                      "treatment_verified", "policy_valid", "milestones", "verified_success")
            if any(measured[k] != recorded[k] for k in fields):
                raise ValueError("The saved pre-treatment start, qualification or task evidence changed")
            episodes.append(measured)
    rebuilt = _comparisons(root, manifest, episodes, stable=True)
    if any(a["comparable"] and not b["comparable"] for a, b in zip(pairs, rebuilt)):
        raise ValueError("A reported comparison lacks a matching qualified original search or fixture")


def _run_frozen(root, checkout, fixture_python, browser, jobs):
    manifest, seal = _verified_freeze(root)
    if manifest["pairs"] != plan() or ROOT != (root / "harness").resolve():
        raise ValueError("Run the exact frozen plan from its executable snapshot")
    _check_fresh_execution(root)
    toolchain = _toolchain(fixture_python)
    # Exclusive creation claims the experiment even if two callers pass the check together.
    save(root / "started.json", dict(freeze_sha256=seal, toolchain=toolchain))
    adapter = get_adapter()
    pairs = manifest["pairs"]

    def measure(item):
        pair, layout = item
        spec = SuiteCase(SCENARIOS[pair["scenario"]], "reference", "default", pair["strategy"])
        directory = _directory(pair, layout)
        args = adapter.command(checkout, root / directory, spec, layout, omit_placement=False,
                               fixture_python=fixture_python, browser=browser, revision=PIN,
                               max_looks=None, playwright=None)
        result = subprocess.run([*args, "--search-case", pair["case"]], cwd=ROOT, check=False)
        print(f"{directory}: fixture exit {result.returncode}", flush=True)
        return _episode(root, pair, spec, layout, result.returncode, manifest, toolchain)

    work = [(pair, layout) for pair in pairs for layout in pair["layouts"]]
    with ThreadPoolExecutor(max_workers=jobs) as workers:
        episodes = list(workers.map(measure, work))
    stable = _verified_freeze(root)[1] == seal and _toolchain(fixture_python) == toolchain
    results = _comparisons(root, manifest, episodes, stable)
    qualified = stable and all(p["comparable"] for p in results)
    save(root / "experiment.json", dict(version=1, application_revision=PIN, freeze_sha256=seal,
                                         unchanged_inputs=stable, qualified=qualified, pairs=results))
    return 0 if qualified else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    frozen = modes.add_parser("freeze", help="seal prompts, predictions and executable sources before measuring")
    frozen.add_argument("--output", required=True, type=Path)
    live = modes.add_parser("run", help="measure every layout in fresh pinned fixtures using the sealed harness")
    live.add_argument("evidence", type=Path)
    live.add_argument("--decklab", required=True, type=Path)
    live.add_argument("--fixture-python", default=sys.executable, type=Path)
    live.add_argument("--browser", type=Path)
    live.add_argument("--jobs", type=int, default=1)
    replay = modes.add_parser("replay", help="verify the saved projected steps and export the standalone brief")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            freeze(args.output)
            return 0
        root = args.evidence.resolve(strict=True)
        _verified_freeze(root)
        if args.command == "run":
            checkout = args.decklab.resolve(strict=True)
            if args.jobs < 1 or root.is_relative_to(checkout):
                raise ValueError("Choose a positive job count and store evidence outside the application checkout")
            _check_fresh_execution(root)
            if ROOT == root / "harness":
                return _run_frozen(root, checkout, args.fixture_python, args.browser, args.jobs)
            cmd = [sys.executable, "-m", "percept.heldback_search", "run", str(root), "--decklab", str(checkout),
                   "--fixture-python", str(args.fixture_python.resolve(strict=True)), "--jobs", str(args.jobs)]
            if args.browser:
                cmd.extend(("--browser", str(args.browser.resolve(strict=True))))
            status = subprocess.run(cmd, cwd=root / "harness", check=False).returncode
            if status not in (0, 1) or not (root / "experiment.json").is_file():
                return status or 1
            destination = root / "replay"
        else:
            status, destination = 0, args.output
        from .heldback_report import build_report
        build_report(root, destination)
        print(f"Open {destination / 'index.html'}")
        return status
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
