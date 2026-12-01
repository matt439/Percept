"""Run matched enlarged-preview fixtures with the word-following reader."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

from .benchmark import save
from .draft_wrap import read
from .preview_height import TRIALS, _receipt
from .suite_matrix import _toolchain
from .undo_placement import _launch


def measure(checkout, fixture_python, output, jobs, browser, arms, manifest, read_pairs, *, trials_by_arm=None):
    """Freeze inputs, measure each treatment in fresh fixtures and record the qualified pairs."""
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    frozen = manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    codes = {arm: {} for arm in arms}
    for arm in arms:
        (output / arm / "logs").mkdir(parents=True)

    def launch(condition):
        arm, trial = condition
        code = _launch(output / arm, trial, frozen["viewport_css_px"][0], "enlarged", checkout, fixture_python, browser,
                       reader="word-following", wrap="native", **arms[arm])
        print(f"{arm} {trial.name} exit {code}", flush=True)
        return arm, trial.name, code

    if trials_by_arm is None:
        trials_by_arm = {arm: TRIALS for arm in arms}
    conditions = ((arm, trial) for arm in arms for trial in trials_by_arm[arm])
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for arm, name, code in pool.map(launch, conditions):
            codes[arm][name] = code
    save(output / "exit-codes.json", codes)
    failed = [str(output / arm / "logs" / f"{name}.txt")
              for arm, trials in codes.items() for name, code in trials.items() if code]
    if failed:
        raise ValueError("A fixture failed. See " + ", ".join(failed))
    if frozen != manifest(_toolchain(fixture_python)):
        raise ValueError("The comparison inputs or toolchain changed during measurement")
    pairs = read_pairs(output)
    save(output / "measurement.json", _receipt(frozen, pairs, arm_count=len(arms)))
    return pairs


def verified_pairs(folder, manifest, read_pairs):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != manifest(frozen["toolchain"]):
        raise ValueError("The current study inputs differ from the frozen preview comparison")
    pairs = read_pairs(folder)
    if read(folder, "measurement.json") != _receipt(frozen, pairs, arm_count=len(frozen["arms"])):
        raise ValueError("The saved measurement differs from the verified episode evidence")
    return pairs


def run_cli(description, run, replay, *, run_both_widths=None):
    parser = argparse.ArgumentParser(description=description)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run", help="measure six matched searches per layout in fresh DeckLab fixtures")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    if run_both_widths:
        measure.add_argument("--both-widths", action="store_true",
                             help="compare the same three placements at 375 and 393 CSS pixels in 36 fresh fixtures")
    review = sub.add_parser("replay", help="recheck saved evidence and rebuild the brief offline")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        if run_both_widths and args.both_widths:
            run = run_both_widths
        decision = run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    else:
        decision = replay(args.folder, args.output)
    print(decision["recommendation"])
