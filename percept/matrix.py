"""Run and judge screenshot-free DeckLab episodes in fresh fixtures."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys

from .core import ROOT
from .decklab import PIN, SCAN_STRATEGIES, SUITE

PROFILES = ("full", "reference", "narrow")
LAYOUTS = ("native", "raised-undo")
INPUTS = ("percept/core.py", "percept/demo.py", "percept/browser_policy.py",
          "percept/decklab_worker.cjs", "percept/decklab.py", "percept/matrix.py",
          "contracts/action.schema.json", "contracts/action-result.schema.json",
          "contracts/persona.schema.json", "contracts/view.schema.json",
          "contracts/personas/attentive-foveated-baseline.json", "contracts/personas/narrow-field-only.json")


def fingerprint():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


def evaluate_pair(native, raised):
    """Do not turn a censored look count or missing oracle into a performance delta."""
    plain, moved = native.get("undo_box"), raised.get("undo_box")
    manipulation_verified = bool(plain and moved and all(
        abs(moved[k] - plain[k] - (-300 if k == "y" else 0)) < 1
        for k in ("x", "y", "width", "height")))
    comparable = bool(native["qualified"] and raised["qualified"] and manipulation_verified)
    n, r = native.get("looks_before_undo"), raised.get("looks_before_undo")
    return dict(comparable=comparable, manipulation_verified=manipulation_verified,
                native_success=native.get("success"), raised_success=raised.get("success"),
                observed_look_delta=(r-n if comparable and n is not None and r is not None else None))


def read_run(path, layout, profile, code, task="marwyn", scan_strategy="coverage"):
    row = dict(task=task, layout=layout, profile=profile, scan_strategy=scan_strategy,
               returncode=code, qualified=False)
    try:
        envelope = json.loads((path / "run.json").read_text(encoding="utf-8"))
        case = json.loads((path / SUITE / "summary.json").read_text(encoding="utf-8"))
        treatment = case.get("undo_treatment", {})
        evaluation = case["policy"]["evaluation"]
        metrics = case["policy"]["metrics"]
        raw_images = any(p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
                         for p in path.rglob("*"))
        proof = (code == 0 and envelope["completed"] and envelope["cleanup"]["complete"]
                 and envelope["cleanup"]["fixture_temporary_data_removed"]
                 and envelope["source"]["pinned_archive_commit"] == PIN
                 and case["task"] == task and case["layout"] == layout and case["policy"]["profile"] == profile
                 and case["policy"].get("scan_strategy") == scan_strategy
                 and case["milestones"]["no_persistent_write_requested"] and not raw_images)
        if task == "csv-guidance":
            milestones = case["milestones"]
            proof = (proof and milestones["empty_collection_verified"] is True
                     and milestones["download_requested"] is False and milestones["file_picker_opened"] is False)
            row.update(disclosure_opened=evaluation["disclosure_opened"], template_visible=evaluation["template_visible"],
                       set_code_supported=evaluation["set_code_supported"],
                       collector_number_supported=evaluation["collector_number_supported"],
                       template_observation_supported=evaluation["template_observation_supported"],
                       scroll_attempts=metrics["scroll_attempts"], scrolls_applied=metrics["scrolls_applied"])
        else:
            row.update(answer_correct=evaluation["answer_correct"], applied=evaluation["applied"],
                       restored=evaluation["restored"], undo_box=treatment.get("after"),
                       looks_before_undo=metrics["looks_before_target_read"])
        row.update(qualified=bool(proof), success=evaluation["verified_success"], looks=metrics["looks"])
    except (OSError, KeyError, ValueError, TypeError) as exc:
        row["evidence_error"] = type(exc).__name__
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--fixture-python", default=sys.executable)
    parser.add_argument("--browser")
    parser.add_argument("--task", choices=("marwyn", "csv-guidance"), default="marwyn")
    parser.add_argument("--scan-strategy", choices=SCAN_STRATEGIES, default="coverage",
                        help="Undo search strategy for the Marwyn comparison")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.task == "csv-guidance" and args.scan_strategy != "coverage":
        parser.error("Alternate scan strategies are only available for marwyn")
    out = args.output.absolute()
    source = args.decklab.resolve()
    if source in (out.resolve(), *out.resolve().parents):
        parser.error("Use an output directory outside DeckLab")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (out,*out.parents)):
        parser.error("Do not use linked evidence directories")
    if out.exists():
        parser.error("Choose a fresh directory for the paired experiment")
    out.mkdir(parents=True)
    start = fingerprint()
    rows = []
    layouts = LAYOUTS if args.task == "marwyn" else ("native",)
    for layout, profile in itertools.product(layouts, PROFILES):
        case = out / f"{layout}-{profile}"
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(source),
               "--fixture-python", args.fixture_python, "--output", str(case),
               "--task", args.task, "--policy", profile, "--layout", layout,
               "--scan-strategy", args.scan_strategy]
        if args.browser:
            cmd += ["--browser", args.browser]
        # Each worker owns and enforces the fixture timeout and process cleanup.
        code = subprocess.run(cmd, cwd=ROOT, check=False).returncode
        rows.append(read_run(case, layout, profile, code, args.task, scan_strategy=args.scan_strategy))
    stable = start == fingerprint()
    completeness = stable and all(r["qualified"] for r in rows)
    report = dict(task=args.task, scan_strategy=args.scan_strategy, pinned_decklab=PIN, input_sha256=start,
                  unchanged_inputs=stable, qualified_matrix=completeness, runs=rows)
    if args.task == "marwyn":
        lookup = {(r["layout"],r["profile"]): r for r in rows}
        report["pairs"] = {p: evaluate_pair(lookup["native",p],lookup["raised-undo",p]) for p in PROFILES}
        completeness = report["qualified_matrix"] = completeness and report["pairs"]["full"]["comparable"]
    (out / "matrix.json").write_text(json.dumps(report, indent=2)+"\n",encoding="utf-8")
    print(f"Isolated {args.task} evidence: {out / 'matrix.json'}")
    return 0 if completeness else 1


if __name__ == "__main__":
    raise SystemExit(main())
