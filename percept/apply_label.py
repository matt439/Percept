"""Compare two labels on the same Apply button in the enlarged DeckLab draft preview."""
from hashlib import sha256
from pathlib import Path

from .apply_label_brief import PRIORITY, write_brief
from .apply_label_evidence import ARMS, read_pairs
from .core import ROOT
from .decklab import PIN
from .preview_comparison import measure, run_cli, verified_pairs
from .preview_height import TRIALS
from .undo_placement import _inputs


def _manifest(toolchain):
    paths = set(_inputs()) | {f"percept/{name}" for name in (
        "apply_label.py", "apply_label.cjs", "apply_label_evidence.py", "apply_label_brief.py",
        "preview_comparison.py", "word_following_reader.py", "preview_height.py", "preview_height_evidence.py",
        "preview_height_brief.py", "preview_width_geometry.py", "reading_benchmark.py", "benchmark.py", "benchmark_report.py",
        "undo_placement_brief.py", "suite_viewer.html")}
    hashes = {path: sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for path in sorted(paths)}
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=hashes,
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25, fixation_css_px=[187.5, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", undo="native",
                arms=ARMS, trials=[trial.name for trial in TRIALS], priority=PRIORITY)


def replay(folder, output):
    return write_brief(output, verified_pairs(folder, _manifest, read_pairs))


def run(checkout, fixture_python, output, jobs=3, browser=None):
    arms = {arm: dict(apply_label=arm) for arm in ARMS}
    pairs = measure(checkout, fixture_python, output, jobs, browser, arms, _manifest, read_pairs)
    return write_brief(Path(output) / "brief", pairs)


def main():
    run_cli(__doc__, run, replay)


if __name__ == "__main__":
    main()
