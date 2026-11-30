"""Measure how a release's paid-look ceiling changes the verdict for the same Restore revision."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from .auradream import PIN
from .benchmark import save
from .history_demo import REGRESSION_CSS, make_revisions
from .release_review_demo import history, requirement
from .release_review_fixtures import STYLES
from .suite_adapters import get_adapter
from .suite_matrix import compare, read_episode, run_suite
from .suite_report import replay_step_anchor
from .suite_types import SuiteCase


def _withhold_trace(measured, output, case, adapter):
    """Rebuild an unqualified matrix from a copy with one missing trace. Keep the measurement intact."""
    matrix = json.loads((measured / "matrix.json").read_bytes())
    pair, = matrix["pairs"]
    output.mkdir()
    shutil.copyfile(measured / "frozen-inputs.json", output / "frozen-inputs.json")
    rows = []
    for field in ("baseline", "candidate_run"):
        saved = pair[field]
        relative = saved["directory"]
        target = output / relative
        shutil.copytree(measured / relative, target)
        if field == "baseline":
            (target / adapter.evidence_dir / "policy-trace.json").unlink()
        rows.append(read_episode(target, relative, case, saved["layout"], saved["returncode"],
                                 adapter=adapter, revision=matrix["application_revision"],
                                 max_looks=matrix["max_looks"], input_sha256=matrix["input_sha256"],
                                 toolchain=matrix["toolchain"]))
    rebuilt = compare(case, *rows, matrix["unchanged_inputs"])
    if not rows[0]["fixture_qualified"] or rows[0]["policy_valid"] or rebuilt["comparable"]:
        raise ValueError("Withholding the projected trace must leave the fixture intact and the outcome unavailable")
    save(output / "matrix.json", dict(matrix, pairs=[rebuilt], qualified_suite=False))


def measure(source, fixture_python, playwright, browser, output):
    adapter = get_adapter("auradream")
    case = SuiteCase(adapter.scenarios["gallery-restore"], "reference", "default", "coverage")
    output.mkdir(parents=True)
    revisions = {}
    for name, css, message in (
        ("left", b"\n#lb-restore { transform: translateX(-650px); }\n",
         "Move Restore beside the left edge of the lightbox"),
        ("miss", REGRESSION_CSS, "Place Restore below the visible lightbox"),
        ("broken", *STYLES["omitted-placement"]),
    ):
        with TemporaryDirectory(prefix="percept-cost-") as scratch:
            checkout = Path(scratch) / "auradream"
            revision = make_revisions(source, checkout, PIN, output / f"{name}.bundle", css=css, message=message)
            revisions[name] = revision
            runs = [(name, revision["regression"], None)]
            if name == "left":
                runs.extend([("native", revision["revert"], None), ("budget", revision["revert"], 1)])
            for suite, commit, budget in runs:
                matrix = run_suite(output / suite, checkout, (case,), adapter=adapter, revision=commit,
                                   fixture_python=fixture_python, playwright=playwright, browser=browser,
                                   max_looks=budget, jobs=2)
                if matrix["qualified_suite"] != (suite != "broken") or not matrix["unchanged_inputs"]:
                    raise ValueError(f"The {suite} matrix has unexpected qualification")
    _withhold_trace(output / "native", output / "missing-trace", case, adapter)
    save(output / "revisions.json", revisions)


def review(matrices, output):
    output.mkdir(parents=True)
    store = output / "baselines"
    history("save", matrices / "left/matrix.json", "--store", store, "--name", "left")
    cases = (
        # name, matrix, inclusive ceiling, verdict, current paid looks, decisive step, required reason
        ("at-ceiling", "native", 14, "trace-changed", 14, 15, None),
        ("one-over", "native", 13, "lost", 14, 15, "reading-ceiling-exceeded"),
        ("inside", "native", 15, "trace-changed", 14, 15, None),
        ("without-ceiling", "native", None, "trace-changed", 14, 15, None),
        ("qualified-miss", "miss", 14, "lost", None, 41, "target-unread"),
        ("missing-trace", "missing-trace", 14, "inconclusive", None, None, "missing-reading-evidence"),
        ("changed-budget", "budget", 14, "inconclusive", None, None, "incompatible-inputs"),
        ("broken-fixture", "broken", 14, "inconclusive", None, None, "broken-fixture"),
    )
    verified = {}
    for name, suite, ceiling, verdict, looks, step, reason in cases:
        path = requirement("Recover the drawing with native Restore", profile="reference")
        if ceiling is not None:
            path["max_first_read_looks"] = ceiling
        manifest = output / f"{name}.json"
        save(manifest, dict(name=name, application="auradream", paths=[path]))
        destination = output / name
        code = {"trace-changed": 0, "lost": 1, "inconclusive": 2}[verdict]
        history("review", matrices / suite / "matrix.json", "--store", store, "--baseline", "left",
                "--expect", "application-revision", "--requirements", manifest, "--output", destination, code=code)
        result = json.loads((destination / "review.json").read_bytes())
        row, = result["paths"]
        if (result["verdict"], result["exit_code"], row["status"]) != (verdict, code, verdict):
            raise ValueError(f"The {name} review disagrees with the declared outcome")
        if reason and reason not in row["reason_codes"]:
            raise ValueError(f"The {name} review must identify {reason}")
        if ceiling is not None and verdict != "inconclusive":
            cost = row["reading_cost"]
            before, after = cost["baseline"], cost["current"]
            if (before["looks"] != 13 or after["looks"] != looks or
                    after["state"] != ("unread" if looks is None else "read") or
                    before["href"] != "baseline/index.html#" + replay_step_anchor(1, "baseline", 14) or
                    after["href"] != "current/index.html#" + replay_step_anchor(1, "baseline", step)):
                raise ValueError(f"The {name} review lacks the expected first reading or last projected step")
        if name == "without-ceiling" and ("reading_cost" in row or not row["current_verified_success"]):
            raise ValueError("The original outcome-only requirement must retain its verified recovery")
        verified[name] = dict(verdict=verdict, exit_code=code, reason_codes=row["reason_codes"], issues=row["issues"],
                              brief=f"{name}/index.html")
    save(output / "qualification.json", verified)
    return output / "qualification.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", type=Path, required=True)
    parser.add_argument("--fixture-python", type=Path, required=True)
    parser.add_argument("--playwright", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="new directory for measurements and reviews")
    args = parser.parse_args(argv)
    try:
        root = args.output.resolve()
        if root.is_relative_to(args.auradream.resolve(strict=True)):
            raise ValueError("Choose an output directory outside the application checkout")
        root.mkdir(parents=True)
        measure(args.auradream, args.fixture_python, args.playwright, args.browser, root / "measurements")
        print(review(root / "measurements", root / "reviews"))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Release cost demonstration failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
