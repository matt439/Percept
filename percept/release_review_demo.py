"""Exercise the release review command against measured AuraDream suites."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from .core import ROOT


RESTORED = "The binned image returned to the gallery"
SETUP = "Undo restored the original composer settings"


def requirement(name, *, task="gallery-restore", side="baseline", profile="full"):
    return dict(name=name, scenario=task, task=task, layout="native" if side == "baseline" else "restore-first",
                side=side, profile=profile, rendering="default", scan_strategy="coverage",
                milestone=RESTORED if task == "gallery-restore" else SETUP)


def fingerprints(directory):
    return {path.relative_to(directory).as_posix(): sha256(path.read_bytes()).hexdigest()
            for path in directory.rglob("*") if path.is_file()}


def history(*args, code=0):
    result = subprocess.run([sys.executable, "-m", "percept.history", *map(str, args)], cwd=ROOT)
    if result.returncode != code:
        raise ValueError(f"Expected history {args[0]} to exit {code}, received {result.returncode}")


def run_demo(history_dir, suite, controls, output):
    history_dir, suite, controls = (Path(p).resolve(strict=True) for p in (history_dir, suite, controls))
    output = Path(output).absolute()
    output.mkdir(parents=True, exist_ok=False)
    store = output / "baselines"
    for name, matrix in (("original", history_dir / "baseline/matrix.json"), ("multi-task", suite),
                         ("control-original", controls / "baseline/matrix.json")):
        history("save", matrix, "--store", store, "--name", name)
    original_store = fingerprints(store)
    native = requirement("Return the drawing from the native lightbox")
    upper_left = requirement("Return the drawing with upper-left Restore", side="candidate")
    reference = requirement("Return the drawing under the outward search", profile="reference")
    setup = requirement("Recover the original composer settings", task="setup-recovery")
    for name, paths in (("gallery", [native, upper_left]), ("gallery-search", [native, reference]),
                        ("gallery-and-composer", [native, setup])):
        manifest = dict(name=name, application="auradream", paths=paths)
        (output / f"{name}.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    findings = {}

    def review(name, matrix, requirements, verdict, exit_code, *, baseline="original", expected="application-revision",
               reason=None):
        destination = output / name
        history("review", matrix, "--store", store, "--baseline", baseline, "--expect", expected,
                "--requirements", output / f"{requirements}.json", "--output", destination, code=exit_code)
        result = json.loads((destination / "review.json").read_bytes())
        if result["verdict"] != verdict or result["exit_code"] != exit_code:
            raise ValueError(f"{name} disagrees with its expected verdict or exit code")
        if reason and not any(reason in path["reason_codes"] for path in result["paths"]):
            raise ValueError(f"{name} did not report {reason}")
        findings[name] = dict(verdict=verdict, exit_code=exit_code,
                              paths=[p["status"] for p in result["paths"]], brief=f"{name}/index.html")
        return result

    review("unchanged", history_dir / "repeat/matrix.json", "gallery", "preserved", 0, expected="unchanged")
    loss = review("lost-restore", history_dir / "regression/matrix.json", "gallery", "lost", 1)
    paths = {p["name"]: p for p in loss["paths"]}
    if paths[native["name"]]["status"] != "lost" or paths[upper_left["name"]]["status"] != "preserved":
        raise ValueError("The regression must lose native Restore while retaining the upper-left recovery")
    review("reverted", history_dir / "revert/matrix.json", "gallery", "preserved", 0)
    review("budget", history_dir / "changed-budget/matrix.json", "gallery", "inconclusive", 2,
           reason="incompatible-inputs")
    changed = review("trace-only", controls / "small-move/matrix.json", "gallery-search", "trace-changed", 0,
                     baseline="control-original")
    search = next(path for path in changed["paths"] if path["name"] == reference["name"])
    divergence = search["first_divergence"]
    milestone = search["driving_milestones"][0]
    if (not divergence or not milestone["baseline_verified"] or not milestone["current_verified"]
            or any(divergence[key] == milestone[key] for key in ("baseline_href", "current_href"))):
        raise ValueError("The outward search must show the changed steps and its separate verified recovery")
    omitted = review("omitted-placement", controls / "omitted-placement/matrix.json", "gallery", "inconclusive", 2,
                     baseline="control-original", reason="broken-fixture")
    candidate = next(path for path in omitted["paths"] if path["name"] == upper_left["name"])
    if candidate["current_fixture_qualified"] is not False or candidate["current_verified_success"] is not True:
        raise ValueError("The omitted placement must fail qualification even when its policy restores the image")
    missing = review("missing-task", history_dir / "repeat/matrix.json", "gallery-and-composer", "inconclusive", 2,
                     baseline="multi-task", expected="unchanged", reason="missing-condition")
    retained = next(p for p in missing["paths"] if p["name"] == native["name"])
    if retained["status"] not in {"preserved", "trace-changed"}:
        raise ValueError("The measured gallery task must remain comparable when the composer task is absent")
    if fingerprints(store) != original_store:
        raise ValueError("Running a review altered the accepted baseline store")
    history("accept", history_dir / "revert/matrix.json", "--store", store, "--baseline", "original",
            "--name", "approved-revert", "--expect", "application-revision")
    entries = fingerprints(store)
    entry = json.loads((store / "approved-revert/entry.json").read_bytes())
    original = json.loads((store / "original/entry.json").read_bytes())
    if (entry["parent"] != "original" or entry["parent_snapshot_sha256"] != original["snapshot_sha256"]
            or any(entries.get(file) != digest for file, digest in original_store.items())):
        raise ValueError("Explicit acceptance must retain its parent and the existing baselines")
    record = dict(reviews=findings, baseline_files_preserved=len(original_store),
                  accepted="approved-revert", parent_snapshot_sha256=original["snapshot_sha256"])
    (output / "qualification.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return output / "qualification.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, required=True, help="five suites from percept.history_demo")
    parser.add_argument("--suite", type=Path, required=True, help="matched multi-task AuraDream matrix.json")
    parser.add_argument("--controls", type=Path, required=True, help="output of percept.release_review_fixtures")
    parser.add_argument("--output", type=Path, required=True, help="fresh directory for seven reviews and baselines")
    args = parser.parse_args(argv)
    try:
        print(run_demo(args.history, args.suite, args.controls, args.output))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Release review demonstration failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
