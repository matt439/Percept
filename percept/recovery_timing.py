"""Compare time-limited and persistent recovery in a browser scene and a pinned AuraDream gallery."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

from .auradream import PIN as AURADREAM_PIN
from .benchmark import passed, save
from .benchmark_io import playwright_dependency
from .benchmark_report import _component
from .core import ROOT
from .decklab import PIN as DECKLAB_PIN
from .demo import BASELINE
from .recovery_timing_plan import APP_SCHEDULES, CLOCK_RULE, EXPIRY_MS, PRIORITY, SCHEDULES, VARIANTS
from .suite_matrix import _toolchain


def _input_hashes():
    names = (
        "recovery_timing.py", "recovery_timing_plan.py", "timing_scene.py", "timing_scene.cjs", "timing_clock.cjs",
        "timing_app.py", "timing_app.cjs", "auradream.py", "auradream_server.py", "auradream_worker.cjs",
        "auradream_tasks.py", "auradream_capture.cjs", "auradream_viewport.cjs", "auradream_policy.py",
        "benchmark.py", "benchmark_io.py", "benchmark_worker.cjs", "benchmark_report.py", "suite_viewer.html",
        "decklab.py", "decklab_worker.cjs",
        "browser_adapter.py", "browser_policy.py", "cover_benchmark.py", "core.py", "demo.py", "replay.py",
        "suite_matrix.py", "step_evidence.py",
    )
    paths = [ROOT / "percept" / name for name in names]
    paths.extend(sorted(ROOT.glob("contracts/*.schema.json")))
    paths.append(ROOT / "contracts" / "personas" / f"{BASELINE}.json")
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}


def _pairs(rows, schedules):
    """Require complete, unique evidence for both variants of every declared schedule."""
    by_cell = {(row["schedule"], row["variant"]): row for row in rows}
    required = {(schedule, variant) for schedule in schedules for variant in VARIANTS}
    if len(rows) != len(by_cell) or set(by_cell) != required:
        raise ValueError("Missing, duplicated or unexpected timing trial")
    pairs = {}
    for schedule in schedules:
        timed, persistent = (by_cell[schedule, variant] for variant in VARIANTS)
        counts = []
        for row in (timed, persistent):
            count, step = row["looks_to_first_read"], row["first_read_step"]
            if type(row["verified_recovery"]) is not bool or (step is None) != (count is None):
                raise ValueError("Missing recovery or reading evidence")
            if step is not None and (type(step) is not int or step < 1 or type(count) is not int or count < 0):
                raise ValueError("Invalid first-reading measurements")
            counts.append(count)
        pairs[schedule] = {
            "timed_recovered": timed["verified_recovery"], "persistent_recovered": persistent["verified_recovery"],
            "timed_first_read_step": timed["first_read_step"], "persistent_first_read_step": persistent["first_read_step"],
            "looks_difference_persistent_minus_timed": counts[1] - counts[0] if None not in counts else None,
        }
    return pairs


def summarize(reports, stable):
    scene = reports["timing-scene"]
    app = reports.get("timing-app")
    same_browser = bool(app) and scene["browser_version"] == app["browser_version"]
    fixture_ok = bool(stable and same_browser and all(r["scene_qualification"] is True for r in reports.values()))
    evidence_ok = bool(app) and all(r["policy_checks_passed"] is True for r in reports.values())
    pairs = {name: _pairs(report["trials"], SCHEDULES if name == "timing-scene" else APP_SCHEDULES)
             for name, report in reports.items()}
    if not (fixture_ok and evidence_ok):
        choice = "Inconclusive. The required scene, application, or matched-input checks are incomplete."
    else:
        early, late = (pairs["timing-app"][name] for name in ("before", "delayed"))
        if early["persistent_recovered"] and early["timed_recovered"] and (
            late["persistent_recovered"] and not late["timed_recovered"]
        ):
            choice = ("Keep Restore available until used for this gallery task. Both lifetimes supported recovery "
                      "with observation at 1998 ms and input at 1999 ms. With observation delayed to 2001 ms, "
                      "only the persistent control supported verified recovery.")
        elif late["persistent_recovered"] == late["timed_recovered"]:
            choice = "The delayed gallery comparison showed no gain in verified recovery from persistence."
        else:
            choice = "The before-expiry and delayed outcomes do not support a general choice of lifetime."
    return dict(scene_qualification=fixture_ok, policy_checks_passed=evidence_ok, stable_inputs=stable,
                same_browser=same_browser, priority=PRIORITY, clock=CLOCK_RULE, expiry_ms=EXPIRY_MS,
                schedules=SCHEDULES, pairs=pairs, decision=choice)


def export(out, reports, result):
    intro = (f'<section><h2>Should gallery recovery stay available?</h2><p>{escape(result["decision"])}</p>'
             f'<p>{escape(CLOCK_RULE)}</p><p>The application comparison begins inside the lightbox on the '
             'requested binned image. The clock specifies a reproducible schedule for this policy.</p></section>')
    contents = [intro]
    for index, (name, report) in enumerate(reports.items(), 1):
        traces = json.loads((out / name / "projected-traces.json").read_bytes())
        section, steps = _component(name, report, traces, f"component-{index}")
        contents.extend((section, steps))
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    html = template.replace("<!-- APPLICATION -->", "Recovery timing").replace("<!-- REPORT -->", "".join(contents))
    (out / "index.html").write_text(html, encoding="utf-8")


def run(decklab, auradream, fixture_python, browser, output):
    from .timing_app import run_app
    from .timing_scene import run_scene

    out = output.absolute()
    checkouts = (decklab.resolve(strict=True), auradream.resolve(strict=True))
    if (any(out.resolve().is_relative_to(p) for p in checkouts) or
            any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (out, *out.parents))):
        raise ValueError("Choose a fresh evidence directory outside the application checkouts")
    module, version = playwright_dependency(decklab)
    inputs, toolchain = _input_hashes(), _toolchain(fixture_python)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "frozen-inputs.json", dict(application_revision=AURADREAM_PIN, playwright_source=DECKLAB_PIN,
         playwright_core=version, toolchain=toolchain, inputs_sha256=inputs, priority=PRIORITY, clock=CLOCK_RULE,
         expiry_ms=EXPIRY_MS, scene_schedules=SCHEDULES, app_schedules=APP_SCHEDULES, variants=VARIANTS,
         profile=BASELINE, app_start="native gallery Restore in the requested image's lightbox"))
    scene = run_scene(decklab, browser, out / "timing-scene")
    reports = {"timing-scene": scene}
    stable = _input_hashes() == inputs and _toolchain(fixture_python) == toolchain
    if passed(scene) and stable:
        reports["timing-app"] = run_app(auradream, fixture_python, module, browser, out / "timing-app")
        stable = _input_hashes() == inputs and _toolchain(fixture_python) == toolchain
    result = summarize(reports, stable)
    save(out / "summary.json", result)
    export(out, reports, result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path, help="checkout with the pinned playwright-core")
    parser.add_argument("--auradream", required=True, type=Path, help="checkout containing the pinned application")
    parser.add_argument("--fixture-python", default=sys.executable, type=Path, help="AuraDream development Python")
    parser.add_argument("--browser", type=Path, help="optional Chrome or Chromium executable")
    parser.add_argument("--output", required=True, type=Path, help="new directory for evidence and offline replay")
    args = parser.parse_args(argv)
    try:
        result = run(args.decklab, args.auradream, args.fixture_python, args.browser, args.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Timing comparison failed: {error}\n")
    print(result["decision"], f"Open {args.output / 'index.html'}")
    return 0 if passed(result) else 1


if __name__ == "__main__":
    raise SystemExit(main())
