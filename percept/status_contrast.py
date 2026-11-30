"""Compare two foreground colors on the enlarged status of a pinned DeckLab draft preview."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .benchmark_report import write_report
from .core import ROOT
from .decklab import LAYOUTS, PIN, SUITE
from .demo import BASELINE
from .matrix import rendering_verified
from .status_contrast_report import evaluate_pair
from .suite_matrix import _digest, _toolchain


def _input_hashes():
    files = [ROOT / "percept" / name for name in (
        "core.py", "demo.py", "browser_adapter.py", "browser_policy.py", "decklab.py", "decklab_worker.cjs",
        "reading_benchmark.py", "status_contrast.cjs", "status_contrast_report.py", "status_contrast.py",
        "benchmark_report.py", "benchmark_viewer.html", "matrix.py", "replay.py", "suite_matrix.py",
    )]
    files.append(ROOT / "contracts" / "personas" / f"{BASELINE}.json")
    files.extend(ROOT.glob("contracts/*.schema.json"))
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in sorted(files)}


def _fixture(folder, layout, returncode):
    envelope = json.loads((folder / "run.json").read_bytes())
    if not envelope.get("completed"):
        raise ValueError(f"The {layout} fixture could not finish. See {folder / 'run.json'}")
    case = json.loads((folder / SUITE / "summary.json").read_bytes())
    proof = case["treatment"]
    cleanup = envelope["cleanup"]
    checks = dict(
        source_pinned=envelope["source"]["pinned_archive_commit"] == PIN and envelope["source_changed_during_run"] is False,
        completed=returncode == 0 and envelope["completed"] is True and case["completed"] is True,
        fixture_removed=cleanup["complete"] is True and cleanup["fixture_temporary_data_removed"] is True,
        browser_closed=cleanup["browsers_closed"] is True and case["cleanup"]["contexts_closed"] is True,
        no_persistent_writes=case["milestones"].get("no_persistent_write_requested") is True
        and case["unexpected_write_requests"] == [],
        screenshot_free=not any(p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for p in folder.rglob("*")),
        retained_draft=case["milestones"].get("original_editor_preserved") is True,
        expected_count=case["fixture"]["expected_open_slots"] == case["milestones"].get("open_slots_observed") == 98,
        task_and_layout=case["task"] == "status-contrast" and case["layout"] == proof["layout"] == layout,
        verified_paint=proof["qualified"] is True and proof["native_geometry_preserved"] is True,
        verified_rendering=rendering_verified(case["rendering"], "enlarged"),
    )
    capture = json.loads((folder / SUITE / "status-capture.json").read_bytes())
    return dict(capture=capture, browser=case["browser_version"], qualified=all(checks.values()), checks=checks,
                playwright=case["playwright_core_version"], source_digest=envelope["source"]["digest"],
                native_start=_digest(json.loads((folder / SUITE / "suite-start.json").read_bytes())))


def run(decklab, output, fixture_python, browser=None):
    checkout = decklab.resolve(strict=True)
    out = output.absolute()
    if (out.resolve().is_relative_to(checkout) or
            any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (out, *out.parents))):
        raise ValueError("Choose a fresh directory outside DeckLab without directory links.")
    out.mkdir(parents=True, exist_ok=False)
    inputs, toolchain = _input_hashes(), _toolchain(fixture_python)
    layouts = LAYOUTS["status-contrast"]
    priority = "Choose the foreground that lets the reference reader support its answer on the enlarged preview."
    save(out / "frozen-inputs.json", dict(application_revision=PIN, priority=priority, layouts=layouts,
                                         rendering="enlarged", profile=BASELINE, toolchain=toolchain, input_sha256=inputs))
    records = {}
    for layout in layouts:
        folder = out / layout
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(checkout),
               "--fixture-python", str(fixture_python), "--task", "status-contrast", "--rendering", "enlarged",
               "--layout", layout, "--output", str(folder)]
        if browser:
            cmd.extend(["--browser", str(browser)])
        code = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        records[layout] = _fixture(folder, layout, code)
    stable = _input_hashes() == inputs and _toolchain(fixture_python) == toolchain
    matched = {field: bool(records[layouts[0]][field]) and len({r[field] for r in records.values()}) == 1
               for field in ("native_start", "source_digest", "playwright")}
    for record in records.values():
        record["qualified"] = record["qualified"] and stable and all(matched.values())
    report, traces = evaluate_pair(records)
    report.update(application_revision=PIN, unchanged_inputs=stable, matched_inputs=matched, priority=priority,
                  fixture_checks={layout: records[layout]["checks"] for layout in layouts},
                  playwright_core={layout: records[layout]["playwright"] for layout in layouts})
    component = out / "status-contrast"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    save(out / "summary.json", report)
    write_report(out, {component.name: report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="new directory for the fixtures and offline replay")
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--browser", help="optional Chromium executable")
    args = parser.parse_args()
    try:
        report = run(args.decklab, args.output, args.fixture_python, args.browser)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Status contrast comparison failed: {error}\n")
    print(f"Fixtures qualified = {report['scene_qualification']}. "
          f"Policy checks passed = {report['policy_checks_passed']}. Open {args.output / 'index.html'}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
