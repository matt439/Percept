"""Compare ordinary and count-above-Apply DeckLab previews at default text and both phone widths."""
from functools import partial
from pathlib import Path

from .decklab import PIN
from .default_preview_brief import PRIORITY, WIDTHS, write_brief
from .default_preview_evidence import ARMS, TRIALS, read_pairs
from .preview_comparison import count_preview_inputs, measure, measure_widths, run_cli, verified_widths, width_manifest
from .suite_matrix import _toolchain


def _manifest(toolchain, width):
    inputs = count_preview_inputs("default_preview.py", "default_preview_evidence.py", "default_preview_brief.py",
                                  "count_undo_brief.py", "count_undo_evidence.py")
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=inputs,
                viewport_css_px=[width, 852], dpr=2, rendering="default", text_scale=1, fixation_css_px=[width / 2, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", undo="native-plus-raised",
                arms=ARMS, trials={arm: [t.name for t in TRIALS] for arm in ARMS}, priority=PRIORITY)


def _study_manifest(toolchain):
    return width_manifest(toolchain, WIDTHS, "default", _manifest)


def _measure_width(checkout, fixture_python, output, jobs, browser, width):
    return measure(checkout, fixture_python, output, jobs, browser, ARMS, partial(_manifest, width=width),
                   partial(read_pairs, width=width), trials_by_arm={arm: TRIALS for arm in ARMS}, rendering="default")


def run(checkout, fixture_python, output, jobs=3, browser=None):
    frozen = _study_manifest(_toolchain(fixture_python))
    by_width = measure_widths(checkout, fixture_python, output, jobs, browser, "default", frozen, _measure_width)
    return write_brief(Path(output) / "brief", by_width)


def replay(folder, output):
    by_width = verified_widths(folder, "default", _study_manifest, _manifest, read_pairs)
    return write_brief(output, by_width)


def main():
    run_cli(__doc__, run, replay)


if __name__ == "__main__":
    main()
