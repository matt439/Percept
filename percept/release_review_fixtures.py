"""Measure a visible Restore move and an omitted placement for local release review."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .auradream import PIN
from .core import ROOT
from .history_demo import make_revisions


STYLES = {
    "small-move": (b"\n#lb-restore { transform: translateY(-12px); }\n",
                   "Move native Restore up twelve pixels"),
    "omitted-placement": (b"\n#lb-restore#lb-restore { position: static !important; }\n",
                          "Keep Restore in document flow at both requested placements"),
}


def run(args):
    source = args.auradream.resolve(strict=True)
    executable = args.fixture_python.resolve(strict=True)
    playwright = args.playwright.resolve(strict=True)
    output = args.output.resolve()
    if output.is_relative_to(source):
        raise ValueError("Choose an output directory outside the application checkout")
    output.mkdir(parents=True, exist_ok=False)

    def measure(name, checkout, revision):
        command = [sys.executable, "-m", "percept.suite", "run", "--app", "auradream",
                   "--auradream", str(checkout), "--revision", revision, "--scenario", "gallery-restore",
                   "--rendering", "default", "--strategy", "coverage", "--fixture-python", str(executable),
                   "--playwright", str(playwright), "--output", str(output / name)]
        if args.browser:
            command += ["--browser", str(args.browser.resolve(strict=True))]
        code = subprocess.run(command, cwd=ROOT).returncode
        matrix = json.loads((output / name / "matrix.json").read_bytes())
        omitted = name == "omitted-placement"
        if code != int(omitted) or matrix["qualified_suite"] != (not omitted):
            raise ValueError(f"The {name} suite returned {code} with qualification {matrix['qualified_suite']}")
        if not matrix["unchanged_inputs"] or {p["profile"] for p in matrix["pairs"]} != {"full", "reference"}:
            raise ValueError(f"The {name} suite does not cover both profiles under stable inputs")
        for pair in matrix["pairs"]:
            for side in ("baseline", "candidate_run"):
                row = pair[side]
                should_qualify = not (omitted and side == "candidate_run")
                if row["fixture_qualified"] != should_qualify or row["verified_success"] is not True:
                    raise ValueError(f"Unexpected fixture or policy outcome in {name}, {pair['profile']}, {side}")
                if not should_qualify:
                    summary = output / name / row["directory"] / "percept-qualification" / "summary.json"
                    proof = json.loads(summary.read_bytes())["treatment"]
                    if proof["qualified"] or proof["reason"] != "requested-placement-absent":
                        raise ValueError("The candidate failed for a reason other than the omitted placement")
        return matrix

    original = measure("baseline", source, PIN)
    revisions = {}
    for name, (css, message) in STYLES.items():
        with TemporaryDirectory(prefix="percept-release-review-") as scratch:
            clone = Path(scratch) / "auradream"
            revisions[name] = make_revisions(source, clone, PIN, output / f"{name}.bundle", css=css, message=message)
            matrix = measure(name, clone, revisions[name]["regression"])
            if matrix["input_sha256"] != original["input_sha256"] or matrix["toolchain"] != original["toolchain"]:
                raise ValueError("The harness or toolchain changed between revisions")
            if name == "small-move":
                previous = {pair["profile"]: pair["baseline"] for pair in original["pairs"]}
                for pair in matrix["pairs"]:
                    before, after = previous[pair["profile"]], pair["baseline"]
                    geometry = before["original_box"]
                    expected_box = dict(geometry, y=geometry["y"] - 12)
                    if (after["original_box"] != expected_box
                            or before["projected_trace_sha256"] == after["projected_trace_sha256"]):
                        raise ValueError("The twelve-pixel move must change the projected trace")
    (output / "revisions.json").write_text(json.dumps(revisions, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", required=True, type=Path)
    parser.add_argument("--fixture-python", required=True, type=Path)
    parser.add_argument("--playwright", required=True, type=Path)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", required=True, type=Path, help="fresh output directory for the three suites")
    args = parser.parse_args(argv)
    try:
        run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Release-review fixture failed: {exc}\n")
    print(f"Measured release-review controls in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
