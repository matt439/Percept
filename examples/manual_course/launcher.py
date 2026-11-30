"""Run the pinned course checklist in a disposable, offline Chromium context."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from zipfile import ZipFile

import psutil

from percept.auradream import (
    PLAYWRIGHT_VERSION, _browser, _descendants, _environment, _playwright, _source_digest, _stop,
)
from percept.core import ROOT


PIN = "f3a27cd30a21f58de714ec40223c8ff621eebfef"
EVIDENCE_DIR = "percept-qualification"
RUNTIME_FILES = ("checklist.html", "css", "fonts", "js", "manifest.webmanifest", "icon.svg")


def snapshot(checkout, scratch):
    git = ["git", "-C", str(checkout)]
    revision = subprocess.check_output([*git, "rev-parse", "--verify", PIN + "^{commit}"],
                                       text=True, timeout=15).strip()
    if revision != PIN:
        raise ValueError("Course checkout does not contain the pinned commit")
    archive = scratch / "course.zip"
    subprocess.run([*git, "archive", "-o", archive, PIN, "--", *RUNTIME_FILES], check=True, timeout=30)
    destination = scratch / "source"
    with ZipFile(archive) as package:
        package.extractall(destination)
    return destination


def resource_state(scratch, owned):
    return {"temporary_data": scratch.is_dir(), **{role: proc.is_running() for role, proc in owned.items()}}


def run_fixture(args):
    source, output = args.source.resolve(strict=True), args.output.absolute()
    if (output.resolve().is_relative_to(source) or
            any(item.is_symlink() or getattr(item, "is_junction", lambda: False)()
                for item in (output, *output.parents))):
        raise ValueError("Choose a fresh evidence directory outside the course checkout without directory links")
    browser, playwright = _browser(args.browser), _playwright(args.playwright)
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js is required")
    node_version = subprocess.check_output([node, "--version"], text=True, timeout=10).strip()
    output.mkdir(parents=True, exist_ok=False)
    evidence = output / EVIDENCE_DIR
    evidence.mkdir()
    cleanup = dict(complete=False, browsers_closed=False, fixture_temporary_data_removed=False)
    envelope = dict(source=dict(pinned_archive_commit=PIN), completed=False, interrupted=False,
                    source_changed_during_run=None, cleanup=cleanup,
                    toolchain=dict(node=node_version, playwright=PLAYWRIGHT_VERSION))
    scratch = None
    owned, observed = {}, set()
    status = 1
    try:
        with TemporaryDirectory(prefix="percept-manual-course-") as temporary:
            scratch = Path(temporary)
            course = snapshot(source, scratch)
            digest = _source_digest(course)
            envelope["source"]["digest"] = digest
            env = _environment(scratch)
            if os.name == "nt":
                # Chromium uses USERPROFILE to identify its default Windows profile.
                # Playwright creates a separate browser profile under the scratch TEMP.
                env["USERPROFILE"] = os.environ["USERPROFILE"]
            env.update(PERCEPT_SOURCE=str(course), PERCEPT_ROOT=str(ROOT), PERCEPT_OUTPUT=str(evidence),
                       PERCEPT_PLAYWRIGHT=str(playwright), PERCEPT_BROWSER=str(browser),
                       PERCEPT_SCRATCH=str(scratch), PERCEPT_PYTHON=sys.executable, PYTHONPATH=str(ROOT),
                       PERCEPT_POLICY=args.policy, PERCEPT_LAYOUT=args.layout, PERCEPT_TASK=args.task,
                       PERCEPT_SCAN_STRATEGY=args.scan_strategy, PERCEPT_BROKEN=str(int(args.broken_fixture)),
                       PERCEPT_CONFORMANCE=str(int(args.conformance)), PERCEPT_INTERRUPT=str(int(args.interrupt_after_ready)))
            options = dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else dict(start_new_session=True)
            worker = None
            try:
                worker = psutil.Popen([node, str(Path(__file__).with_name("worker.cjs"))], cwd=scratch,
                                      env=env, stdin=subprocess.DEVNULL, **options)
                owned["worker"] = worker
                deadline = monotonic() + 90
                marker = scratch / "browser-ready.json"
                while worker.poll() is None:
                    observed.update(_descendants(worker))
                    if args.interrupt_after_ready and marker.is_file():
                        browser_pid = json.loads(marker.read_bytes())["browser_pid"]
                        owned["browser"] = next((p for p in observed if p.pid == browser_pid and p.is_running()), None)
                        if owned["browser"] is None:
                            raise ValueError("Readiness did not identify a live Chromium child of the worker")
                        envelope["interruption"] = dict(before=resource_state(scratch, owned))
                        raise KeyboardInterrupt
                    if monotonic() > deadline:
                        raise TimeoutError("Course fixture timed out")
                    sleep(.1)
                status = worker.returncode
                summary = json.loads((evidence / "summary.json").read_bytes())
                envelope["completed"] = summary["completed"] is True
            finally:
                cleanup["browsers_closed"] = _stop(worker, observed)
                envelope["source_changed_during_run"] = digest != _source_digest(course)
    except KeyboardInterrupt:
        status = 130
        envelope["interrupted"] = True
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, psutil.Error) as exc:
        status = 1
        envelope["error"] = str(exc)
        print(f"Course fixture failed: {exc}", file=sys.stderr)
    finally:
        cleanup["fixture_temporary_data_removed"] = scratch is not None and not scratch.exists()
        cleanup["complete"] = cleanup["browsers_closed"] and cleanup["fixture_temporary_data_removed"]
        if "interruption" in envelope:
            envelope["interruption"]["after"] = resource_state(scratch, owned)
        (output / "run.json").write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8")
    if status == 0 and (not envelope["completed"] or envelope["source_changed_during_run"] or not cleanup["complete"]):
        return 1
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--revision", choices=(PIN,), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--task", choices=("clear-checklist", "clear-size", "clear-placement-12", "clear-placement-13",
                                           "clear-design", "untick-design"), required=True)
    parser.add_argument("--layout", choices=("native", "raised", "native-12", "raised-12", "native-13", "raised-13",
                                             "restored-11"), required=True)
    parser.add_argument("--policy", choices=("full", "reference"), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage",), required=True)
    parser.add_argument("--rendering", choices=("default",), required=True)
    parser.add_argument("--playwright", type=Path)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--fixture-python", help="The static course has no application-side Python dependencies")
    parser.add_argument("--broken-fixture", action="store_true")
    parser.add_argument("--conformance", action="store_true")
    parser.add_argument("--interrupt-after-ready", action="store_true")
    args = parser.parse_args()

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        return run_fixture(args)
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    sys.exit(main())
