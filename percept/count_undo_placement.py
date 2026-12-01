"""Compare three Undo placements after moving the enlarged DeckLab draft count above Apply."""
from functools import partial
from pathlib import Path

from .count_undo_brief import PRIORITY, write_brief, write_width_brief
from .count_undo_evidence import LAYOUTS, read_pairs
from .decklab import PIN
from .draft_wrap import read
from .preview_comparison import (count_preview_inputs, measure, measure_widths, run_cli, verified_pairs,
                                 verified_widths, width_manifest)
from .preview_height import TRIALS
from .suite_matrix import _toolchain
from .undo_placement import Trial


WIDTHS = (375, 393)


def _trials_by_layout():
    return {layout: [Trial(path.profile, path.search, layout) for path in TRIALS] for layout in LAYOUTS}


def _manifest(toolchain, width=375):
    hashes = count_preview_inputs("count_undo_placement.py", "count_undo_evidence.py", "count_undo_brief.py")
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
    return width_manifest(toolchain, WIDTHS, "enlarged", _manifest)


def run_both_widths(checkout, fixture_python, output, jobs=3, browser=None):
    frozen = _study_manifest(_toolchain(fixture_python))
    by_width = measure_widths(checkout, fixture_python, output, jobs, browser, "enlarged", frozen, _measure_width)
    return write_width_brief(Path(output) / "brief", by_width)


def replay(folder, output):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen.get("version") == 1:
        return write_brief(output, verified_pairs(folder, _manifest, read_pairs))
    by_width = verified_widths(folder, "enlarged", _study_manifest, _manifest, read_pairs)
    return write_width_brief(output, by_width)


def main():
    run_cli(__doc__, run, replay, run_both_widths=run_both_widths)


if __name__ == "__main__":
    main()
