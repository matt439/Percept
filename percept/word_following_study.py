"""Compare readers on the ordinary enlarged DeckLab preview, then qualify eligible Undo paths."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
import shutil
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SUITE
from .draft_wrap import read, status_words
from .preview_height import TRIALS
from .preview_height_evidence import read_height_trial
from .preview_width_geometry import _status_start
from .suite_matrix import _digest, _toolchain
from .undo_placement import PRIORITY, _analyze, _inputs, _launch, trials
from .word_following_brief import CURRENT, PROPOSED, READERS, placement_eligible, write_brief


BLOCK = "w375-enlarged"


def _manifest(toolchain, scene_receipt):
    paths = set(_inputs()) | {f"percept/{name}" for name in (
        "word_following_study.py", "word_following_reader.py", "word_following_brief.py",
        "draft_line_reader.py", "preview_height.py", "preview_height_evidence.py", "preview_height_brief.py",
        "preview_width_geometry.py", "reading_benchmark.py", "undo_placement_brief.py",
        "benchmark.py", "benchmark_report.py", "suite_viewer.html")}
    inputs = {path: sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in sorted(paths)}
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=inputs, scene=scene_receipt,
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25, seed=0, max_looks=40,
                fixation_css_px=[187.5, 426], wrap="native", readers=list(READERS),
                native_trials=[t.name for t in TRIALS], placement_trials=[t.name for t in trials()],
                gate="Both readers must verify count and Apply on both reference and full structured paths, "
                     "and the individual-word reader must also verify count and Apply on both narrow paths.",
                placement_priority=PRIORITY)


def _geometry(evidence, row):
    capture = read(evidence, "preview.json")
    actual = read(evidence, "summary.json")["draft_wrap"]["preview"]["actual"]
    if (capture != read(evidence, "draft-wrap-original.json") or capture["scope"] != "open dialog"
            or actual["padding_inline_css_px"] != 0 or actual["padding_inline_end_css_px"] != 0
            or row["preview_lines"] != {"original_lines": ["98 open slots"], "actual_lines": ["98 open slots"]}
            or set(row["boxes"]) != {"native"} or not row["boxes"]["native"]):
        raise ValueError("Expected the ordinary one-line status at its original height and native Undo alone")
    _status_start(capture, actual)
    buttons = {b["label"]: b["bounds"] for b in capture["controls"] if not b["disabled"]}
    if len(capture["controls"]) != 4 or set(buttons) != {"×", "Cancel", "Preview draft", "Use this draft"}:
        raise ValueError("Expected all four ordinary preview buttons to be enabled")
    return dict(ordinary_words=status_words(capture, actual), font_css_px=actual["font_css_px"],
                buttons=buttons, native_undo=row["boxes"]["native"])


def _pairs(folder):
    pairs, versions = [], set()
    codes = {reader: _check_exits(folder / reader / BLOCK, TRIALS, "native-exit-codes.json")
             for reader in READERS}
    for trial in TRIALS:
        pair = dict(profile=trial.profile, search=trial.search)
        for reader in READERS:
            block = folder / reader / BLOCK
            row, steps = read_height_trial(block, trial, "native", codes[reader][trial.name], compare_reader=reader)
            if (not row["fixture_qualified"] or row["initial_fixation"] != {"x": 187.5, "y": 426}
                    or row["seed"] != 0):
                raise ValueError(f"{reader}/{trial.name}: the fixture or starting condition differs")
            geometry = _geometry(block / trial.name / SUITE, row)
            if pair.setdefault("geometry", geometry) != geometry:
                raise ValueError(f"{trial.name}: the two readers received different previews or Undo bounds")
            versions.add((row["browser_version"], row["playwright_version"]))
            pair[reader] = row, steps
        if pair[CURRENT][0]["fixed_sha256"] != pair[PROPOSED][0]["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the paired starting conditions differ")
        pairs.append(pair)
    if len(versions) != 1 or any(p["geometry"] != pairs[0]["geometry"] for p in pairs):
        raise ValueError("Preview geometry or browser dependencies differed across the study")
    return pairs


def _check_exits(block, selected, file="exit-codes.json"):
    codes = read(block, file)
    if (codes != {t.name: int(t.control == "broken") for t in selected}
            or any(type(code) is not int for code in codes.values())):
        raise ValueError(f"The completed fixtures differ from the declared trials. Inspect {block / 'logs'}")
    return codes


def _placements(folder, pairs):
    eligible = placement_eligible(pairs)
    _check_exits(folder / CURRENT / BLOCK, TRIALS)
    _check_exits(folder / PROPOSED / BLOCK, trials() if eligible else TRIALS)
    if not eligible:
        return None
    result = _analyze(folder / PROPOSED, 375, "enlarged", read(folder, "reproduction.json"),
                      reader=PROPOSED, wrap="native")
    for pair in result["pairs"]:
        if not (pair["control_expectation_met"] if pair["control"] else pair["comparable"]):
            raise ValueError(f"Unqualified placement comparison: {pair['candidate_run']['directory']}")
    return result


def _measurement(frozen, pairs, placement):
    return dict(manifest_sha256=_digest(frozen), episodes=len(TRIALS) + (len(trials()) if placement else len(TRIALS)),
                native_evidence_sha256=_digest(pairs), placement_sha256=_digest(placement) if placement else None)


def replay(folder, output):
    from .word_following_scene import qualified_scene

    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"], qualified_scene(folder / "scene")):
        raise ValueError("The study inputs or controlled-scene evidence differ from the frozen measurement")
    pairs = _pairs(folder)
    placement = _placements(folder, pairs)
    if read(folder, "measurement.json") != _measurement(frozen, pairs, placement):
        raise ValueError("The completed measurement differs from the saved fixture evidence")
    return write_brief(output, pairs, placement)


def run(checkout, fixture_python, scene, output, jobs=3, browser=None):
    from .word_following_scene import RECEIPT_FILES, qualified_scene

    checkout, scene, output = Path(checkout).resolve(), Path(scene).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    frozen = _manifest(_toolchain(fixture_python), qualified_scene(scene))
    output.mkdir(parents=True, exist_ok=False)
    for name in RECEIPT_FILES:
        dest = output / "scene" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(scene / name, dest)
    if qualified_scene(output / "scene") != frozen["scene"]:
        raise ValueError("The local scene copy differs from the qualification used to open the study")
    save(output / "frozen-inputs.json", frozen)
    command = ["python", "-m", "percept.word_following_study", "run", "--decklab", str(checkout),
               "--fixture-python", str(fixture_python), "--scene", str(scene), "--jobs", str(jobs),
               "--output", "artifacts/my-word-following-study"]
    if browser:
        command += ["--browser", str(browser)]
    save(output / "reproduction.json", [subprocess.list2cmdline(command),
         "python -m percept.word_following_study replay artifacts/my-word-following-study --output "
         "artifacts/my-word-following-brief"])
    codes = {reader: {} for reader in READERS}
    for reader in READERS:
        (output / reader / BLOCK / "logs").mkdir(parents=True)

    def launch(condition):
        reader, trial = condition
        code = _launch(output / reader / BLOCK, trial, 375, "enlarged", checkout, fixture_python, browser,
                       reader=reader, wrap="native")
        print(f"{reader} {trial.name} exit {code}", flush=True)
        return reader, trial.name, code

    def measure(conditions):
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for reader, name, code in pool.map(launch, conditions):
                codes[reader][name] = code
        if frozen != _manifest(_toolchain(fixture_python), frozen["scene"]):
            raise ValueError("The reader study inputs or toolchain changed during measurement")

    measure(product(READERS, TRIALS))
    for reader in READERS:
        save(output / reader / BLOCK / "native-exit-codes.json", codes[reader])
    pairs = _pairs(output)
    if placement_eligible(pairs):
        measure((PROPOSED, t) for t in trials() if t not in TRIALS)
    for reader in READERS:
        save(output / reader / BLOCK / "exit-codes.json", codes[reader])
    placement = _placements(output, pairs)
    save(output / "measurement.json", _measurement(frozen, pairs, placement))
    return replay(output, output / "brief")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run")
    for flag in ("decklab", "scene", "output"):
        measure.add_argument("--" + flag, type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--jobs", type=int, default=3)
    measure.add_argument("--browser", type=Path)
    review = sub.add_parser("replay")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        decision = run(args.decklab, args.fixture_python, args.scene, args.output, args.jobs, args.browser)
    else:
        decision = replay(args.folder, args.output)
    print(decision["recommendation"])


if __name__ == "__main__":
    main()
