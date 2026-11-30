"""Compare two positions for the visible label of DeckLab's focused Commander search field."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import escape
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .benchmark_report import _component
from .commander_field_evidence import read_episode
from .commander_field_scene import recheck_scene, run_scene
from .commander_keyboard import PROFILES, _inputs as keyboard_inputs, _read
from .core import ROOT
from .decklab import PIN
from .suite_matrix import _toolchain


LAYOUTS = ("heading", "beside")
PAIRS = {f"{profile}-{layout}": (profile, layout) for profile in PROFILES for layout in LAYOUTS}
PLAN = {**PAIRS, "covered-indicator": ("reference", "obscured"), "omitted-beside": ("full", "beside")}
PRIORITY = ("Preserve the full keyboard path from Build through typing Marwyn in the intended field "
            "and back to Build. Prefer a placement that gains a verified reference path and preserves full recovery.")


def inputs():
    hashes = keyboard_inputs()
    names = ["percept/commander_field.py", "percept/commander_field_evidence.py",
             "percept/commander_field_policy.py", "percept/commander_field_scene.py", "percept/commander_field_scene.cjs",
             "percept/commander_field_layout.cjs", "percept/benchmark_worker.cjs", "percept/benchmark_io.py",
             "percept/benchmark.py", "percept/step_evidence.py"]
    for name in names:
        hashes[name] = sha256((ROOT / name).read_bytes()).hexdigest()
    return hashes


def decision(runs, qualified):
    if not qualified or not all(row["policy_checked"] for row in runs.values()):
        return "The placement decision remains open because a required comparison or control failed qualification."
    def supported(layout):
        return {profile for profile in PROFILES if runs[f"{profile}-{layout}"]["verified_success"]}
    heading, beside = (supported(layout) for layout in LAYOUTS)
    if heading < beside:
        return "Place the label beside the field. It gains a verified keyboard path and preserves every path supported by the heading."
    if beside < heading:
        return "Place the label in the heading. It gains a verified keyboard path and preserves every path supported beside the field."
    if heading == beside:
        return "The two placements support the same tested keyboard paths. This completion requirement gives no reason to prefer one."
    return "The layouts trade keyboard paths. Choose according to which profile must complete the task."


def findings_for(name, row, steps):
    if not steps:
        return []
    events = {
        "build": ("Activated Build", "The projected button had the focus ring. Enter activated Build."),
        "find": ("Opened Commander search", "Enter activated the focused Find commanders button."),
        "type": ("Typed Marwyn", "The association linked the read label to the visibly focused field. The native query matched."),
        "clear": ("Cleared Marwyn", "The first Escape emptied the focused search field and left its sheet open."),
        "escape": ("Closed the search sheet", "Escape reached search and focus returned to Build."),
        "return": ("Verified the return", "The policy read Build with its focus indicator. The editor matched its starting state."),
        "focus": ("Saw the textbox focus indicator", "A textbox in this projected view has the sampled focus ring."),
        "covered": ("Rejected Enter", "The outline was covered. Build remained physically focused and the browser received no key."),
        "last": ("Final projected step", row["description"]),
    }
    citations = row["citations"]
    grouped = {}
    for key, value in citations.items():
        if key in events:
            grouped[key, value] = events[key]
    for key in ("label", "first_label"):
        readings = citations.get(key, [])
        for number in readings:
            group = ("label", number)
            if key == "label" and group not in grouped:
                grouped[group] = ("Label used for typing", "This reading supported the association at the typing step.")
            if key == "first_label":
                if len(readings) > 1 and number < max(readings):
                    grouped[group] = ("Read part of the label", "A later look supplied the remaining word.")
                else:
                    grouped[group] = ("Completed the label reading",
                                      f'The observations supported “Commander search” after {row["first_label_looks"]} paid looks.')
    return [dict(condition=f"{row['profile']} · {name}", outcome=title, explanation=reason, trace=[name], step=number)
            for (_, number), (title, reason) in sorted(grouped.items(), key=lambda item: item[0][1])]


def collect(root):
    manifest, exits = _read(root / "frozen-inputs.json"), _read(root / "fixture-exits.json")
    plan = {name: list(cell) for name, cell in PLAN.items()}
    if (manifest["application_revision"] != PIN or manifest["episodes"] != plan or manifest["priority"] != PRIORITY
            or exits["returncodes"].keys() != PLAN.keys()):
        raise ValueError("Saved inputs differ from the Commander field comparison")
    scene, scene_steps = recheck_scene(root / "scene")
    rows, traces, findings = {}, {}, []
    for name, (profile, layout) in PLAN.items():
        row, steps = read_episode(root / name, profile, layout, exits["returncodes"][name], omitted=name == "omitted-beside")
        rows[name], traces[name] = row, steps
        findings.extend(findings_for(name, row, steps))
    stable = (manifest["input_sha256"] == exits["input_sha256_after"]
              and manifest["toolchain"] == exits["toolchain_after"])
    browsers = {row["browser"] for row in rows.values()} | {scene["browser_version"]}
    comparable = all(rows[f"{p}-heading"]["start"] is not None
                     and rows[f"{p}-heading"]["start"] == rows[f"{p}-beside"]["start"]
                     and rows[f"{p}-heading"]["fixed_sheet"] is not None
                     and rows[f"{p}-heading"]["fixed_sheet"] == rows[f"{p}-beside"]["fixed_sheet"] for p in PROFILES)
    qualified = (stable and comparable and len(browsers) == 1 and None not in browsers
                 and scene["scene_qualification"] and scene["policy_checks_passed"]
                 and all(rows[name]["fixture_qualified"] for name in (*PAIRS, "covered-indicator"))
                 and rows["omitted-beside"]["omission_detected"])
    report = dict(application_revision=PIN, priority=PRIORITY, inputs_unchanged=stable, matched_pairs=comparable,
                  scene_qualification=qualified, policy_checks_passed=all(row["policy_checked"] for row in rows.values()),
                  browser_version=", ".join(sorted(value for value in browsers if value)) or "unavailable",
                  decision=decision(rows, qualified), runs=rows, findings=findings)
    report["first_label_looks_difference_beside_minus_heading"] = {}
    for profile in PROFILES:
        costs = [rows[f"{profile}-{layout}"].get("first_label_looks") for layout in LAYOUTS]
        report["first_label_looks_difference_beside_minus_heading"][profile] = (
            costs[1] - costs[0] if qualified and None not in costs else None)
    return report, traces, scene, scene_steps


def export(output, report, traces, scene, scene_steps):
    section, steps = _component("Commander keyboard paths", report, traces, "field")
    calibration, probes = _component("Two textboxes", scene, scene_steps, "association")
    intro = (f'<section><h2>Where should the Commander search label appear?</h2><p>{escape(report["decision"])}</p>'
             f'<p>{escape(PRIORITY)}</p><ul>')
    for profile in PROFILES:
        outcomes = []
        for layout in LAYOUTS:
            row = report["runs"][f"{profile}-{layout}"]
            outcome = ("completed" if row["verified_success"] else "missed") if row["policy_checked"] else "unverified"
            outcomes.append(f"{layout} {outcome}")
        intro += f"<li>{escape(profile)} · {escape(', '.join(outcomes))}</li>"
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    output.mkdir(parents=True, exist_ok=False)
    path = output / "index.html"
    path.write_text(template.replace("<!-- APPLICATION -->", "DeckLab Commander field")
                    .replace("<!-- REPORT -->", intro + "</ul></section>" + section + calibration + steps + probes, 1),
                    encoding="utf-8")
    print(f"{report['decision']} Open {path}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


def run(args):
    root, checkout = args.output.absolute(), args.decklab.resolve(strict=True)
    if (args.jobs < 1 or root.resolve().is_relative_to(checkout)
            or any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (root, *root.parents))):
        raise ValueError("Choose a positive job count and a fresh directory outside the DeckLab checkout")
    hashes, toolchain = inputs(), _toolchain(args.fixture_python)
    root.mkdir(parents=True, exist_ok=False)
    save(root / "frozen-inputs.json", dict(application_revision=PIN, priority=PRIORITY, episodes=PLAN,
                                          input_sha256=hashes, toolchain=toolchain))
    run_scene(checkout, root / "scene", args.browser)
    scene, _ = recheck_scene(root / "scene")
    if not scene["scene_qualification"] or not scene["policy_checks_passed"]:
        raise ValueError("The two-textbox scene failed the association checks")
    def measure(name):
        profile, layout = PLAN[name]
        command = [sys.executable, "-m", "percept.decklab", "--decklab", str(checkout), "--fixture-python",
                   str(args.fixture_python), "--task", "commander-field", "--policy", profile, "--layout",
                   layout, "--output", str(root / name)]
        if args.browser:
            command.extend(("--browser", str(args.browser)))
        if name == "omitted-beside":
            command.append("--broken-fixture")
        return name, subprocess.run(command, cwd=ROOT, check=False).returncode
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        codes = dict(pool.map(measure, PLAN))
    save(root / "fixture-exits.json", dict(returncodes=codes, input_sha256_after=inputs(),
                                          toolchain_after=_toolchain(args.fixture_python)))
    result = collect(root)
    save(root / "matrix.json", result[0])
    return export(root / "replay", *result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview")
    live = commands.add_parser("run")
    live.add_argument("--decklab", type=Path, required=True)
    live.add_argument("--fixture-python", default=sys.executable)
    live.add_argument("--browser", type=Path)
    live.add_argument("--jobs", type=int, default=1)
    live.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("replay")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "preview":
        print(PRIORITY)
        print("Qualify the two-textbox scene, then run six fresh fixtures.")
        print("\n".join(PLAN))
        return 0
    try:
        if args.command == "run":
            return run(args)
        result = collect(args.evidence)
        if result[0] != _read(args.evidence / "matrix.json"):
            raise ValueError("Saved Commander field matrix differs from the rechecked evidence")
        return export(args.output, *result)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Commander field {args.command} failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
