"""Compare three Undo placements after moving the enlarged DeckLab draft count above Apply."""
from hashlib import sha256
from pathlib import Path

from .core import ROOT
from .count_undo_brief import PRIORITY, write_brief
from .count_undo_evidence import LAYOUTS, read_pairs
from .decklab import PIN
from .preview_comparison import measure, run_cli, verified_pairs
from .preview_height import TRIALS
from .undo_placement import Trial, _inputs


def _trials_by_layout():
    return {layout: [Trial(path.profile, path.search, layout) for path in TRIALS] for layout in LAYOUTS}


def _manifest(toolchain):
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
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25, fixation_css_px=[187.5, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", apply_label="short",
                count_placement="beside-actions", arms=list(LAYOUTS),
                trials={arm: [t.name for t in trials] for arm, trials in _trials_by_layout().items()},
                priority=PRIORITY)


def replay(folder, output):
    return write_brief(output, verified_pairs(folder, _manifest, read_pairs))


def run(checkout, fixture_python, output, jobs=3, browser=None):
    arms = {layout: dict(apply_label="short", count_placement="beside-actions") for layout in LAYOUTS}
    pairs = measure(checkout, fixture_python, output, jobs, browser, arms, _manifest, read_pairs,
                    trials_by_arm=_trials_by_layout())
    return write_brief(Path(output) / "brief", pairs)


def main():
    run_cli(__doc__, run, replay)


if __name__ == "__main__":
    main()
