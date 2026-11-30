"""Compare centered Resume with Resume at the preceding Apply point in DeckLab."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab_tasks import UNDO
from .recovery_evidence import recovery_evidence, resume_phases
from .replay import _public_steps
from .suite_adapters import get_adapter
from .suite_matrix import _toolchain, input_hashes, read_episode


SEARCHES = (("full", "coverage"), ("reference", "coverage"), ("reference", "top-to-bottom"))
CONDITIONS = ("interrupted", "apply-point", "uninterrupted")
DECISION = ("Prefer Resume at Apply if it gains a verified editor recovery and loses none. "
            "Report opposing gains by search. Keep centered Resume if recovery ties and a "
            "reference search recovers. If neither reference search recovers, report the looks "
            "saved finding Resume and leave the recovery decision open.")


@dataclass(frozen=True)
class ResumeCase:
    profile: str
    scan_strategy: str
    recovery_condition: str
    omit: bool = False
    rendering = "default"
    task = UNDO

    @property
    def directory(self):
        if self.omit:
            return "omitted-placement-control"
        return f"{self.profile}-{self.scan_strategy}-{self.recovery_condition}"


DESIGNS = tuple(ResumeCase(*search, condition) for search in SEARCHES for condition in CONDITIONS)
OMITTED = ResumeCase("full", "coverage", "apply-point", omit=True)
CASES = (*DESIGNS, OMITTED)


def plan():
    return dict(application="decklab", revision=get_adapter().pin, task=UNDO.id, undo_layout="native",
                rendering="default", input="pointer", decision_rule=DECISION,
                episodes=[dict(profile=c.profile, strategy=c.scan_strategy, condition=c.recovery_condition,
                               omit_resume_placement=c.omit, directory=c.directory) for c in CASES])


def _inputs():
    result = input_hashes(recovery=True)
    for name in ("resume.py", "resume_report.py", "suite_viewer.html", "benchmark_report.py"):
        path = ROOT / "percept" / name
        result[path.relative_to(ROOT).as_posix()] = sha256(path.read_bytes()).hexdigest()
    return result


def _read(path):
    return json.loads(path.read_bytes())


def _episode(root, spec, manifest, code, adapter):
    directory = root / spec.directory
    row = read_episode(directory, spec.directory, spec, "native", code, adapter=adapter,
                       revision=adapter.pin, input_sha256=manifest["input_sha256"], toolchain=manifest["toolchain"])
    episode = dict(profile=spec.profile, strategy=spec.scan_strategy, condition=spec.recovery_condition,
                   qualified=row["fixture_qualified"], verified_success=row["verified_success"],
                   first_read_step=row["first_read_step"], first_read_looks=row["first_read_looks"],
                   recovery=None, milestones=row["milestones"], steps=[], evidence_errors=row["evidence_errors"])
    if row["policy_valid"]:
        evidence = directory / adapter.evidence_dir
        raw = (evidence / "policy-trace.json").read_bytes()
        if sha256(raw).hexdigest() != row["trace_sha256"]:
            raise ValueError(f"Trace changed during verification for {spec.directory}")
        trace = json.loads(raw)
        episode["steps"] = _public_steps(trace)
        if row.get("recovery") is not None:
            recovery = row["recovery"]
            episode["recovery"] = {**recovery, **resume_phases(trace, recovery)}
        if spec.omit:
            # Accept the negative control only if the measured witness independently
            # verifies a centered, operable notice. A crashed browser is insufficient.
            proof = _read(evidence / "summary.json")
            original = proof["recovery_condition"]
            if (code == 0 and original["name"] == "apply-point" and row["fixture_intact"]
                    and row["treatment_verified"] and not row["fixture_qualified"]
                    and row["recovery"] is None and len(row["evidence_errors"]) == 1):
                centered = dict(proof, recovery_condition=dict(original, name="interrupted"))
                try:
                    witness = recovery_evidence("interrupted", UNDO.id, trace, centered)
                except ValueError:
                    pass
                else:
                    return episode, row, witness["dismiss_step"] is not None
    return episode, row, False


def qualify(root):
    adapter = get_adapter()
    manifest = _read(root / "frozen-inputs.json")
    after = _read(root / "completed-inputs.json")
    codes = after["returncodes"]
    if (manifest["plan"] != plan() or codes.keys() != {case.directory for case in CASES}
            or any(type(code) is not int for code in codes.values())):
        raise ValueError("Saved conditions differ from the predeclared Resume comparison")
    hashes = manifest["input_sha256"]
    if (not {"percept/resume.py", "percept/recovery_interruption.cjs", "percept/recovery_evidence.py"} <= hashes.keys()
            or not all(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) for value in hashes.values())):
        raise ValueError("Missing frozen Resume implementation hashes")
    stable = all(manifest[key] == after[key] for key in ("input_sha256", "toolchain"))
    issues = [] if stable else ["Experiment inputs changed during the run."]
    episodes, measured = [], []
    for case in DESIGNS:
        episode, row, _ = _episode(root, case, manifest, codes[case.directory], adapter)
        episodes.append(episode)
        measured.append(row)
        if not episode["qualified"] or not episode["recovery"] or episode["recovery"]["checkpoint_step"] is None:
            issues.append(f"{case.directory} lacks qualified evidence through Apply.")
    for i, (profile, strategy) in enumerate(SEARCHES):
        group = measured[i * len(CONDITIONS):(i + 1) * len(CONDITIONS)]
        # Undo, the editor and all policy inputs stay fixed through the Apply
        # click. Dismissal and everything following it are experimental outcomes.
        for key in ("history_inputs", "original_box", "displacement_css_px", "start_sha256"):
            if group[0][key] is None or any(row[key] != group[0][key] for row in group[1:]):
                issues.append(f"{profile} {strategy} failed to match {key} across its three fixtures.")
        prefixes = [(row.get("recovery") or {}).get("prefix_sha256") for row in group]
        if prefixes[0] is None or len(set(prefixes)) != 1:
            issues.append(f"{profile} {strategy} reached Apply along different projected paths.")
    control, _, rejected = _episode(root, OMITTED, manifest, codes[OMITTED.directory], adapter)
    if not rejected:
        issues.append("The deliberately centered Apply-point control did not verify the expected rejection.")
    return dict(plan=manifest["plan"], qualified=not issues, unchanged_inputs=stable,
                issues=issues, omitted_placement_rejected=rejected,
                omitted_control_verified_success=control["verified_success"], episodes=episodes)


def run(args):
    from .resume_report import write_resume_report

    root, checkout = args.output.absolute(), args.decklab.resolve(strict=True)
    if root.resolve().is_relative_to(checkout) or any(
        p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (root, *root.parents)
    ):
        raise ValueError("Choose a new evidence directory outside DeckLab without directory links")
    if args.jobs < 1:
        raise ValueError("--jobs must be positive")
    fixture_python = args.fixture_python.resolve(strict=True)
    adapter = get_adapter()
    manifest = dict(plan=plan(), input_sha256=_inputs(), toolchain=_toolchain(fixture_python))
    root.mkdir(exist_ok=False, parents=True)
    save(root / "frozen-inputs.json", manifest)

    def measure(case):
        command = adapter.command(checkout, root / case.directory, case, "native", omit_placement=False,
                                  fixture_python=fixture_python, browser=args.browser, revision=adapter.pin,
                                  max_looks=None, playwright=None)
        if case.omit:
            command.append("--omit-resume-placement")
        print(f"DeckLab fixture {case.directory}", flush=True)
        return case.directory, subprocess.run(command, cwd=ROOT, check=False).returncode

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        returncodes = dict(executor.map(measure, CASES))
    save(root / "completed-inputs.json", dict(input_sha256=_inputs(), toolchain=_toolchain(fixture_python),
                                             returncodes=returncodes))
    matrix = qualify(root)
    save(root / "matrix.json", matrix)
    print(f"Open {write_resume_report(matrix, root / 'report')}")
    return 0 if matrix["qualified"] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="list the frozen settings, controls and decision rule")
    measure = commands.add_parser("run", help="run three pairs, three uninterrupted controls and an omitted placement")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", type=Path, default=Path(sys.executable))
    measure.add_argument("--browser", type=Path)
    measure.add_argument("--jobs", type=int, default=1)
    measure.add_argument("--output", type=Path, required=True)
    replay = commands.add_parser("replay", help="verify the saved episodes and rebuild the portable report")
    replay.add_argument("root", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            print(json.dumps(plan(), indent=2))
            return 0
        if args.command == "run":
            return run(args)
        from .resume_report import write_resume_report
        matrix = qualify(args.root)
        if matrix != _read(args.root / "matrix.json"):
            raise ValueError("The saved matrix disagrees with the fixture evidence")
        print(f"Open {write_resume_report(matrix, args.output)}")
        return 0 if matrix["qualified"] else 1
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Resume {args.command} failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
