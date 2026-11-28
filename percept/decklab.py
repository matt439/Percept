"""Run Percept's screenshot-free trusted browser qualification on the pinned DeckLab fixture."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from .core import ROOT

PIN = "f2ec34ac8abacb2693c0648092ccda2ca86f4d6f"
SUITE = "percept-qualification"
SCAN_STRATEGIES = ("coverage", "top-to-bottom")
WORKER = ROOT / "percept" / "decklab_worker.cjs"
DEPENDENCIES = ("playwright-core", "acorn", "eslint-scope", "esrecurse", "estraverse")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path, help="existing local DeckLab checkout, used read-only")
    parser.add_argument("--output", required=True, type=Path, help="new or empty directory for structured evidence")
    parser.add_argument("--fixture-python", default=sys.executable, help="Python with pinned DeckLab fixture prerequisites")
    parser.add_argument("--browser", default=None, help="optional installed Chrome/Chromium/Edge executable")
    parser.add_argument("--policy", choices=("full", "reference", "narrow"), help="run observation-only policy rather than scripted baseline")
    parser.add_argument("--task", choices=("marwyn", "csv-guidance"), default="marwyn",
                        help="select a disposable fixture workflow")
    parser.add_argument("--scan-strategy", choices=SCAN_STRATEGIES, default="coverage",
                        help="choose the scan order for a Marwyn policy run")
    parser.add_argument("--layout", choices=("native", "raised-undo"), default="native",
                        help="fixture-only geometry treatment; never changes DeckLab's checkout")
    args = parser.parse_args()
    if args.task == "csv-guidance" and args.layout != "native":
        parser.error("Undo layout treatment is only available for marwyn")
    if args.scan_strategy == "top-to-bottom" and (args.task != "marwyn" or not args.policy):
        parser.error("The top-to-bottom strategy requires a marwyn policy run")
    source, output = args.decklab.resolve(), args.output.absolute()
    if source == output or source in output.parents:
        parser.error("Place evidence outside the DeckLab checkout")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Evidence directory is not empty")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (output, *output.parents)):
        parser.error("Choose an evidence directory without symlinks or junctions")

    # Read tracked source from the exact commit, never from the worktree.
    with TemporaryDirectory(prefix="percept-pinned-") as tmp:
        root = Path(tmp)
        archive = root / "source.zip"
        snapshot = root / "snapshot"
        subprocess.run(["git", "-C", str(source), "archive", "--format=zip", "-o", str(archive), PIN],
                       check=True, timeout=45)
        with zipfile.ZipFile(archive) as file:
            file.extractall(snapshot)
        dir_worker = snapshot / "decklab" / "ui_review"
        installed = source / "decklab" / "ui_review" / "node_modules"
        lock = json.loads((dir_worker / "package-lock.json").read_text(encoding="utf-8"))["packages"]
        for name in DEPENDENCIES:
            local = installed / name
            if not (local / "package.json").is_file():
                parser.error(f"DeckLab's local review dependencies are missing: {name}")
            actual = json.loads((local / "package.json").read_text(encoding="utf-8"))["version"]
            if actual != lock[f"node_modules/{name}"]["version"]:
                parser.error(f"Local {name} does not match the pinned lockfile")
            shutil.copytree(local, dir_worker / "node_modules" / name)
        shutil.copy2(WORKER, dir_worker / f"{SUITE}.js")
        # Use the original runner's ownership, isolation and cleanup logic, extending only
        # the suite registry in this temporary process.
        bridge = """
import json, sys
from pathlib import Path
from decklab.ui_review import runner
runner.SUITES += ('percept-qualification',)
browser, node = runner._requirements(sys.argv[2] or None)['browser'], runner.shutil.which('node')
out = runner.prepare_output(Path(sys.argv[1]))
report = runner.run_review(out, browser, node, 'percept-qualification', timeout=120)
report['source']['pinned_archive_commit'] = sys.argv[3]
(out / 'run.json').write_text(json.dumps(report, indent=2)+'\\n', encoding='utf-8')
if report.get('error'):
    print(report['error'], file=sys.stderr)
# The original runner reports disposal of its wrapper temp root separately.
clean = report['cleanup'].get('fixture_temporary_data_removed')
print(f"Qualified: {report['completed']}; fixture temporary data removed: {clean}")
raise SystemExit(0 if report['completed'] and clean else 1)
"""
        # A Windows venv stub starts a second PID; use the real interpreter with
        # that venv's dependencies so the fixture can prove its true child identity.
        interpreter = args.fixture_python
        env = os.environ.copy()
        env.pop("PYTHONHOME", None)
        env.pop("PYTHONPATH", None)
        env["PYTHONNOUSERSITE"] = "1"
        env["PERCEPT_ROOT"] = str(ROOT)
        env["PERCEPT_PYTHON"] = sys.executable
        env["PERCEPT_LAYOUT"] = args.layout
        env["PERCEPT_TASK"] = args.task
        env["PERCEPT_SCAN_STRATEGY"] = args.scan_strategy
        if args.policy:
            env["PERCEPT_POLICY"] = args.policy
        else:
            env.pop("PERCEPT_POLICY", None)
        if os.name == "nt":
            probe = "import sys, sysconfig, json; print(json.dumps([sys._base_executable, sys.prefix != sys.base_prefix, sysconfig.get_path('purelib')]))"
            interpreter, is_venv, purelib = json.loads(subprocess.check_output(
                [args.fixture_python, "-c", probe], cwd=snapshot, env=env, timeout=15, text=True))
            if is_venv:
                env["PYTHONPATH"] = purelib
        result = subprocess.run([interpreter, "-c", bridge, str(output), args.browser or "", PIN],
                                cwd=snapshot, env=env, check=False)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
