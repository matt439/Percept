"""Compare three Undo placements after moving the enlarged DeckLab draft count above Apply."""
from functools import partial
from hashlib import sha256
from pathlib import Path

from .benchmark import save
from .core import ROOT
from .count_undo_brief import PRIORITY, write_brief, write_width_brief
from .count_undo_evidence import LAYOUTS, read_pairs
from .decklab import PIN
from .draft_wrap import read
from .preview_comparison import measure, run_cli, verified_pairs
from .preview_height import TRIALS
from .suite_matrix import _digest, _toolchain
from .undo_placement import Trial, _inputs


WIDTHS = (375, 393)


def _trials_by_layout():
    return {layout: [Trial(path.profile, path.search, layout) for path in TRIALS] for layout in LAYOUTS}


def _manifest(toolchain, width=375):
    paths = set(_inputs()) | {f"percept/{name}" for name in (
        "count_undo_placement.py", "count_undo_evidence.py", "count_undo_brief.py",
        "count_placement.cjs", "count_placement_geometry.py", "count_placement_evidence.py",
        "apply_label.cjs", "apply_label_evidence.py", "apply_label_brief.py",
        "preview_comparison.py", "word_following_reader.py", "preview_height.py", "preview_height_evidence.py",
        "preview_height_brief.py", "preview_width_geometry.py", "reading_benchmark.py",
        "undo_placement_brief.py", "benchmark_report.py", "suite_viewer.html")}
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for name in sorted(paths)}
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=hashes,
                viewport_css_px=[width, 852], dpr=2, text_scale=1.25, fixation_css_px=[width / 2, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", apply_label="short",
                count_placement="beside-actions", arms=list(LAYOUTS),
                trials={arm: [t.name for t in trials] for arm, trials in _trials_by_layout().items()},
                priority=PRIORITY)


def _measure_width(checkout, fixture_python, output, jobs, browser, width):
    arms = {layout: dict(apply_label="short", count_placement="beside-actions") for layout in LAYOUTS}
    return measure(checkout, fixture_python, output, jobs, browser, arms, partial(_manifest, width=width),
                   partial(read_pairs, width=width), trials_by_arm=_trials_by_layout())


def run(checkout, fixture_python, output, jobs=3, browser=None):
    pairs = _measure_width(checkout, fixture_python, output, jobs, browser, 375)
    return write_brief(Path(output) / "brief", pairs)


def _study_manifest(toolchain):
    # Freeze both sets of conditions before measuring the first width.
    return dict(version=2, toolchain=toolchain, widths=list(WIDTHS), blocks={
        f"w{width}-enlarged": _digest(_manifest(toolchain, width)) for width in WIDTHS})


def _check_block(folder, frozen):
    if _digest(read(folder, "frozen-inputs.json")) != frozen["blocks"][folder.name]:
        raise ValueError(f"{folder.name}: conditions differ from the original two-width study declaration")


def run_both_widths(checkout, fixture_python, output, jobs=3, browser=None):
    output = Path(output).resolve()
    if jobs < 1 or output.is_relative_to(Path(checkout).resolve()):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    frozen = _study_manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    by_width = {}
    for width in WIDTHS:
        block = output / f"w{width}-enlarged"
        by_width[width] = _measure_width(checkout, fixture_python, block, jobs, browser, width)
        _check_block(block, frozen)
    return write_width_brief(output / "brief", by_width)


def replay(folder, output):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen.get("version") == 1:
        return write_brief(output, verified_pairs(folder, _manifest, read_pairs))
    if frozen != _study_manifest(frozen["toolchain"]):
        raise ValueError("The current study inputs differ from the frozen two-width comparison")
    by_width = {}
    for width in WIDTHS:
        block = folder / f"w{width}-enlarged"
        _check_block(block, frozen)
        by_width[width] = verified_pairs(block, partial(_manifest, width=width), partial(read_pairs, width=width))
    return write_width_brief(output, by_width)


def main():
    run_cli(__doc__, run, replay, run_both_widths=run_both_widths)


if __name__ == "__main__":
    main()
