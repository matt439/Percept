"""Compare the ordinary and padded draft counts at their original height on a 375 px phone."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN
from .draft_wrap import read
from .preview_height import TRIALS, _receipt
from .preview_height_evidence import read_height_trial
from .preview_width_brief import write_brief
from .preview_width_geometry import verify_wrap_pair
from .suite_matrix import _toolchain
from .undo_placement import _inputs, _launch


ARMS = {"padded": "after-open", "ordinary": "native"}


def _manifest(toolchain):
    paths = set(_inputs()) | {f"percept/{name}" for name in (
        "preview_width.py", "preview_width_geometry.py", "preview_width_brief.py", "preview_height.py",
        "preview_height_evidence.py", "preview_height_brief.py", "reading_benchmark.py", "benchmark.py",
        "benchmark_report.py", "undo_placement_brief.py", "suite_viewer.html",
    )}
    return dict(application_revision=PIN, toolchain=toolchain, viewport_css_px=[375, 852], dpr=2,
                text_scale=1.25, seed=0, max_looks=40, reader="follow-line", fixation_css_px=[187.5, 426],
                undo="native", status_position="original", arms=ARMS, trials=[t.name for t in TRIALS],
                priority="Use the ordinary preview for a placement comparison if both narrow searches "
                         "verify the count and apply the draft while the reference and full controls retain Apply. "
                         "If both layouts miss narrow, prefer more remaining looks on both working reference paths.",
                inputs={path: sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                        for path in sorted(paths)})


def _pairs(folder):
    codes = read(folder, "exit-codes.json")
    expected = {wrap: {t.name: 0 for t in TRIALS} for wrap in ARMS.values()}
    if codes != expected or any(type(code) is not int for block in codes.values() for code in block.values()):
        raise ValueError(f"Expected twelve successful preview fixtures. See the logs under {folder}")
    pairs, versions = [], set()
    for trial in TRIALS:
        runs = {}
        for arm, wrap in ARMS.items():
            row, steps = read_height_trial(folder / wrap, trial, wrap, codes[wrap][trial.name])
            if not row["fixture_qualified"] or row["initial_fixation"] != {"x": 187.5, "y": 426}:
                raise ValueError(f"{wrap}/{trial.name}: fixture or starting fixation differs from the declaration")
            versions.add((row["browser_version"], row["playwright_version"]))
            runs[arm] = row, steps
        if runs["ordinary"][0]["fixed_sha256"] != runs["padded"][0]["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the paired preview conditions differ")
        geometry = verify_wrap_pair(folder / ARMS["padded"] / trial.name, folder / ARMS["ordinary"] / trial.name)
        pairs.append(dict(profile=trial.profile, search=trial.search, geometry=geometry, **runs))
    if len(versions) != 1 or any(pair["geometry"] != pairs[0]["geometry"] for pair in pairs):
        raise ValueError("Browser, Playwright or measured geometry changed across the study")
    return pairs


def replay(folder, output):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"]):
        raise ValueError("The current inputs differ from the frozen preview comparison")
    pairs = _pairs(folder)
    if read(folder, "measurement.json") != _receipt(frozen, pairs):
        raise ValueError("The preview measurement differs from the saved episode evidence")
    return write_brief(output, pairs)


def run(checkout, fixture_python, output, jobs=3, browser=None):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside the DeckLab checkout")
    frozen = _manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    codes = {wrap: {} for wrap in ARMS.values()}
    for wrap in codes:
        (output / wrap / "logs").mkdir(parents=True)

    def launch(condition):
        wrap, trial = condition
        code = _launch(output / wrap, trial, 375, "enlarged", checkout, fixture_python, browser,
                       reader="follow-line", wrap=wrap)
        print(f"{wrap} {trial.name} exit {code}", flush=True)
        return wrap, trial.name, code

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for wrap, name, code in pool.map(launch, product(ARMS.values(), TRIALS)):
            codes[wrap][name] = code
    save(output / "exit-codes.json", codes)
    if frozen != _manifest(_toolchain(fixture_python)):
        raise ValueError("The preview comparison inputs or toolchain changed during measurement")
    pairs = _pairs(output)
    save(output / "measurement.json", _receipt(frozen, pairs))
    return write_brief(output / "brief", pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    measure = actions.add_parser("run", help="compare count wrapping in twelve fresh browser fixtures")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    review = actions.add_parser("replay", help="recheck the saved evidence and rebuild the offline brief")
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
