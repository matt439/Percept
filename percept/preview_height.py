"""Measure the two-line draft count at its original height and below the Marwyn heading."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SCAN_STRATEGIES
from .draft_wrap import read
from .preview_height_brief import write_brief
from .preview_height_evidence import read_height_trial
from .preview_height_geometry import verify_preview_pair
from .suite_matrix import _digest, _toolchain
from .undo_placement import PROFILES, Trial, _inputs, _launch


WRAPS = ("after-open", "after-open-high")
TRIALS = tuple(Trial(profile, search, "native") for profile, search in product(PROFILES, SCAN_STRATEGIES))


def _manifest(toolchain):
    paths = set(_inputs()) | {
        "percept/preview_height.py", "percept/preview_height_brief.py", "percept/preview_height_evidence.py",
        "percept/preview_height_geometry.py", "percept/reading_benchmark.py",
        "percept/undo_placement_brief.py", "percept/benchmark_report.py", "percept/suite_viewer.html",
    }
    # Git may change source line endings when checking out the measured revision.
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for name in sorted(paths)}
    return dict(application_revision=PIN, toolchain=toolchain, inputs=hashes,
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25, seed=0, max_looks=40,
                reader="follow-line", fixation="viewport centre", undo="native", wraps=list(WRAPS),
                higher="Place the existing padded status immediately after the Marwyn heading.",
                required_lines=["98 open", "slots"], trials=[t.name for t in TRIALS],
                priority="Compare recovery placements only if the higher count gains narrow Apply and both "
                         "narrow searches, both reference searches and the full controls verify count and Apply.")


def _pairs(folder):
    codes = read(folder, "exit-codes.json")
    expected = {wrap: {t.name: 0 for t in TRIALS} for wrap in WRAPS}
    if codes != expected or any(type(code) is not int for block in codes.values() for code in block.values()):
        raise ValueError("The height comparison requires twelve complete, successful fixture exits")
    pairs = []
    for trial in TRIALS:
        baseline, higher = [read_height_trial(folder / wrap, trial, wrap, codes[wrap][trial.name]) for wrap in WRAPS]
        if not all(row["fixture_qualified"] for row, _ in (baseline, higher)):
            raise ValueError(f"{trial.name}: a preview fixture failed qualification")
        if baseline[0]["fixed_sha256"] != higher[0]["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the paired preview conditions differ")
        geometry = verify_preview_pair(*(folder / wrap / trial.name for wrap in WRAPS))
        pairs.append(dict(profile=trial.profile, search=trial.search, geometry=geometry,
                          baseline=baseline, higher=higher))
    if any(p["geometry"] != pairs[0]["geometry"] for p in pairs[1:]):
        raise ValueError("The qualified preview geometry differed between searches or profiles")
    if len({(p["baseline"][0]["browser_version"], p["baseline"][0]["playwright_version"]) for p in pairs}) != 1:
        raise ValueError("Browser or Playwright versions differed across the study")
    return pairs


def _receipt(frozen, pairs, *, arm_count=2):
    return dict(manifest_sha256=_digest(frozen), qualified_episodes=arm_count * len(pairs), evidence_sha256=_digest(pairs))


def replay(folder, output):
    """Recheck the private evidence and rebuild only the public report."""
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"]):
        raise ValueError("The study inputs differ from the frozen preview comparison")
    pairs = _pairs(folder)
    if read(folder, "measurement.json") != _receipt(frozen, pairs):
        raise ValueError("The recorded height comparison differs from the episode evidence")
    return write_brief(Path(output), pairs)


def run(checkout, fixture_python, output, jobs=3, browser=None):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside the DeckLab checkout")
    frozen = _manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    codes = {}
    for wrap in WRAPS:
        (output / wrap / "logs").mkdir(parents=True)
        codes[wrap] = {}

    def launch(condition):
        wrap, trial = condition
        code = _launch(output / wrap, trial, 375, "enlarged", checkout, fixture_python, browser,
                       reader="follow-line", wrap=wrap)
        print(f"{wrap} {trial.name} exit {code}", flush=True)
        return wrap, trial.name, code

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for wrap, name, code in pool.map(launch, product(WRAPS, TRIALS)):
            codes[wrap][name] = code
    save(output / "exit-codes.json", codes)
    if frozen != _manifest(_toolchain(fixture_python)):
        raise ValueError("The study inputs or toolchain changed during measurement")
    pairs = _pairs(output)
    save(output / "measurement.json", _receipt(frozen, pairs))
    return write_brief(output / "brief", pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    measure = actions.add_parser("run", help="compare the two status positions in twelve fresh fixtures")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    review = actions.add_parser("replay", help="rebuild the offline brief from a completed measurement")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        summary = run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    else:
        summary = replay(args.folder, args.output)
    print(summary["recommendation"])


if __name__ == "__main__":
    main()
