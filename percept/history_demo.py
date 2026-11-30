"""Reproduce the AuraDream Restore regression, its Git revert and the budget control."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .core import ROOT


STYLESHEET = "web/styles/lightbox.css"
REGRESSION_CSS = b"\n/* Percept revision fixture: move Restore below the visible lightbox. */\n#lb-restore { transform: translateY(130vh); }\n"
SCENARIO = "gallery-restore"


def git(repo, *args, env=None):
    return subprocess.check_output(
        ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=", "-c", "commit.gpgsign=false",
         "-C", str(repo), *args], env=env, stderr=subprocess.PIPE,
    )


def make_revisions(source, clone, baseline, bundle, *, css=REGRESSION_CSS,
                   message="Place Restore below the visible lightbox"):
    """Create two reproducible commits in an isolated clone, sharing read-only source objects."""
    subprocess.run(["git", "clone", "--quiet", "--local", "--shared", "--no-checkout",
                    str(source), str(clone)], check=True)
    git(clone, "sparse-checkout", "set", "--no-cone", "/" + STYLESHEET)
    git(clone, "checkout", "--quiet", "-b", "percept-regression-demo", baseline)
    original_tree = git(clone, "rev-parse", "HEAD^{tree}").decode().strip()
    date = git(clone, "show", "-s", "--format=%aI", "HEAD").decode().strip()
    env = {**os.environ, **{f"GIT_{role}_{key}": value
            for role in ("AUTHOR", "COMMITTER")
            for key, value in (("DATE", date), ("NAME", "Percept fixture"),
                               ("EMAIL", "fixture@percept.invalid"))}}
    sheet = clone / STYLESHEET
    original = git(clone, "show", f"HEAD:{STYLESHEET}")
    sheet.write_bytes(original + css)
    git(clone, "add", "--", STYLESHEET)
    git(clone, "commit", "--quiet", "-m", message, env=env)
    regressed = git(clone, "rev-parse", "HEAD").decode().strip()
    if git(clone, "diff", "--name-only", baseline, regressed).decode().splitlines() != [STYLESHEET]:
        raise ValueError("Planted revision changed an unexpected source file")
    if git(clone, "show", f"HEAD:{STYLESHEET}") != original + css:
        raise ValueError("Planted stylesheet differs from the preregistered change")
    git(clone, "revert", "--no-edit", regressed, env=env)
    restored = git(clone, "rev-parse", "HEAD").decode().strip()
    if original_tree != git(clone, "rev-parse", "HEAD^{tree}").decode().strip():
        raise ValueError("The reverted source tree differs from the original pinned revision")
    git(clone, "bundle", "create", str(bundle.resolve()), "refs/heads/percept-regression-demo",
        "^" + baseline)
    git(clone, "bundle", "verify", str(bundle.resolve()))
    return dict(baseline=baseline, regression=regressed, revert=restored,
                baseline_and_revert_tree=original_tree, changed_file=STYLESHEET,
                appended_css=css.decode().strip(), bundle=bundle.name,
                bundle_sha256=sha256(bundle.read_bytes()).hexdigest())


def run_demo(source, fixture_python, playwright, output, browser=None):
    from .auradream import PIN

    source = Path(source).resolve(strict=True)
    fixture_python = Path(fixture_python).resolve(strict=True)
    playwright = Path(playwright).resolve(strict=True)
    if browser:
        browser = Path(browser).resolve(strict=True)
    output = Path(output).resolve()
    if output.is_relative_to(source):
        raise ValueError("Choose a fresh output directory outside the source application")
    output.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="percept-history-") as temporary:
        checkout = Path(temporary) / "auradream"
        revisions = make_revisions(source, checkout, PIN, output / "restore-revisions.bundle")
        (output / "revisions.json").write_text(json.dumps(revisions, indent=2) + "\n", encoding="utf-8")
        base_command = [
            sys.executable, "-m", "percept.suite", "run", "--app", "auradream",
            "--auradream", str(checkout), "--fixture-python", str(fixture_python),
            "--playwright", str(playwright), "--scenario", SCENARIO, "--profile", "full",
            "--rendering", "default", "--strategy", "coverage",
        ]
        if browser:
            base_command += ["--browser", str(browser)]
        experiments = (
            ("baseline", "baseline", []), ("repeat", "baseline", []),
            ("regression", "regression", []), ("revert", "revert", []),
            ("changed-budget", "regression", ["--max-looks", "1"]),
        )
        for name, revision, options in experiments:
            print(f"Measuring {name} at {revisions[revision]}", flush=True)
            subprocess.run([*base_command, "--revision", revisions[revision],
                            "--output", str(output / name), *options], cwd=ROOT, check=True)

    def history(action, run, *args):
        subprocess.run([sys.executable, "-m", "percept.history", action,
                        str(output / run / "matrix.json"), "--store", str(output / "history"),
                        *args], cwd=ROOT, check=True)

    def compare(run, against, expected_input):
        destination = output / f"{run}-vs-{against}"
        history("compare", run, "--baseline", against, "--expect", expected_input,
                "--output", str(destination))
        return json.loads((destination / "history.json").read_bytes())

    history("save", "baseline", "--name", "original")
    unchanged = compare("repeat", "original", "unchanged")
    loss = compare("regression", "original", "application-revision")
    history("accept", "regression", "--baseline", "original", "--name", "misplaced",
            "--expect", "application-revision")
    gain = compare("revert", "misplaced", "application-revision")
    history("accept", "revert", "--baseline", "misplaced", "--name", "restored",
            "--expect", "application-revision")
    restored = compare("revert", "original", "application-revision")
    budget = compare("changed-budget", "original", "application-revision")
    verify_reports(unchanged, loss, gain, restored, budget)
    return output / "regression-vs-original" / "index.html"


def verify_reports(unchanged, loss, gain, restored, budget):
    expected = ((unchanged, "unchanged"), (loss, "regression"), (gain, "improvement"),
                (restored, "unchanged"), (budget, "inconclusive"))
    for report, verdict in expected:
        if report["verdict"] != verdict:
            raise ValueError(f"Expected history verdict {verdict}, received {report['verdict']}")
    if (len(unchanged["conditions"]) != 2 or
            not all(row["stable_repeat"] is True for row in unchanged["conditions"])):
        raise ValueError("The unchanged revision failed to reproduce a trace or evaluation")
    changes = []
    for report, transition, before, after in ((loss, "lost", True, False), (gain, "gained", False, True)):
        selected = {row["layout"]: row for row in report["conditions"] if row["task"] == SCENARIO
                    and row["profile"] == "full" and row["rendering"] == "default"
                    and row["scan_strategy"] == "coverage"}
        if set(selected) != {"native", "restore-first"}:
            raise ValueError("The history report did not identify both Restore placements")
        alternate = selected["restore-first"]
        if (alternate["status"] != "unchanged" or alternate["baseline"]["verified_success"] is not True
                or alternate["current"]["verified_success"] is not True):
            raise ValueError("The upper-left Restore placement must retain its verified recovery")
        row = selected["native"]
        cited = row["first_divergence"] or {}
        if (row["baseline"]["verified_success"] is not before
                or row["current"]["verified_success"] is not after or not row[transition]
                or not all(cited.get(key) for key in ("baseline_href", "current_href"))
                or row["first_read_looks_delta"] is not None):
            raise ValueError(f"Missing {transition} native Restore milestone or its projected step")
        changes.append(set(row[transition]))
    if changes[0] != changes[1]:
        raise ValueError("The reverted layout did not recover the milestones lost in the regression")
    if not any("budget" in issue.lower() for row in budget["conditions"]
               for issue in row["incompatibilities"]):
        raise ValueError("The incompatible comparison must identify the changed policy budget")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", required=True, type=Path, help="local checkout containing the pinned revision")
    parser.add_argument("--fixture-python", type=Path, required=True, help="Python with AuraDream fake-server dependencies")
    parser.add_argument("--playwright", type=Path, required=True, help="local playwright-core module directory")
    parser.add_argument("--browser", type=Path, help="path to the Chromium executable")
    parser.add_argument("--output", type=Path, required=True, help="fresh directory for five suite matrices and history")
    args = parser.parse_args(argv)
    try:
        report = run_demo(args.auradream, args.fixture_python, args.playwright, args.output, args.browser)
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or b"").decode(errors="replace").strip()
        parser.exit(1, f"History demonstration failed during {error.cmd}: {detail or error.returncode}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"History demonstration failed: {error}\n")
    print(f"Open {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
