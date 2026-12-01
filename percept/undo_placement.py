"""Compare four DeckLab Undo placements at two text sizes and two phone widths."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .core import ROOT
from .decklab import PIN, SCAN_STRATEGIES, SUITE
from .decklab_tasks import UNDO_ROUTES
from .draft_line_routes import _same_search
from .draft_wrap import read
from .replay import _public_steps
from .suite_matrix import _digest, _toolchain, compare, input_hashes, read_episode
from .suite_types import Scenario, SuiteCase


WIDTHS = (393, 375)
RENDERINGS = ("enlarged", "default")
CANDIDATES = ("native-plus-raised", "native-plus-heading", "native-plus-row")
PROFILES = ("narrow", "reference", "full")
PRIORITY = ("Restore the original editor on all four constrained paths. Prefer native alone when eligible, "
            "then the existing raised button. Keep tied new placements visible.")


@dataclass(frozen=True)
class Trial:
    profile: str
    search: str
    layout: str
    control: str | None = None

    @property
    def name(self):
        treatment = {"unchanged": "unchanged-repeat", "broken": "broken-heading"}.get(self.control, self.layout)
        return f"{self.profile}-{self.search}-{treatment}"

    def case(self, rendering):
        scenario = Scenario(f"placement-{self.control or self.layout}", UNDO_ROUTES.layouts[self.layout],
                            UNDO_ROUTES, self.layout, self.control)
        return SuiteCase(scenario, self.profile, rendering, self.search)


def trials():
    # A matched block has four independent episodes with one common native reference.
    designs = [Trial(*args) for args in product(PROFILES, SCAN_STRATEGIES, ("native", *CANDIDATES))]
    return designs + [Trial("full", "coverage", "native", "unchanged"),
                      Trial("full", "coverage", "native-plus-heading", "broken")]


def _inputs():
    inputs = input_hashes()
    for name in ("undo_placement.py", "draft_line_reader.py", "draft_line_routes.py", "draft_wrap.cjs",
                 "draft_wrap.py", "route_fixture.py", "route_evidence.py", "decklab_undo_routes.cjs"):
        key = f"percept/{name}"
        inputs[key] = sha256((ROOT / key).read_bytes()).hexdigest()
    return inputs


def _manifest(runtime):
    return dict(version=1, application_revision=PIN, priority=PRIORITY, primary_width=393, reserved_width=375,
                viewport_height=852, dpr=2, max_looks=40, renderings={
                    "default": {"reader": "standard", "preview": "native"},
                    "enlarged": {"reader": "follow-line", "preview": "after-open"}},
                blocks=[f"w{w}-{r}" for w, r in product(WIDTHS, RENDERINGS)],
                trials=[dict(name=t.name, **vars(t)) for t in trials()],
                common_baseline="native within each width, rendering, profile and search",
                inputs=_inputs(), toolchain=runtime)


def _launch(block, trial, width, rendering, checkout, fixture_python, browser, *, reader=None, wrap=None,
            apply_label=None, count_placement=None):
    command = [sys.executable, "-m", "percept.decklab", "--decklab", str(checkout),
               "--fixture-python", str(fixture_python), "--output", str(block / trial.name),
               "--task", UNDO_ROUTES.id, "--viewport-width", str(width), "--rendering", rendering,
               "--policy", trial.profile, "--scan-strategy", trial.search, "--layout", trial.layout]
    if reader is not None:
        command += ["--draft-reader", reader]
    elif rendering == "enlarged":
        command += ["--draft-reader", "follow-line"]
        if wrap is None:
            wrap = "after-open"
    if wrap is not None:
        command += ["--draft-wrap", wrap]
    if apply_label is not None:
        command += ["--apply-label", apply_label]
    if count_placement is not None:
        command += ["--count-placement", count_placement]
    if trial.control == "broken":
        command.append("--broken-fixture")
    if browser:
        command += ["--browser", str(browser)]
    with (block / "logs" / f"{trial.name}.txt").open("x", encoding="utf-8") as log:
        return subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False).returncode


def _read_trial(block, trial, width, rendering, code, *, reader=None, wrap="after-open"):
    from .draft_wrap import qualified_route_preview

    folder = block / trial.name
    row = read_episode(folder, f"{block.name}/{trial.name}", trial.case(rendering), trial.layout, code)
    if row["evidence_errors"] or not row["policy_valid"]:
        raise ValueError(f"{row['directory']}: {row['evidence_errors']} (see logs/{trial.name}.txt)")
    evidence = folder / SUITE
    summary, trace = read(evidence, "summary.json"), read(evidence, "policy-trace.json")
    viewport = dict(width=width, height=852, dpr=2)
    if (summary["rendering"]["actual"]["viewport"] != viewport or summary["unexpected_write_requests"]
            or row["budgets"]["looks_remaining"] != 40 or not row["start_sha256"]
            or not all(bool(m["steps"]) == m["verified"] for m in row["milestones"])):
        raise ValueError(f"{row['directory']}: viewport, budgets, milestones or fixture writes differ")
    if reader is None:
        reader = "follow-line" if rendering == "enlarged" else "standard"
    if any(source.get("draft_reader", "standard") != reader for source in (summary["policy"], trace)):
        raise ValueError(f"{row['directory']}: unexpected draft reader")
    if rendering == "enlarged":
        row["preview_lines"] = qualified_route_preview(folder, width, wrap)
    elif reader == "word-following" and wrap == "native" and "count_placement" in summary:
        row["preview_lines"] = qualified_route_preview(folder, width, wrap, rendering="default")
    elif "draft_wrap" in summary:
        raise ValueError(f"{row['directory']}: default text requires the ordinary preview")
    else:
        preview = read(evidence, "preview.json")
        if any(read(evidence, f"route-proof-{route}-preview.json") != preview
               for route in summary["treatment"]["route_probes"]):
            raise ValueError(f"{row['directory']}: an independent probe used a different default preview")
    row["boxes"] = summary["recovery_routes"]["boxes"]
    row["anchor"] = summary["treatment"].get("anchor")
    row["browser_version"] = summary["browser_version"]
    row["playwright_version"] = summary["playwright_core_version"]
    return row, _public_steps(trace)


def _analyze(folder, width, rendering, commands, *, reader=None, wrap="after-open"):
    block = folder / f"w{width}-{rendering}"
    codes = read(block, "exit-codes.json")
    if set(codes) != {t.name for t in trials()} or any(type(code) is not int for code in codes.values()):
        raise ValueError(f"Incomplete fixture exit codes for {block.name}")
    if reader is None:
        reader = "standard" if rendering == "default" else "follow-line"
    episodes = {t: _read_trial(block, t, width, rendering, codes[t.name], reader=reader, wrap=wrap)
                for t in trials()}
    pairs = []
    for t, (right, after) in episodes.items():
        if t.layout == "native" and t.control is None:
            continue
        left, before = episodes[Trial(t.profile, t.search, "native")]
        same = _same_search(left, before, right, after)
        pair = compare(t.case(rendering), left, right, True)
        if not same:
            pair.update(comparable=False, outcome="inconclusive", observed_look_delta=None)
            pair["reasons"].append("Projected searches differed before the placement could take effect.")
            if t.control:
                pair["control_expectation_met"] = False
        pair.update(matched_search_through_apply=same, priority=PRIORITY)
        pairs.append(pair)
    return dict(width=width, rendering=rendering, reader=reader,
                pairs=pairs, stable_inputs=True, application_revision=PIN, reproduction=commands,
                traces={row["directory"]: steps for row, steps in episodes.values()})


def replay(folder, output):
    from .undo_placement_brief import write_brief

    folder, output = Path(folder).resolve(), Path(output).resolve()
    frozen = read(folder, "frozen-inputs.json")
    if frozen != _manifest(frozen["toolchain"]):
        raise ValueError("The saved experiment declaration differs from the current study inputs")
    if read(folder, "measurement.json") != dict(verified_manifest_sha256=_digest(frozen),
                                                episodes=len(trials()) * len(frozen["blocks"])):
        raise ValueError("The completed measurement does not match the frozen declaration")
    commands = read(folder, "reproduction.json")
    summaries = [_analyze(folder, w, r, commands) for w, r in product(WIDTHS, RENDERINGS)]
    return write_brief(output, summaries)


def run(checkout, fixture_python, output, jobs=3, browser=None):
    checkout, output = Path(checkout).resolve(), Path(output).resolve()
    if jobs < 1 or output.is_relative_to(checkout):
        raise ValueError("Choose positive jobs and a fresh output outside the DeckLab checkout")
    frozen = _manifest(_toolchain(fixture_python))
    output.mkdir(parents=True, exist_ok=False)
    save(output / "frozen-inputs.json", frozen)
    cmd = ["python", "-m", "percept.undo_placement", "run", "--decklab", str(checkout),
           "--fixture-python", str(fixture_python), "--output", "artifacts/my-undo-placement", "--jobs", str(jobs)]
    if browser:
        cmd += ["--browser", str(browser)]
    save(output / "reproduction.json", [subprocess.list2cmdline(cmd),
         "python -m percept.undo_placement replay artifacts/my-undo-placement --output artifacts/my-undo-placement-brief"])
    for width, rendering in product(WIDTHS, RENDERINGS):
        if _inputs() != frozen["inputs"]:
            raise ValueError("The study implementation changed after the placement rules were frozen")
        block = output / f"w{width}-{rendering}"
        (block / "logs").mkdir(parents=True)
        codes = {}
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            pending = {pool.submit(_launch, block, t, width, rendering, checkout, fixture_python, browser): t
                       for t in trials()}
            for future in as_completed(pending):
                trial = pending[future]
                codes[trial.name] = future.result()
                print(f"{block.name} {len(codes)}/{len(pending)} {trial.name} exit {codes[trial.name]}", flush=True)
        save(block / "exit-codes.json", codes)
        unexpected = [t.name for t in trials() if codes[t.name] != int(t.control == "broken")]
        if unexpected:
            raise ValueError(f"{block.name}: unexpected fixture exits for {', '.join(unexpected)}. See {block / 'logs'}")
    if frozen != _manifest(_toolchain(fixture_python)):
        raise ValueError("The study inputs or toolchain changed during measurement")
    save(output / "measurement.json", dict(verified_manifest_sha256=_digest(frozen),
                                           episodes=len(trials()) * len(frozen["blocks"])))
    return replay(output, output / "brief")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    measure = sub.add_parser("run", help="freeze conditions and measure 104 isolated episodes")
    measure.add_argument("--decklab", type=Path, required=True)
    measure.add_argument("--fixture-python", default=sys.executable)
    measure.add_argument("--output", type=Path, required=True)
    measure.add_argument("--browser", type=Path)
    measure.add_argument("--jobs", type=int, default=3)
    review = sub.add_parser("replay", help="recheck saved episode evidence and rebuild the offline brief")
    review.add_argument("folder", type=Path)
    review.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        run(args.decklab, args.fixture_python, args.output, args.jobs, args.browser)
    else:
        replay(args.folder, args.output)


if __name__ == "__main__":
    main()
