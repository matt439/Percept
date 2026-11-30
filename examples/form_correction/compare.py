"""Compare correction-message placements on the external stock-location form."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import platform
import subprocess

from percept.benchmark import save
from percept.benchmark_io import SceneWorker, playwright_dependency
from percept.benchmark_report import _component
from percept.browser_adapter import BrowserAdapter
from percept.core import ROOT
from percept.demo import BASELINE, run
from percept.focused_edit import FocusedEditBrowser

from .evidence import evaluate, fixed_geometry
from .policy import FormCorrectionPolicy


PACKAGE = Path(__file__).resolve().parent
COMPONENT = "form-correction"
PRIORITY = ("Keep an already valid edit and save the corrected pair after reload, "
            "under both field assignments and both search profiles.")
LAYOUTS = ("above", "beside")
CASES = {
    f"{profile}-{invalid}-{layout}": (profile, invalid, layout, None)
    for invalid in ("bay", "zone") for profile in ("reference", "full") for layout in LAYOUTS
}
for probe in ("wrong-field", "false-stop"):
    CASES[probe] = ("full", "bay", "beside", probe)


class FormAdapter(FocusedEditBrowser, BrowserAdapter):
    @staticmethod
    def matches_target(chunk):
        return False

    def evaluate(self, report, proof=None):
        # Persistence is tested by the trusted runner after the terminal observation.
        return {}


def inputs():
    files = {name: PACKAGE / name for name in ("form.html", "worker.cjs", "compare.py", "policy.py", "evidence.py")}
    for name in ("benchmark_io.py", "benchmark_worker.cjs", "benchmark_report.py", "suite_viewer.html",
                 "core.py", "demo.py", "browser_policy.py", "browser_adapter.py", "focused_edit.py",
                 "navigation_benchmark.py", "task_evidence.py", "step_evidence.py", "replay.py", "decklab_worker.cjs"):
        files["percept/" + name] = ROOT / "percept" / name
    for pattern in ("contracts/*.schema.json", "contracts/personas/*.json"):
        for path in ROOT.glob(pattern):
            files[path.relative_to(ROOT).as_posix()] = path
    return {key: sha256(path.read_bytes()).hexdigest() for key, path in files.items()}


def plan():
    return dict(priority=PRIORITY, cases={name: list(case) for name, case in CASES.items()},
                profile=BASELINE, seed=0, held_back="zone")


def decision(qualified, checked, rows):
    if not (qualified and checked):
        return "The comparison is inconclusive. A fixture, matched input or evidence check failed."
    verified = [layout for layout in LAYOUTS
                if all(rows[name]["verified_success"] for name, case in CASES.items()
                       if case[2] == layout and case[3] is None)]
    if len(verified) == 2:
        return "Both placements preserved the valid edit and saved the corrected pair in all four required paths."
    if verified:
        where = "beside the invalid field" if verified == ["beside"] else "above the form"
        return f"Place the correction {where}. Only this placement preserved and saved both edits on every required path."
    return "Neither placement met the requirement to preserve and save the edits across all four paths."


def reload_finding(state):
    fields, stored = state["values"], state["stored"]
    description = f"After reload the fields showed Bay {fields['bay']} and Zone {fields['zone']}."
    if fields != stored:
        description += f" Storage held Bay {stored['bay']} and Zone {stored['zone']}."
    return description


def looks_difference(above, beside):
    first, second = above["looks_to_reason"], beside["looks_to_reason"]
    if None in (first, second) or not (above["checked"] and beside["checked"]):
        return None
    return second - first


def collect(manifest, witness, traces):
    if manifest["plan"] != plan() or set(witness["cases"]) != CASES.keys() or set(traces) != CASES.keys():
        raise ValueError("The measured form conditions differ from the declared comparison")
    rows, findings = {}, []
    report_save_path = "percept/task_evidence.py" in manifest["input_sha256"]
    for name, (profile, invalid, layout, probe) in CASES.items():
        row = evaluate(witness["cases"][name], traces[name], invalid, layout, profile, probe)
        rows[name] = row

        def cite(step, title, reason):
            findings.append(dict(condition=name, outcome=title, explanation=reason, trace=[name], step=step))

        if row["rejected"]:
            cite(row["submit_steps"][0], "First submission rejected", "Save received the click while the draft contained an invalid value.")
        if row["reason_step"]:
            cite(row["reason_step"], "Correction visible in the projected view",
                 f"The complete field name and replacement appeared together after {row['looks_to_reason']} paid looks.")
        for step, target, value in row["edits"]:
            cite(step, f"Edited {target.title()}", f"The focused field received {value} as native input.")
        if report_save_path and row["save_read_step"]:
            cite(row["save_read_step"], "Read Save after editing",
                 "The complete label appeared on the measured Save button after the field edit.")
        persisted = reload_finding(witness["cases"][name]["reloaded"])
        if row["verified_success"]:
            cite(row["save_action_step"], "Corrected pair saved", persisted)
        else:
            cite(row["final_step"], "No verified save" if row["checked"] else "Evidence check failed", persisted)
        if not report_save_path:
            # Preserve the recorded summary and portable HTML for earlier frozen comparisons.
            del row["save_read_step"], row["save_action_step"]
    stable = witness["input_sha256_after"] == manifest["input_sha256"]
    matched, differences = {}, {}
    for profile in ("reference", "full"):
        for invalid in ("bay", "zone"):
            names = [f"{profile}-{invalid}-{layout}" for layout in LAYOUTS]
            a, b = (witness["cases"][n] for n in names)
            before, after = (r["probe"]["rejected"] for r in (a, b))
            initial_views = [traces[n][0]["view"] for n in names]
            matched[f"{profile}-{invalid}"] = (
                a["initial"] == b["initial"] and initial_views[0] == initial_views[1]
                and before["focus"] == after["focus"] and before["values"] == after["values"]
                and before["message"] == after["message"] and fixed_geometry(before) == fixed_geometry(after)
                and all(before["geometry"]["message"][k] == after["geometry"]["message"][k]
                        for k in ("width", "height")))
            differences[f"{profile}-{invalid}"] = looks_difference(*(rows[n] for n in names))
    browsers = {r["browser"] for r in witness["cases"].values()}
    qualified = (stable and all(matched.values()) and len(browsers) == 1
                 and all(r["qualified"] for r in rows.values()))
    checked = all(r["checked"] for r in rows.values())
    if not qualified:
        differences = dict.fromkeys(differences)
    return dict(priority=PRIORITY, scene_qualification=qualified, policy_checks_passed=checked,
                inputs_unchanged=stable, matched_pairs=matched, browser_version=", ".join(sorted(browsers)),
                decision=decision(qualified, checked, rows), runs=rows, findings=findings,
                looks_to_reason_beside_minus_above=differences)


def export(target, summary, traces):
    section, steps = _component(COMPONENT, summary, traces, "form")
    template = (ROOT / "percept/suite_viewer.html").read_text(encoding="utf-8")
    outcomes = []
    for key, delta in summary["looks_to_reason_beside_minus_above"].items():
        above, beside = (summary["runs"][f"{key}-{layout}"] for layout in LAYOUTS)
        counts = [str(row["looks_to_reason"]) if row["looks_to_reason"] is not None else "unread"
                  for row in (above, beside)]
        outcomes.append(f"<li>{escape(key)} · Above {counts[0]} · Beside {counts[1]}"
                        + (f" · Difference {delta:+d}" if delta is not None else "") + "</li>")
    lead = (f"<section><h2>Where should the correction appear?</h2><p>{escape(summary['decision'])}</p>"
            f"<p>{escape(PRIORITY)}</p><h3>Paid looks to the first complete correction</h3><ul>"
            + "".join(outcomes) + "</ul></section>")
    with target.open("x", encoding="utf-8") as page:
        page.write(template.replace("<!-- APPLICATION -->", "Stock location")
                   .replace("<!-- REPORT -->", lead + section + steps, 1))


def read(path):
    return json.loads(path.read_bytes())


def recheck(root):
    suite = root / COMPONENT
    traces = read(suite / "projected-traces.json")
    report = collect(read(root / "frozen-inputs.json"), read(suite / "private-witness.json"), traces)
    if report != read(suite / "summary.json"):
        raise ValueError("The saved form summary differs from its browser witnesses and projected steps")
    return report, traces


def measure(args):
    module, version = playwright_dependency(args.decklab)
    root = args.output.resolve()
    if root.is_relative_to(args.decklab.resolve()):
        raise ValueError("Choose a new output directory outside the DeckLab checkout")
    root.mkdir(parents=True, exist_ok=False)
    suite = root / COMPONENT
    suite.mkdir()
    manifest = dict(plan=plan(), input_sha256=inputs(), playwright_core=version, python=platform.python_version(),
                    node=subprocess.check_output(["node", "--version"], text=True, timeout=10).strip())
    save(root / "frozen-inputs.json", manifest)
    worker = SceneWorker(str(PACKAGE / "worker.cjs"), module, args.browser)
    if not args.browser:
        worker.command.append("")
    worker.command.append(str(ROOT))
    cases, traces = {}, {}
    with worker:
        for name, (profile, invalid, layout, control) in CASES.items():
            opened = worker.request("start", layout=layout, invalid=invalid)
            try:
                trial = run(FormAdapter(worker.request), BASELINE, full_view=profile == "full",
                            policy=FormCorrectionPolicy(control))
                final, reloaded = worker.request("inspect"), worker.request("reload")
            finally:
                closed = worker.request("finish")
            cases[name] = dict(**opened, final=final, reloaded=reloaded, disposed=closed["disposed"])
            traces[name] = trial["trace"]
    witness = dict(cases=cases, input_sha256_after=inputs())
    save(suite / "private-witness.json", witness)
    save(suite / "projected-traces.json", traces)
    summary = collect(manifest, witness, traces)
    save(suite / "summary.json", summary)
    return recheck(root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview")
    live = commands.add_parser("run")
    live.add_argument("--decklab", type=Path, required=True)
    live.add_argument("--browser", type=Path)
    live.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("replay")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "preview":
        print(PRIORITY)
        print("\n".join(CASES))
        return 0
    if args.command == "run":
        report, traces = measure(args)
    else:
        report, traces = recheck(args.evidence)
        args.output.mkdir(parents=True, exist_ok=False)
    export(args.output / "index.html", report, traces)
    print(report["decision"])
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
