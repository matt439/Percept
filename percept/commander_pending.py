"""Compare keeping or clearing the previous Commander rows during a query change."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import escape
from pathlib import Path
import shutil
import subprocess
import sys

from .benchmark import save
from .benchmark_report import _component
from .core import ROOT
from .decklab import PIN
from .matrix import fingerprint
from .suite_matrix import _read, _toolchain


LAYOUTS = ("keep-clickable", "clear")
PROFILES = ("reference", "full")
CONDITIONS = (("immediate", "Marwyn"), ("delayed", "Marwyn"),
              ("out-of-order", "Marwyn"), ("delayed", "Azami"))
PRIORITY = ("Preserve correct selections through the observed field. If the named searches tie, "
            "prefer a layout that prevents the delayed first-available-row probe opening the old card. "
            "Report discovery cost separately.")
PLAN = {f"{schedule}-{target.lower()}-{profile}-{layout}":
        dict(schedule=schedule, target=target, profile=profile, layout=layout, selection="named")
        for schedule, target in CONDITIONS for profile in PROFILES for layout in LAYOUTS}
for layout in LAYOUTS:
    PLAN[f"first-available-{layout}"] = dict(schedule="delayed", target="Marwyn", profile="full",
                                           layout=layout, selection="first-available")


def inputs():
    hashes = fingerprint()
    for name in ("commander_pending.py", "commander_pending.cjs", "commander_pending_policy.py",
                 "commander_pending_evidence.py", "commander_correction_policy.py", "commander_correction_evidence.py",
                 "commander_correction_checks.py", "focused_edit.py", "pending_schedules.py", "suite_matrix.py",
                 "navigation_benchmark.py", "step_evidence.py", "replay.py", "benchmark_report.py", "suite_viewer.html"):
        hashes[f"percept/{name}"] = sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
    return hashes


def recommendation(pairs, probes, qualified):
    if not qualified:
        return "The Commander comparison is inconclusive."
    paths = {layout: {name for name, p in pairs.items() if p[layout]} for layout in LAYOUTS}
    keep, clear = (paths[layout] for layout in LAYOUTS)
    if keep < clear:
        return "Clear cached rows on correction. This preserves the working named selections and gains a correct selection."
    if clear < keep:
        return "Keep the cached rows clickable. This preserves the working named selections and gains a correct selection."
    if keep != clear:
        return "The layouts preserve different named selections. The required Commander path determines which to keep."
    missing = sorted(set(pairs) - keep)
    if not keep:
        return ("Neither layout demonstrated a required named selection. "
                "The first-available probe alone cannot establish a working named search.")
    limits = (" The named search remained incomplete for " + ", ".join(missing) + ".") if missing else ""
    if probes == {"keep-clickable": "previous", "clear": "requested"}:
        return ("Clear cached rows on correction. Both layouts support the same named searches, "
                "and clearing prevents the first-available-row probe from opening the previous card." + limits)
    return "Both layouts preserve the same named selections. The measured probe gives no preference." + limits


def collect(root):
    from .commander_pending_evidence import read_episode
    from .pending_schedules import CHECKPOINTS, SCHEDULES
    from .pending_search import recheck_scene
    manifest, exits = (_read(root / name) for name in ("frozen-inputs.json", "fixture-exits.json"))
    if (manifest["application_revision"] != PIN or manifest["episodes"] != PLAN or manifest["priority"] != PRIORITY
            or manifest["schedules"] != SCHEDULES or manifest["checkpoints"] != list(CHECKPOINTS)
            or set(exits["returncodes"]) != PLAN.keys()):
        raise ValueError("Unexpected frozen Commander comparison")
    scene, _ = recheck_scene(root / "scene")
    rows, traces, findings = {}, {}, []
    for key, condition in PLAN.items():
        row, steps = read_episode(root / key, condition, exits["returncodes"][key])
        rows[key], traces[key] = row, steps
        for number, outcome, explanation in row["findings"]:
            findings.append(dict(condition=key, outcome=outcome, explanation=explanation, step=number, trace=[key]))
    pairs = {}
    for schedule, target in CONDITIONS:
        for profile in PROFILES:
            name = f"{schedule}-{target.lower()}-{profile}"
            keep, clear = (rows[f"{name}-{layout}"] for layout in LAYOUTS)
            first, second = keep["first_read_looks"], clear["first_read_looks"]
            matched = keep["start_sha256"] == clear["start_sha256"]
            pairs[name] = {"matched": matched, "keep-clickable": keep["verified_success"],
                           "clear": clear["verified_success"], "first_read_looks_clear_minus_keep":
                           second - first if matched and None not in (first, second) else None}
    browsers = {r["browser_version"] for r in rows.values()} | {scene["browser_version"]}
    stable = manifest["input_sha256"] == exits["input_sha256_after"] and manifest["toolchain"] == exits["toolchain_after"]
    qualified = (stable and len(browsers) == 1 and scene["scene_qualification"] and scene["policy_checks_passed"]
                 and all(r["fixture_qualified"] for r in rows.values()) and all(p["matched"] for p in pairs.values()))
    checked = all(r["policy_checked"] for r in rows.values())
    probes = {}
    for layout in LAYOUTS:
        row = rows[f"first-available-{layout}"]
        probes[layout] = ("requested" if row["verified_success"] else "previous" if row["opened"] else "missed")
    qualified &= rows["first-available-keep-clickable"]["start_sha256"] == rows["first-available-clear"]["start_sha256"]
    report = dict(application_revision=PIN, browser_version=", ".join(sorted(browsers)), priority=PRIORITY,
                  inputs_unchanged=stable, scene_qualification=qualified, policy_checks_passed=checked,
                  runs=rows, pairs=pairs, first_available_probe=probes, findings=findings,
                  decision=recommendation(pairs, probes, qualified and checked))
    return report, traces


def export(output, report, traces):
    section, steps = _component("Commander search", report, traces, "commander")
    rows = []
    for name in report["pairs"]:
        cells = []
        for layout in LAYOUTS:
            row = report["runs"][f"{name}-{layout}"]
            if row["opened"]:
                result = f'{row["opened"]} at {row["click_ms"]} ms'
            else:
                result = "No card opened"
            cost = row["first_read_looks"]
            cells.append(f'<td>{escape(result)} · {str(cost) + " looks to reading" if cost is not None else "target unread"}</td>')
        rows.append(f'<tr><th scope="row">{escape(name)}</th>{"".join(cells)}</tr>')
    intro = (f'<section><h2>Should earlier Commander results stay clickable?</h2><p>{escape(report["decision"])}</p>'
             f'<p>{escape(PRIORITY)}</p><p>Times are virtual milliseconds from the corrected query. '
             'The first-available probe uses a separate policy that activates the first visible ranked card.</p>'
             '<div class="table-wrap"><table><thead><tr><th>Named search</th><th>Kept clickable</th><th>Cleared</th>'
             '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></section>')
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    output.mkdir(parents=True, exist_ok=False)
    path = output / "index.html"
    path.write_text(template.replace("<!-- APPLICATION -->", "Pending Commander search")
                    .replace("<!-- REPORT -->", intro + section + steps, 1), encoding="utf-8")
    print(f"{report['decision']} Open {path}", flush=True)
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


def run(args):
    from .pending_search import recheck_scene
    from .pending_schedules import CHECKPOINTS, SCHEDULES
    root, checkout = args.output.resolve(), args.decklab.resolve(strict=True)
    if args.jobs < 1 or root.is_relative_to(checkout):
        raise ValueError("Choose positive --jobs and a new output directory outside the DeckLab checkout")
    root.mkdir(parents=True, exist_ok=False)
    toolchain = _toolchain(args.fixture_python)
    save(root / "frozen-inputs.json", dict(application_revision=PIN, episodes=PLAN, priority=PRIORITY,
         input_sha256=inputs(), toolchain=toolchain, schedules=SCHEDULES, checkpoints=CHECKPOINTS))
    if args.scene:
        source = args.scene.resolve(strict=True) / "pending-search"
        folder = root / "scene" / "pending-search"
        folder.mkdir(parents=True)
        for name in ("frozen-inputs.json", "private-witness.json", "projected-traces.json", "summary.json"):
            shutil.copyfile(source / name, folder / name)
    else:
        cmd = [sys.executable, "-m", "percept.pending_search", "--decklab", str(checkout), "--output", str(root / "scene")]
        if args.browser:
            cmd.extend(["--browser", args.browser])
        subprocess.run(cmd, cwd=ROOT, check=True)
    scene, _ = recheck_scene(root / "scene")
    if not (scene["scene_qualification"] and scene["policy_checks_passed"] and scene["schedules"] == SCHEDULES):
        raise ValueError("The two-query scene did not qualify these response schedules")

    def measure(name):
        condition = PLAN[name]
        command = [sys.executable, "-m", "percept.decklab", "--decklab", str(checkout), "--fixture-python",
                   args.fixture_python, "--task", "commander-pending", "--policy", condition["profile"],
                   "--layout", condition["layout"], "--pending-schedule", condition["schedule"], "--pending-target",
                   condition["target"], "--pending-selection", condition["selection"], "--output", str(root / name)]
        if args.browser:
            command.extend(["--browser", args.browser])
        return name, subprocess.run(command, cwd=ROOT, check=False).returncode

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        codes = dict(pool.map(measure, PLAN))
    save(root / "fixture-exits.json", dict(returncodes=codes, input_sha256_after=inputs(),
                                          toolchain_after=_toolchain(args.fixture_python)))
    report, traces = collect(root)
    save(root / "matrix.json", report)
    return export(root / "replay", report, traces)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview")
    live = commands.add_parser("run")
    live.add_argument("--decklab", required=True, type=Path)
    live.add_argument("--fixture-python", default=sys.executable)
    live.add_argument("--output", required=True, type=Path)
    live.add_argument("--scene", type=Path, help="reuse and recheck an existing two-query scene measurement")
    live.add_argument("--jobs", type=int, default=1)
    live.add_argument("--browser")
    replay = commands.add_parser("replay")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "preview":
        print(PRIORITY)
        print("\n".join(PLAN))
        return 0
    try:
        if args.command == "run":
            return run(args)
        report, traces = collect(args.evidence)
        if report != _read(args.evidence / "matrix.json"):
            raise ValueError("Saved Commander matrix differs from the rechecked evidence")
        return export(args.output, report, traces)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Commander pending search failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
