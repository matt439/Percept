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
from .external_policy import add_llm_arguments, llm_settings

PIN = "f2ec34ac8abacb2693c0648092ccda2ca86f4d6f"
SUITE = "percept-qualification"
SCAN_STRATEGIES = ("coverage", "top-to-bottom")
RENDERINGS = ("default", "enlarged")
WORKER = ROOT / "percept" / "decklab_worker.cjs"
DEPENDENCIES = ("playwright-core", "acorn", "eslint-scope", "esrecurse", "estraverse")
LAYOUTS = {
    "marwyn": ("native", "raised-undo", "row-undo"),
    "undo-routes": ("native", "native-plus-raised", "native-plus-heading", "native-plus-row"),
    "status-contrast": ("muted-status", "strong-status"),
    "csv-guidance": ("native", "entry-guidance", "entry-field-together", "entry-wrap-restored"),
    "csv-template": ("entry-template-below", "entry-template-beside"),
    "csv-guidance-sheet": ("entry-template-below", "entry-template-beside"),
    "commander-discovery": ("native", "search-first"),
    "commander-entry": ("native", "entry-first"),
    "commander-sheet": ("native", "entry-first"),
    "commander-keyboard": ("native", "search-on-open", "obscured"),
    "commander-field": ("heading", "beside", "obscured"),
    "commander-correction": ("native", "field-guidance"),
    "commander-pending": ("keep-clickable", "clear"),
}
PLACEMENT_HOOKS = {
    "undo-routes": "decklab_undo_routes.cjs",
    "status-contrast": "status_contrast.cjs",
    "csv-guidance": "csv_treatment.cjs",
    "csv-template": "csv_treatment.cjs",
    "csv-guidance-sheet": "csv_treatment.cjs",
    "commander-discovery": "commander_treatment.cjs",
    "commander-entry": "commander_treatment.cjs",
    "commander-sheet": "commander_treatment.cjs",
    "commander-keyboard": "commander_keyboard_worker.cjs",
    "commander-field": "commander_keyboard_worker.cjs",
    "commander-correction": "commander_correction.cjs",
    "commander-pending": "commander_pending.cjs",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path, help="existing local DeckLab checkout, used read-only")
    parser.add_argument("--output", required=True, type=Path, help="new or empty directory for structured evidence")
    parser.add_argument("--fixture-python", default=sys.executable, help="Python with pinned DeckLab fixture prerequisites")
    parser.add_argument("--browser", default=None, help="optional installed Chrome/Chromium/Edge executable")
    parser.add_argument("--policy", choices=("full", "reference", "narrow"), help="run observation-only policy rather than scripted baseline")
    parser.add_argument("--task", choices=LAYOUTS, default="marwyn",
                        help="select a disposable fixture workflow")
    parser.add_argument("--scan-strategy", choices=(*SCAN_STRATEGIES, "cue-following"), default="coverage",
                        help="choose the scan order for a Marwyn policy run")
    parser.add_argument("--search-case", choices=("baseline", "fixation", "paraphrase", "distractor"),
                        help="run one frozen unfamiliar-search condition on the matched default-text reference task")
    parser.add_argument("--draft-wrap", choices=("native", "after-open", "after-open-high"),
                        help="measure the native status, or wrap enlarged text in the body or below the heading")
    parser.add_argument("--apply-label", choices=("ordinary", "short"),
                        help="measure Use this draft or Apply on the existing preview button")
    parser.add_argument("--count-placement", choices=("current", "beside-actions", "beside-actions-together"),
                        help="keep the status in the body or move it above Apply with natural or nonbreaking count text")
    parser.add_argument("--draft-reader", choices=("standard", "follow-line", "split-count", "word-following"),
                        help="select a deterministic draft reader (split-count uses the ordinary default-text preview)")
    parser.add_argument("--pending-schedule", choices=("immediate", "delayed", "out-of-order"),
                        help="response order in a Commander pending-search fixture")
    parser.add_argument("--pending-target", choices=("Marwyn", "Azami"),
                        help="Commander to open after correcting the pending query")
    parser.add_argument("--pending-selection", choices=("named", "first-available"),
                        help="select by name or exercise the delayed first-available diagnostic")
    parser.add_argument("--layout", default="native",
                        help="fixture-only geometry treatment; never changes DeckLab's checkout")
    parser.add_argument("--broken-fixture", action="store_true",
                        help="omit the requested placement to exercise the independent treatment check")
    parser.add_argument("--inert-secondary", action="store_true",
                        help="leave the second Undo clickable without attaching its recovery action")
    parser.add_argument("--conformance", action="store_true",
                        help="exercise action receipts and premature completion in the CSV browser fixture")
    parser.add_argument("--recovery-condition", choices=("uninterrupted", "interrupted", "apply-point"),
                        help="compare recovery from a temporary draft with or without a pause after Apply")
    parser.add_argument("--omit-resume-placement", action="store_true",
                        help="leave Resume centered in an Apply-point fixture to test the placement check")
    parser.add_argument("--rendering", choices=RENDERINGS, default="default",
                        help="default text or 125%% root font size at the same viewport")
    parser.add_argument("--viewport-width", type=int, choices=(375, 393), default=393,
                        help="browser viewport width in CSS pixels (default: 393)")
    add_llm_arguments(parser)
    args = parser.parse_args()
    settings = llm_settings(parser, args)
    if args.task == "commander-pending":
        if (not args.pending_schedule or not args.pending_target or args.policy not in ("reference", "full")
                or args.rendering != "default" or args.broken_fixture):
            parser.error("Commander pending search needs a schedule, target, and reference or full policy at default text")
        if args.pending_selection == "first-available" and (args.policy, args.pending_schedule, args.pending_target) != (
                "full", "delayed", "Marwyn"):
            parser.error("The first-available diagnostic uses delayed Marwyn with the full structured control")
    elif args.pending_schedule or args.pending_target or args.pending_selection:
        parser.error("Pending schedules and targets apply to --task commander-pending")
    if (args.draft_wrap or args.draft_reader) and (args.task not in ("marwyn", "undo-routes")
            or not args.policy or settings or args.recovery_condition or args.search_case):
        parser.error("Draft reading options require a deterministic marwyn or undo-routes trial")
    if (args.draft_wrap in ("after-open", "after-open-high") or args.draft_reader == "follow-line") and args.rendering != "enlarged":
        parser.error("Padded draft wraps and the follow-line reader require enlarged text")
    if args.apply_label and (args.task != "undo-routes" or args.draft_wrap != "native"):
        parser.error("The Apply label comparison uses --task undo-routes and --draft-wrap native")
    if args.count_placement and not args.apply_label:
        parser.error("--count-placement needs --apply-label to measure the native draft button")
    if args.draft_reader == "split-count" and args.rendering != "default":
        parser.error("The split-count reader uses the ordinary default-text preview")
    if args.task == "status-contrast" and (args.policy or args.rendering != "enlarged" or args.broken_fixture):
        parser.error("Use --task status-contrast with --rendering enlarged and a status layout. "
                     "The paired reader runs through python -m percept.status_contrast.")
    if args.conformance and (args.task != "csv-guidance" or args.policy != "full" or settings):
        parser.error("The adapter conformance probe uses --task csv-guidance --policy full")
    if args.layout not in LAYOUTS[args.task]:
        parser.error(f"Available layouts for {args.task}: {', '.join(LAYOUTS[args.task])}")
    if args.recovery_condition and (args.task != "marwyn" or args.layout not in ("native", "raised-undo")
                                    or not args.policy or settings or args.conformance):
        parser.error("Recovery conditions require a deterministic Marwyn policy with native or raised Undo")
    if args.recovery_condition == "apply-point" and args.layout != "native":
        parser.error("The Apply-point comparison keeps Undo at its native location")
    if args.omit_resume_placement and args.recovery_condition != "apply-point":
        parser.error("--omit-resume-placement requires --recovery-condition apply-point")
    if args.broken_fixture and args.layout in ("native", "entry-template-below"):
        parser.error("--broken-fixture requires a changed layout to omit")
    if args.task in ("csv-template", "csv-guidance-sheet") and not args.policy:
        parser.error("The CSV template comparison requires a deterministic --policy profile")
    if args.task == "undo-routes" and (not args.policy or settings):
        parser.error("The Undo routes comparison requires a deterministic --policy profile")
    if args.inert_secondary and (args.task != "undo-routes" or args.layout == "native"
                                 or args.broken_fixture):
        parser.error("--inert-secondary requires undo-routes with a second Undo installed")
    if args.search_case and (args.task not in ("marwyn", "commander-entry") or args.policy != "reference"
                             or args.rendering != "default" or args.recovery_condition or settings
                             or args.broken_fixture or args.conformance):
        parser.error("Search cases require the deterministic reference Marwyn or Commander entry task at default text")
    if args.scan_strategy == "cue-following" and not args.search_case:
        parser.error("The cue-following app strategy requires --search-case")
    if not args.search_case and args.scan_strategy == "top-to-bottom" and (args.task not in ("marwyn", "undo-routes")
                                                                          or not args.policy):
        parser.error("The top-to-bottom strategy requires a marwyn policy run")
    if args.task in ("commander-discovery", "commander-entry", "commander-sheet") and not args.policy:
        parser.error("Commander discovery requires a --policy profile")
    if args.task in ("commander-keyboard", "commander-field") and (args.policy not in ("full", "reference") or args.rendering != "default"):
        parser.error("Commander keyboard recovery requires --policy full or reference at default rendering")
    if args.task == "commander-field" and args.broken_fixture and args.layout != "beside":
        parser.error("The Commander label control omits the move from the heading to beside the field")
    if args.task == "commander-correction" and (args.policy not in ("full", "reference") or args.rendering != "default"):
        parser.error("Commander query correction requires --policy full or reference at default rendering")
    if settings and (args.task != "marwyn" or not args.policy or args.scan_strategy != "coverage"):
        parser.error("The LLM policy uses the marwyn Undo task with a --policy profile")
    source, output = args.decklab.resolve(), args.output.absolute()
    if source == output or source in output.parents:
        parser.error("Place evidence outside the DeckLab checkout")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Evidence directory is not empty")
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (output, *output.parents)):
        parser.error("Choose an evidence directory without symlinks or junctions")

    focused_edit = None
    if args.task == "commander-correction":
        from .focused_edit import qualify
        focused_edit = qualify(source, browser=args.browser)
        if focused_edit.get("qualified") is not True:
            parser.error("Focused query replacement failed in the controlled scene")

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
        if args.draft_wrap:
            shutil.copy2(WORKER.with_name("draft_wrap.cjs"), dir_worker)
        if args.apply_label:
            shutil.copy2(WORKER.with_name("apply_label.cjs"), dir_worker)
        if args.count_placement:
            shutil.copy2(WORKER.with_name("count_placement.cjs"), dir_worker)
        if args.search_case:
            shutil.copy2(WORKER.with_name("heldback_distractor.cjs"), dir_worker)
        if args.recovery_condition:
            shutil.copy2(WORKER.with_name("recovery_interruption.cjs"), dir_worker)
        if hook := PLACEMENT_HOOKS.get(args.task):
            shutil.copy2(WORKER.with_name(hook), dir_worker / hook)
        if args.task == "commander-field":
            shutil.copy2(WORKER.with_name("commander_field_layout.cjs"), dir_worker)
        # Use the original runner's ownership, isolation and cleanup logic, extending only
        # the suite registry in this temporary process.
        bridge = """
import json, sys
from pathlib import Path
from decklab.ui_review import runner
runner.SUITES += ('percept-qualification',)
browser, node = runner._requirements(sys.argv[2] or None)['browser'], runner.shutil.which('node')
out = runner.prepare_output(Path(sys.argv[1]))
report = runner.run_review(out, browser, node, 'percept-qualification', timeout=int(sys.argv[4]))
report['source']['pinned_archive_commit'] = sys.argv[3]
(out / 'run.json').write_text(json.dumps(report, indent=2)+'\\n', encoding='utf-8')
if report.get('error'):
    print(report['error'], file=sys.stderr)
# The original runner reports disposal of its wrapper temp root separately.
clean = report['cleanup'].get('fixture_temporary_data_removed')
summary_path = out / 'percept-qualification' / 'summary.json'
summary = json.loads(summary_path.read_text(encoding='utf-8')) if summary_path.exists() else {}
treatment_ok = summary.get('treatment', {}).get('qualified') is True
rendering_ok = summary.get('rendering', {}).get('qualified') is True
qualified = report['completed'] and clean and treatment_ok and rendering_ok
if 'recovery_condition' in summary:
    print(f"Base fixture, placement and rendering qualified = {bool(qualified)}. Temporary data removed = {clean}.")
    print("The recovery matrix checks interruption evidence against the projected steps.")
else:
    print(f"Qualified: {bool(qualified)}; fixture temporary data removed: {clean}")
raise SystemExit(0 if qualified else 1)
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
        fixture_layout = args.layout
        if args.broken_fixture:
            fixture_layout = {"beside": "heading", "entry-template-beside": "entry-template-below",
                              "entry-field-together": "entry-guidance",
                              "entry-wrap-restored": "entry-field-together"}.get(args.layout, "native")
        env["PERCEPT_FIXTURE_LAYOUT"] = fixture_layout
        env["PERCEPT_INERT_SECONDARY"] = "1" if args.inert_secondary else "0"
        env["PERCEPT_RENDERING"] = args.rendering
        env["PERCEPT_VIEWPORT_WIDTH"] = str(args.viewport_width)
        env["PERCEPT_TASK"] = args.task
        if args.task == "commander-pending":
            from .pending_schedules import CHECKPOINTS, SCHEDULES
            env["PERCEPT_PENDING_SCHEDULE"] = json.dumps(SCHEDULES[args.pending_schedule])
            env["PERCEPT_PENDING_CHECKPOINTS"] = json.dumps(CHECKPOINTS)
            env["PERCEPT_PENDING_TARGET"] = args.pending_target
            env["PERCEPT_PENDING_SELECTION"] = args.pending_selection or "named"
        if args.draft_wrap:
            env["PERCEPT_DRAFT_WRAP"] = args.draft_wrap
        else:
            env.pop("PERCEPT_DRAFT_WRAP", None)
        if args.apply_label:
            env["PERCEPT_APPLY_LABEL"] = args.apply_label
        else:
            env.pop("PERCEPT_APPLY_LABEL", None)
        if args.count_placement:
            env["PERCEPT_COUNT_PLACEMENT"] = args.count_placement
        else:
            env.pop("PERCEPT_COUNT_PLACEMENT", None)
        if args.draft_reader:
            env["PERCEPT_DRAFT_READER"] = args.draft_reader
        else:
            env.pop("PERCEPT_DRAFT_READER", None)
        env["PERCEPT_SCAN_STRATEGY"] = args.scan_strategy
        if args.search_case:
            env["PERCEPT_SEARCH_CASE"] = args.search_case
        else:
            env.pop("PERCEPT_SEARCH_CASE", None)
        env["PERCEPT_CONFORMANCE"] = "1" if args.conformance else "0"
        if args.recovery_condition:
            env["PERCEPT_RECOVERY_CONDITION"] = args.recovery_condition
        else:
            env.pop("PERCEPT_RECOVERY_CONDITION", None)
        env["PERCEPT_OMIT_RESUME_PLACEMENT"] = "1" if args.omit_resume_placement else "0"
        env.pop("PERCEPT_LLM_SETTINGS", None)
        env.pop("PERCEPT_POLICY_TIMEOUT_MS", None)
        fixture_timeout = 120
        if settings:
            # Budget time for every permitted model turn plus browser and cleanup overhead.
            policy_timeout = 60 * (settings["timeout"] + 3) + 30
            env["PERCEPT_LLM_SETTINGS"] = json.dumps(settings)
            env["PERCEPT_POLICY_TIMEOUT_MS"] = str(policy_timeout * 1000)
            fixture_timeout = policy_timeout + 70
        else:
            env.pop("PERCEPT_LLM_API_KEY", None)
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
        result = subprocess.run([interpreter, "-c", bridge, str(output), args.browser or "", PIN, str(fixture_timeout)],
                                cwd=snapshot, env=env, check=False)
        if focused_edit is not None and output.is_dir():
            with (output / "focused-edit.json").open("x", encoding="utf-8") as proof:
                json.dump(focused_edit, proof, indent=2)
                proof.write("\n")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
