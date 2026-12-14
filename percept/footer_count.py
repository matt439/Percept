"""Compare ordinary and nonbreaking count text in the DeckLab draft footer at two widths and text sizes."""
from functools import partial
from pathlib import Path

from .benchmark import save
from .decklab import PIN
from .draft_wrap import read
from .footer_count_brief import CONDITIONS, PRIORITY, write_brief
from .footer_count_evidence import ARMS, TRIALS, read_pairs
from .preview_comparison import count_preview_inputs, measure, run_cli, verified_pairs
from .suite_matrix import _digest, _toolchain


def _manifest(toolchain, width, rendering):
    inputs = count_preview_inputs("footer_count.py", "footer_count_evidence.py", "footer_count_brief.py",
                                  "default_preview_evidence.py", "default_preview_brief.py",
                                  "count_undo_brief.py", "count_undo_evidence.py")
    return dict(version=1, application_revision=PIN, toolchain=toolchain, inputs=inputs,
                viewport_css_px=[width, 852], dpr=2, rendering=rendering,
                text_scale={"default": 1, "enlarged": 1.25}[rendering], fixation_css_px=[width / 2, 426],
                seed=0, max_looks=40, reader="word-following", wrap="native", undo="native-plus-raised",
                arms=ARMS, trials={arm: [trial.name for trial in TRIALS] for arm in ARMS}, priority=PRIORITY)


def _study_manifest(toolchain):
    return dict(version=1, toolchain=toolchain, blocks={
        f"w{width}-{rendering}": _digest(_manifest(toolchain, width, rendering))
        for width, rendering in CONDITIONS})


def _block(folder, width, rendering, frozen):
    block = folder / f"w{width}-{rendering}"
    if _digest(read(block, "frozen-inputs.json")) != frozen["blocks"][block.name]:
        raise ValueError(f"{block.name}: conditions differ from the frozen footer comparison")
    return block


def run(checkout, fixture_python, output, jobs=3, browser=None):
    output = Path(output).resolve()
    if jobs < 1 or output.is_relative_to(Path(checkout).resolve()):
        raise ValueError("Choose positive jobs and a fresh output directory outside DeckLab")
    frozen = _study_manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    by_condition = {}
    for width, rendering in CONDITIONS:
        block = output / f"w{width}-{rendering}"
        print(f"Measuring {block.name}", flush=True)
        by_condition[width, rendering] = measure(
            checkout, fixture_python, block, jobs, browser, ARMS,
            partial(_manifest, width=width, rendering=rendering),
            partial(read_pairs, width=width, rendering=rendering),
            trials_by_arm={arm: TRIALS for arm in ARMS}, rendering=rendering)
        _block(output, width, rendering, frozen)
    return write_brief(output / "brief", by_condition)


def replay(folder, output):
    folder = Path(folder)
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _study_manifest(frozen["toolchain"]):
        raise ValueError("The study inputs differ from the frozen four-condition footer comparison")
    by_condition = {}
    for width, rendering in CONDITIONS:
        block = _block(folder, width, rendering, frozen)
        by_condition[width, rendering] = verified_pairs(
            block, partial(_manifest, width=width, rendering=rendering),
            partial(read_pairs, width=width, rendering=rendering))
    return write_brief(output, by_condition)


if __name__ == "__main__":
    run_cli(__doc__, run, replay)
