"""Run Percept's local browser perception and navigation benchmark."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess

from .benchmark_io import playwright_dependency
from .core import ROOT
from .decklab import PIN


def input_hashes():
    """Freeze experiment inputs and the validation and rendering of cited steps."""
    paths = [ROOT / "percept" / name for name in
             ("benchmark.py", "benchmark_io.py", "benchmark_worker.cjs", "core.py", "demo.py",
              "browser_adapter.py", "browser_policy.py", "decklab.py", "decklab_worker.cjs",
              "replay.py", "benchmark_report.py", "benchmark_viewer.html")]
    paths.append(ROOT / "contracts" / "validate_contracts.py")
    for pattern in ("percept/*_benchmark.py", "percept/*_scene.cjs", "contracts/*.schema.json", "contracts/personas/*.json"):
        paths.extend(sorted(ROOT.glob(pattern)))
    return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def save(path, data):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")


def passed(report):
    return report["scene_qualification"] is True and report["policy_checks_passed"] is True


def run_suite(decklab, browser, out, *, development_only=False):
    # Load each experiment through the same path used by the distribution.
    from . import (acquisition_benchmark, contrast_benchmark, cover_benchmark, navigation_benchmark,
                   overlay_benchmark, reading_benchmark, search_benchmark)
    from .benchmark_report import write_report

    if out.exists() or decklab.resolve() in (out.resolve(), *out.resolve().parents):
        raise ValueError("Choose a new evidence directory outside the DeckLab checkout")
    _, playwright = playwright_dependency(decklab)
    inputs = input_hashes()
    out.mkdir(parents=True, exist_ok=False)
    manifest = dict(format_version=1, created_utc=datetime.now(timezone.utc).isoformat(),
                    decklab_pin=PIN, playwright_core=playwright, python=platform.python_version(),
                    node=subprocess.check_output(["node", "--version"], timeout=10, text=True).strip(),
                    inputs_sha256=inputs, held_back_settings=cover_benchmark.COVER_SETTINGS,
                    overlay_settings=overlay_benchmark.OVERLAY_SETTINGS)
    save(out / "frozen-inputs.json", manifest)

    reports = {}

    def measure(name, module, **settings):
        print(f"Running {name}...", flush=True)
        reports[name] = module.run_benchmark(decklab, browser, out / name, **settings)
        row = reports[name]
        print(f"  Fixture qualified: {row['scene_qualification']}. "
              f"Policy evidence checks passed: {row['policy_checks_passed']}.", flush=True)

    for name, module in (("reading", reading_benchmark), ("cover", cover_benchmark),
                         ("acquisition", acquisition_benchmark), ("navigation", navigation_benchmark),
                         ("search", search_benchmark), ("contrast", contrast_benchmark),
                         ("overlay", overlay_benchmark)):
        measure(name, module)

    stable = input_hashes() == inputs
    qualified_controls = all(map(passed, reports.values()))
    if development_only:
        held_back_status = "Skipped in development mode"
    elif not stable:
        held_back_status = "Unopened because benchmark inputs changed"
    elif len({row["browser_version"] for row in reports.values()}) != 1:
        held_back_status = "Unopened because development browsers differed"
    elif not qualified_controls:
        held_back_status = "Unopened because development controls failed"
    else:
        held_back_status = "Measured with frozen inputs"
        measure("held-back-cover", cover_benchmark, held_back=True)
        stable = input_hashes() == inputs
        if stable:
            measure("held-back-overlay", overlay_benchmark, held_back=True)
    stable = stable and input_hashes() == inputs
    if not stable and "held-back-cover" in reports:
        held_back_status = "Inconclusive because benchmark inputs changed during the held-back run"
    versions = sorted({row["browser_version"] for row in reports.values()})
    summary = dict(format_version=1, development_only=development_only, stable_inputs=stable,
                   held_back_status=held_back_status, browser_versions=versions,
                   components={name: {k: row[k] for k in ("scene_qualification", "policy_checks_passed")}
                               for name, row in reports.items()})
    summary["benchmark_verified"] = (stable and len(versions) == 1 and "held-back-overlay" in reports
                                     and all(map(passed, reports.values())))
    write_report(out, reports, suite=summary)
    save(out / "summary.json", summary)
    print(f"{held_back_status}. Open {out / 'index.html'}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True, help="read-only source of pinned playwright-core")
    parser.add_argument("--browser", type=Path, help="optional Chromium executable (default: installed Chrome)")
    parser.add_argument("--output", type=Path, required=True, help="new directory for evidence and the offline report")
    parser.add_argument("--development-only", action="store_true", help="run the controls and keep the held-back fixture closed")
    args = parser.parse_args()
    try:
        summary = run_suite(args.decklab, args.browser, args.output.resolve(), development_only=args.development_only)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Benchmark failed: {exc}\n")
    if args.development_only:
        return 0 if (summary["stable_inputs"] and len(summary["browser_versions"]) == 1
                     and all(map(passed, summary["components"].values()))) else 1
    return 0 if summary["benchmark_verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
