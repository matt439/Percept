"""Interrupt the external course comparison at two boundaries and verify its resumed decisions."""
import argparse
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .benchmark import save
from .suite import main as suite_main


def _observed_suite(arguments, log, interrupt_after):
    """Run the ordinary CLI in a child, exiting before the next fixture process starts."""
    launches = 0

    def observe(event, args):
        nonlocal launches
        if event != "subprocess.Popen":
            return
        command = args[1]
        # CPython reports a string on Windows (CreateProcess), an argv list on POSIX.
        if isinstance(command, str):
            fixture = " -m percept.external_launcher " in command
        else:
            fixture = "percept.external_launcher" in command
        if not fixture:
            return
        if launches == interrupt_after:
            os._exit(130)
        launches += 1
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"{launches}\n")

    sys.addaudithook(observe)
    raise SystemExit(suite_main(arguments))


def _run(arguments, log, *, status=0, launches, interrupt_after=None):
    child = get_context("spawn").Process(target=_observed_suite, args=(arguments, log, interrupt_after))
    child.start()
    child.join()
    count = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    if child.exitcode != status or count != launches:
        raise ValueError(f"{log.stem}: expected exit {status} and {launches} fixture launches, "
                         f"observed exit {child.exitcode} and {count}")
    return count


def _tree_hashes(directory):
    return {file.relative_to(directory).as_posix(): sha256(file.read_bytes()).hexdigest()
            for file in sorted(directory.rglob("*")) if file.is_file()}


def run_demo(adapter, source, playwright, output, browser=None):
    adapter, source, playwright = (Path(p).resolve(strict=True) for p in (adapter, source, playwright))
    output = Path(output).resolve()
    if output.is_relative_to(source):
        raise ValueError("Choose an output outside the course checkout")
    output.mkdir(parents=True, exist_ok=False)
    flags = ["--adapter", str(adapter), "--source", str(source), "--playwright", str(playwright)]
    if browser:
        flags += ["--browser", str(Path(browser).resolve(strict=True))]
    selection = ["run", *flags, "--scenario", "clear-placement"]
    clean = output / "uninterrupted"
    _run([*selection, "--output", str(clean)], output / "uninterrupted.log", launches=4)
    expected = (clean / "replay/index.html").read_bytes()
    results = {}

    def check_resume(original, name, statuses, measured_in):
        before = _tree_hashes(original)
        resumed = output / name
        count = _run(["resume", str(original), *flags, "--output", str(resumed)],
                     output / f"{name}.log", launches=2 * statuses.count("rerun"))
        inventory = json.loads((resumed / "resume.json").read_bytes())
        observed = [pair["status"] for pair in inventory["pairs"]]
        if Path(inventory["source"]) != original or observed != statuses:
            raise ValueError(f"{name}: expected pair inventory {statuses}, found {observed}")
        for pair in inventory["pairs"]:
            for side in ("baseline", "candidate"):
                episode = pair["episodes"][side]
                relative = Path(f"pair-{pair['pair']:03}-clear-placement") / side
                if Path(episode["directory"]) != relative:
                    raise ValueError(f"{name}: incorrect source directory for {relative}")
                if pair["status"] == "reused":
                    if (Path(episode["origin"]) != measured_in / relative or
                            _tree_hashes(original / relative) != _tree_hashes(resumed / relative)):
                        raise ValueError(f"{name}: reused files or provenance changed for {relative}")
        if _tree_hashes(original) != before:
            raise ValueError(f"{name}: original evidence changed during resume")
        if (resumed / "replay/index.html").read_bytes() != expected:
            raise ValueError(f"{name}: the resumed decisions or cited replay differ from the uninterrupted run")
        results[name] = dict(pair_statuses=observed, fixture_launches=count,
                             original_files_verified=len(before), replay_identical=True)

    for count, name, statuses in ((1, "between-sides", ["rerun", "rerun"]),
                                  (2, "after-pair", ["reused", "rerun"])):
        partial = output / name
        _run([*selection, "--output", str(partial)], output / f"{name}.log", status=130,
             launches=count, interrupt_after=count)
        if ((partial / "matrix.json").exists() or len(list(partial.glob("pair-*/*/run.json"))) != count):
            raise ValueError(f"{name}: the suite did not stop at the expected boundary")
        check_resume(partial, f"{name}-resumed", statuses, partial)

    damaged = output / "damaged"
    shutil.copytree(clean, damaged)
    trace, = (damaged / "pair-001-clear-placement" / "candidate").glob("*/policy-trace.json")
    # Whitespace leaves the projected JSON valid, exercising the recorded digest.
    with trace.open("ab") as handle:
        handle.write(b"\n")
    check_resume(damaged, "damaged-resumed", ["rerun", "reused"], clean)

    partial = output / "after-pair"
    before = _tree_hashes(partial)
    frozen = json.loads((partial / "frozen-inputs.json").read_bytes())
    alternate_pin = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "--verify", frozen["application_revision"] + "^"],
        text=True, timeout=15).strip()
    for name, flag, value in (("changed-pin", "--revision", alternate_pin), ("changed-budget", "--max-looks", "1")):
        destination = output / name
        _run(["resume", str(partial), *flags, flag, value, "--output", str(destination)],
             output / f"{name}.log", status=1, launches=0)
        if destination.exists() or _tree_hashes(partial) != before:
            raise ValueError(f"{name}: the rejected request created or changed evidence")
        results[name] = dict(requested=value, fixture_launches=0, rejected_before_output=True,
                             original_files_verified=len(before))
    summary = output / "qualification.json"
    save(summary, dict(application_revision=frozen["application_revision"], toolchain=frozen["toolchain"],
                       uninterrupted_replay_sha256=sha256(expected).hexdigest(), controls=results))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, required=True, help="course registration in the external checkout")
    parser.add_argument("--source", type=Path, required=True, help="local course checkout containing the pin")
    parser.add_argument("--playwright", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="new directory for evidence and control results")
    args = parser.parse_args(argv)
    try:
        result = run_demo(args.adapter, args.source, args.playwright, args.output, args.browser)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Suite resume qualification failed: {error}\n")
    print(f"Verified the controls in {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
