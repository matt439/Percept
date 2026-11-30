"""Compare two labels on the same Apply button in the enlarged DeckLab draft preview."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

from .apply_label_brief import PRIORITY, write_brief
from .apply_label_evidence import ARMS, read_pairs
from .benchmark import save
from .core import ROOT
from .decklab import PIN
from .draft_wrap import read
from .preview_height import TRIALS, _receipt
from .suite_matrix import _toolchain
from .undo_placement import _inputs, _launch


def _manifest(toolchain):
    paths = set(_inputs()) | {f"percept/{name}" for name in (
        "apply_label.py", "apply_label.cjs", "apply_label_evidence.py", "apply_label_brief.py",
        "word_following_reader.py", "preview_height.py", "preview_height_evidence.py",
        "preview_height_brief.py", "preview_width_geometry.py", "reading_benchmark.py", "benchmark.py", "benchmark_report.py",
        "undo_placement_brief.py", "suite_viewer.html")}
    hashes = {path: sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for path in sorted(paths)}
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=hashes,
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25, fixation_css_px=[187.5, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", undo="native",
                arms=ARMS, trials=[trial.name for trial in TRIALS], priority=PRIORITY)


def replay(folder, output):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"]):
        raise ValueError("The current study inputs differ from the frozen label comparison")
    pairs = read_pairs(folder)
    if read(folder, "measurement.json") != _receipt(frozen, pairs):
        raise ValueError("The saved measurement differs from the verified episode evidence")
    return write_brief(output, pairs)


def run(checkout, fixture_python, output, jobs=3, browser=None):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    frozen = _manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    codes = {arm: {} for arm in ARMS}
    for arm in ARMS:
        (output / arm / "logs").mkdir(parents=True)

    def launch(condition):
        arm, trial = condition
        code = _launch(output / arm, trial, 375, "enlarged", checkout, fixture_python, browser,
                       reader="word-following", wrap="native", apply_label=arm)
        print(f"{arm} {trial.name} exit {code}", flush=True)
        return arm, trial.name, code

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for arm, name, code in pool.map(launch, product(ARMS, TRIALS)):
            codes[arm][name] = code
    save(output / "exit-codes.json", codes)
    if frozen != _manifest(_toolchain(fixture_python)):
        raise ValueError("The label comparison inputs or toolchain changed during measurement")
    pairs = read_pairs(output)
    save(output / "measurement.json", _receipt(frozen, pairs))
    return write_brief(output / "brief", pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run", help="measure six paired searches in fresh DeckLab fixtures")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    review = sub.add_parser("replay", help="recheck saved evidence and rebuild the brief offline")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        decision = run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    else:
        decision = replay(args.folder, args.output)
    print(decision["recommendation"])


if __name__ == "__main__":
    main()
