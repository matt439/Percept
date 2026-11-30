"""Compare one and two Undo buttons on a verified enlarged, line-following preview."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .benchmark_report import write_report
from .core import ROOT
from .decklab import PIN, SCAN_STRATEGIES, SUITE
from .decklab_tasks import SCENARIOS
from .draft_wrap import read
from .replay import _public_steps
from .route_choice import _recommend
from .suite_matrix import _digest, _toolchain, compare, input_hashes, read_episode
from .suite_types import SuiteCase


PRIORITY = ("Choose two Undo controls when they restore the original editor on all four constrained paths "
            "and one control misses a path. Keep one when both preserve all four.")
READER = "follow-line"


def cases():
    choices = [SuiteCase(SCENARIOS["undo-routes"], profile, "enlarged", strategy)
               for profile, strategy in product(("narrow", "reference", "full"), SCAN_STRATEGIES)]
    return choices + [SuiteCase(SCENARIOS["undo-routes-" + control], "full", "enlarged", "coverage")
                      for control in ("unchanged", "broken")]


def _inputs(preview):
    paths = set(preview["input_sha256"]) | set(input_hashes()) | {
        "percept/draft_line_routes.py", "percept/route_choice.py"}
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in sorted(paths)}


def _gate(preview):
    if not (preview["scene_qualification"] and preview["policy_checks_passed"]):
        raise ValueError("The preview lacks a qualified comparison and verified policy evidence")
    rows = {(r["wrap"], r["profile"], r["search"]): r for pair in preview["pairs"]
            if pair["reader"] == READER for r in pair["runs"]}
    # Full control uses a single pre-Apply search in the preview study.
    paths = [(p, s) for p in ("narrow", "reference") for s in SCAN_STRATEGIES] + [("full", "coverage")]
    layouts = ("native", "after-open")
    if set(rows) != {(w, p, s) for w in layouts for p, s in paths}:
        raise ValueError("The preregistered preview conditions are incomplete")
    selected = next((wrap for wrap in layouts if all(rows[wrap, p, s]["count_steps"]
                     and rows[wrap, p, s]["apply_steps"] for p, s in paths)), None)
    if selected != preview["selected_wrap"]:
        raise ValueError("The selected status layout disagrees with the supported counts and Apply clicks")
    return selected, rows


def _preview_identity(folder):
    evidence = folder / SUITE
    case = read(evidence, "summary.json")
    run = read(folder, "run.json")
    return dict(original=_digest(read(evidence, "draft-wrap-original.json")),
                capture=_digest(read(evidence, "preview.json")), measurement=case["draft_wrap"]["preview"],
                fixture=case["fixture"], source=run["source"]["digest"], runtime=run.get("toolchain"),
                browser=case["browser_version"], playwright=case["playwright_core_version"])


def _read_route(folder, relative, case, layout, code, expected, wrap):
    row = read_episode(folder, relative, case, layout, code)
    if row["evidence_errors"] or not row["policy_valid"]:
        raise ValueError(f"{relative} has invalid episode evidence: {row['evidence_errors']}")
    evidence = folder / SUITE
    summary, trace = read(evidence, "summary.json"), read(evidence, "policy-trace.json")
    identity = _preview_identity(folder)
    if (identity != expected or identity["measurement"]["layout"] != wrap
            or summary["policy"].get("draft_reader") != READER or trace.get("draft_reader") != READER
            or summary["unexpected_write_requests"] != []):
        raise ValueError(f"{relative} did not reproduce the selected preview, reader and fixture")
    proof = summary["draft_wrap"]
    for route in summary["treatment"]["route_probes"]:
        phase = f"route-proof-{route}-preview"
        if proof[phase] != proof["preview"] or _digest(read(evidence, phase + ".json")) != identity["capture"]:
            raise ValueError(f"{relative} used a different preview for the {route} recovery proof")
    if not all(bool(m["steps"]) == m["verified"] for m in row["milestones"]):
        raise ValueError(f"{relative} has a verified milestone without a supporting step")
    return row, _public_steps(trace)


def _findings(row, steps):
    name = row["directory"]
    def finding(step, outcome, reason):
        return dict(trace=[name], step=step, condition=name, outcome=outcome, explanation=reason)
    findings = []
    answer, applied = row["milestones"][:2]
    for step in answer["steps"]:
        findings.append(finding(step, answer["label"], "The independent evaluator accepted the status words."))
    for step in applied["steps"]:
        findings.append(finding(step, applied["label"], "The coordinate click installed the temporary cards."))
    for route, result in row["routes"].items():
        if result["first_read_step"]:
            findings.append(finding(result["first_read_step"], f"Read {route} Undo",
                                    f"The policy had spent {result['first_read_looks']} paid looks."))
        if result["activation_step"]:
            findings.append(finding(result["activation_step"], f"Activated {route} Undo",
                                    "The click reached the measured control and restored the original editor."))
    if not row["verified_success"]:
        findings.append(finding(len(steps), "End of search",
                                f"Policy used {row['looks']} looks. Independent completion was unverified."))
    return findings


def _write(output, report, traces):
    component = output / ("enlarged-undo" if report["route_fixtures"] else "preview-prerequisite")
    component.mkdir()
    save(component / "projected-traces.json", traces)
    save(output / "summary.json", report)
    write_report(output, {component.name: report})
    return report


def _skip(output, preview_dir, preview, rows, frozen):
    traces, findings = {}, []
    decision = ("Enlarged Undo remains open. The qualified previews missed count or Apply on required paths, "
                "so no route fixtures ran.")
    for row in rows.values():
        if row["count_steps"] and row["apply_steps"]:
            continue
        name = row["directory"]
        traces[name] = _public_steps(read(preview_dir / name / SUITE, "policy-trace.json"))
        reason = "Ended after reading the count and before Apply." if row["count_steps"] else "Ended without a supported count."
        findings.append(dict(trace=[name], condition=name, step=row["end_step"],
                             outcome=decision if not findings else "Preview prerequisite missed", explanation=reason))
        for evidence in row["last_fragments"]:
            findings.append(dict(trace=[name], condition=name, step=evidence["step"], outcome="Partial status reading",
                                 explanation=f"The search read “{evidence['chunk']}”."))
    return _write(output, dict(**frozen, status="prerequisite", recommendation=decision, route_fixtures=0,
                  scene_qualification=True, policy_checks_passed=True, browser_version=preview["browser_version"],
                  findings=findings), traces)


def _recovery(row):
    # decklab_route_evidence matched this click to the browser event and restored state.
    return next(((route, data["activation_step"]) for route, data in row["routes"].items()
                 if data["activation_step"]), None)


def _decision(pairs):
    paths, issues = [], []
    for pair in pairs:
        left, right = pair["baseline"], pair["candidate_run"]
        if pair["control"]:
            if not (pair["control_expectation_met"] and right["verified_success"] and
                    set(right["routes"]) == {"native"} and right["routes"]["native"]["activation_step"]):
                issues.append(f"The {pair['control']} control failed.")
            continue
        if not pair["comparable"]:
            outcome = "unqualified"
        elif not all(row["milestones"][0]["verified"] and row["treatment_reached"] for row in (left, right)):
            outcome = "prerequisite"
        else:
            outcome = pair["outcome"]
        if pair["profile"] == "full":
            if (outcome in ("prerequisite", "unqualified") or
                    not all(r["verified_success"] and _recovery(r) for r in (left, right))):
                issues.append(f"The full {pair['scan_strategy']} control did not verify both recoveries.")
        else:
            paths.append(dict(outcome=outcome, baseline=dict(recovered=bool(_recovery(left))),
                              candidate=dict(recovered=bool(_recovery(right)))))
    return _recommend(paths, issues, False)


def _same_search(left, before, right, after):
    left_apply, right_apply = [r["milestones"][1]["steps"] for r in (left, right)]
    if left_apply != right_apply:
        return False
    if not left_apply:
        return before == after
    # The Apply receipt may identify a view that already shows the changed Undo layout.
    i = left_apply[0] - 1
    return (before[:i] == after[:i] and before[i]["view"] == after[i]["view"]
            and before[i]["action"] == after[i]["action"])


def _decision_findings(pairs, traces, status, decision):
    findings = []
    required = [p for p in pairs if not p["control"] and p["profile"] != "full"]
    def evidence_order(pair):
        left, right = _recovery(pair["baseline"]), _recovery(pair["candidate_run"])
        if status == "unmet" and not left and not right:
            return 0
        return 1 if bool(left) != bool(right) else 2

    for pair in sorted(required, key=evidence_order):
        for row in (pair["baseline"], pair["candidate_run"]):
            name = row["directory"]
            activated = _recovery(row)
            if activated:
                route, step = activated
                reason = f"The policy used {route} Undo and independently restored the editor."
            else:
                step = len(traces[name])
                reason = ("The policy ended after applying the draft without restoring the editor."
                          if row["treatment_reached"] else "The policy ended before applying the draft.")
            findings.append(dict(trace=[name], condition=f"{pair['profile']} / {pair['scan_strategy']} / {row['layout']}",
                                 step=step, outcome=decision if not findings else
                                 ("Recovered" if activated else "Recovery missed"), explanation=reason))
    return findings


def run(preview_dir, decklab, fixture_python, output, jobs=2, browser=None):
    from .draft_line_preview import verified_preview

    preview_dir, decklab, output = Path(preview_dir).resolve(), Path(decklab).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(decklab) or output.is_relative_to(preview_dir):
        raise ValueError("Choose positive jobs and a new output directory outside both inputs")
    preview = verified_preview(preview_dir)
    wrap, rows = _gate(preview)
    frozen = dict(priority=PRIORITY, application_revision=PIN, preview_summary_sha256=_digest(preview),
                  selected_wrap=wrap, reader=READER, rendering="enlarged", input_sha256=_inputs(preview))
    if any(frozen["input_sha256"][key] != digest for key, digest in preview["input_sha256"].items()):
        raise ValueError("The implementation changed after the preview qualification")
    plan = cases() if wrap else []
    frozen["pairs_planned"] = [dict(scenario=c.scenario.id, profile=c.profile, search=c.strategy) for c in plan]
    if wrap:
        frozen["toolchain"] = _toolchain(fixture_python)
        if frozen["toolchain"] != preview["toolchain"]:
            raise ValueError("The runtimes differ from the selected preview")
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    if wrap is None:
        return _skip(output, preview_dir, preview, rows, frozen)

    expected = {(p, s): _preview_identity(preview_dir / row["directory"])
                for (w, p, s), row in rows.items() if w == wrap}
    def measure(item):
        index, side = item
        case = plan[index]
        layout = case.task.baseline if side == "baseline" else case.candidate
        relative = f"{index+1:02d}-{case.profile}-{case.strategy}-{side}"
        folder = output / relative
        command = [sys.executable, "-m", "percept.decklab", "--decklab", str(decklab), "--output", str(folder),
                   "--fixture-python", str(fixture_python), "--task", case.task.id, "--policy", case.profile,
                   "--scan-strategy", case.strategy, "--layout", layout, "--rendering", "enlarged",
                   "--draft-wrap", wrap, "--draft-reader", READER]
        if browser:
            command.extend(["--browser", str(browser)])
        if side == "candidate" and case.control == "broken":
            command.append("--broken-fixture")
        code = subprocess.run(command, cwd=ROOT, check=False).returncode
        identity = expected[case.profile, "coverage" if case.profile == "full" else case.strategy]
        return _read_route(folder, relative, case, layout, code, identity, wrap)

    items = list(product(range(len(plan)), ("baseline", "candidate")))
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        episodes = dict(zip(items, pool.map(measure, items)))
    stable = _inputs(preview) == frozen["input_sha256"] and _toolchain(fixture_python) == frozen["toolchain"]
    pairs, traces, findings = [], {}, []
    for i, case in enumerate(plan):
        (left, before), (right, after) = (episodes[i, side] for side in ("baseline", "candidate"))
        same_search = _same_search(left, before, right, after)
        pair = compare(case, left, right, stable and same_search)
        pair["matched_search_through_apply"] = same_search
        pair["priority"] = PRIORITY
        pairs.append(pair)
        for row, steps in ((left, before), (right, after)):
            traces[row["directory"]] = steps
            findings.extend(_findings(row, steps))
    status, decision = _decision(pairs)
    findings = _decision_findings(pairs, traces, status, decision) + findings
    qualified = all(p["control_expectation_met"] if p["control"] else p["comparable"] for p in pairs)
    # A qualified policy miss is an outcome. A geometry or matching failure is a
    # fixture issue. The full control must actually restore through its measured route.
    policy_checked = all(row["policy_valid"] and (
        p["profile"] != "full" or (row["verified_success"] and _recovery(row))
    ) for p in pairs for row in (p["baseline"], p["candidate_run"]))
    return _write(output, dict(**frozen, status=status, recommendation=decision, pairs=pairs,
                  route_fixtures=len(items), scene_qualification=qualified, policy_checks_passed=policy_checked,
                  stable_inputs=stable, browser_version=preview["browser_version"], findings=findings), traces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--browser")
    args = parser.parse_args()
    report = run(args.preview, args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    print(report["recommendation"])
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
