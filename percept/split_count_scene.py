"""Qualify reading a count at the end of a line followed by 'open slots' at 375 CSS px."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .benchmark import save
from .benchmark_io import playwright_dependency
from .benchmark_report import write_report
from .browser_policy import DraftPolicy
from .core import Box, ROOT
from .decklab import PIN
from .draft_line_scene import run_reader
from .draft_wrap_scene import MODES
from .split_count_reader import SplitCountDraftPolicy


COUNTS = {"intact": 98, "split": 98, "second-count": 47, "unrelated-labels": 98, "missing-qualifier": 98,
          "repeat": 98}
READERS = {"standard": DraftPolicy, "split-count": SplitCountDraftPolicy}


def qualify(record, condition):
    capture, geometry = record["capture"], record["geometry"]
    words = geometry["words"]
    rows = capture["text"]
    boxes = [Box(**word["box"]) for word in words]
    separate = condition == "unrelated-labels"
    sources = {}
    captured = []
    for row in rows:
        source = sources.setdefault(row["source_node"], len(sources))
        for word in row["words"]:
            captured.append(dict(text=word["text"], box=word["box"], source=source, index=word["source_index"]))
    wrap = False
    if len(boxes) == 3:
        number, first, last = boxes
        adjacent = first.y == last.y and first.x + first.width < last.x
        if condition == "intact":
            wrap = adjacent and number.y == first.y and number.x + number.width < first.x
        else:
            wrap = (adjacent and first.y - number.y == geometry["line_height"] == 24
                    and number.x + number.width >= .65 * capture["width"] and first.x == 16)
    return dict(
        default_phone=(capture["width"], capture["height"], capture["dpr"]) == (375, 852, 2)
            and geometry["root_font_css_px"] == 16 and all(row["font_css_px"] == 16 for row in rows)
            and not capture["controls"],
        measured_words=[w["text"] for w in words] == [str(COUNTS[condition]), "open",
                                                         "tables" if condition == "missing-qualifier" else "slots"],
        visible=all(b.width > 0 and b.height > 0 and Box(0, 0, 375, 852).fits(b) for b in boxes),
        line_break=wrap,
        measured_sources=geometry["sources"] == len(sources) == (2 if separate else 1)
            and [w["source"] for w in words] == ([0, 1, 1] if separate else [0, 0, 0]),
        capture_matches_independent_ranges=captured == words,
    )


def expected_verdict(condition, profile, reader, verdict):
    """A constrained miss is a result. Full structured must exercise each planted condition."""
    if condition == "missing-qualifier":
        return verdict == "unanswered"
    if condition == "intact":
        return verdict == "verified" or profile != "full-structured" and verdict == "unanswered"
    if reader == "standard":
        return verdict == "unanswered"
    supported = "unsupported" if condition == "unrelated-labels" else "verified"
    return verdict == supported or profile != "full-structured" and verdict == "unanswered"


def compare(captured):
    scenes = captured["scenes"]
    qualification = {case: qualify(scenes[case], case) for case in COUNTS}
    qualification["controls"] = dict(
        all_contexts_closed=captured["closed_contexts"] == list(COUNTS),
        browser_closed=captured["browser_closed"] is True,
        repeated_capture=scenes["repeat"] == scenes["split"],
        identical_visible_word_ranges=[
            (word["text"], word["box"]) for word in scenes["split"]["geometry"]["words"]
        ] == [(word["text"], word["box"]) for word in scenes["unrelated-labels"]["geometry"]["words"]],
    )
    findings, traces, trials = [], {}, {}
    for condition, count in COUNTS.items():
        traces[condition], trials[condition] = {}, {}
        for profile in MODES:
            runs = trials[condition][profile] = {}
            steps = traces[condition][profile] = {}
            for name, policy in READERS.items():
                row, trace = run_reader(scenes[condition]["capture"], count, profile, policy)
                verdict = row["evaluation"]["answer_verdict"]
                row["checks"]["planted_condition"] = expected_verdict(condition, profile, name, verdict)
                runs[name], steps[name] = row, trace
                path = [condition, profile, name]
                reasons = {"unanswered": "The reader stopped without a count.",
                           "verified": f"The cited words support {count} open slots in one source.",
                           "unsupported": "The cited observations do not establish the count in one source."}
                findings.append(dict(condition=" / ".join(path), outcome=f"{verdict.capitalize()} after {row['looks']} looks",
                                     explanation=reasons[verdict], trace=path, step=len(trace)))
                for citation in row["citations"]:
                    findings.append(dict(condition=" / ".join(path), outcome="Cited reading",
                                         explanation=", ".join(citation["chunks"]), trace=path, step=citation["step"]))
    pairs = []
    for condition in COUNTS:
        for profile in MODES:
            standard, split = (trials[condition][profile][name] for name in READERS)
            pair = traces[condition][profile]
            both_read = all(row["evaluation"]["answer_verdict"] == "verified" for row in (standard, split))
            pairs.append(dict(condition=condition, profile=profile, matched_start=
                              pair["standard"][0]["view"] == pair["split-count"][0]["view"],
                              difference_in_looks_to_verified_count=split["looks"]-standard["looks"] if both_read else None))
    baseline_reproduced = trials["repeat"] == trials["split"] and traces["repeat"] == traces["split"]
    # Public observations and actions must match even when the private source identity changes.
    same_traces = traces["split"] == traces["unrelated-labels"]
    checks = (all(all(row["checks"].values()) for profiles in trials.values()
                  for readers in profiles.values() for row in readers.values())
              and all(pair["matched_start"] for pair in pairs) and baseline_reproduced and same_traces)
    return dict(scene_qualification=all(all(group.values()) for group in qualification.values()),
                browser_version=captured["browser_version"], qualification=qualification,
                policy_checks_passed=checks, repeated_trials=baseline_reproduced,
                identical_unrelated_projections_and_actions=same_traces, trials=trials, pairs=pairs, findings=findings), traces


def input_hashes():
    files = [ROOT / "percept" / name for name in (
        "split_count_scene.py", "split_count_scene.cjs", "split_count_reader.py", "draft_line_scene.py",
        "draft_wrap_scene.py", "draft_line_reader.py", "benchmark.py", "benchmark_io.py", "reading_benchmark.py",
        "benchmark_report.py", "benchmark_viewer.html", "decklab_worker.cjs", "decklab.py", "browser_adapter.py",
        "browser_policy.py", "demo.py", "core.py", "replay.py")]
    files.extend(ROOT / "contracts" / "personas" / f"{profile}.json" for profile in set(MODES.values()))
    files.extend(ROOT.glob("contracts/*.schema.json"))
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}


def run_scene(decklab, out, browser=None):
    if out.resolve().is_relative_to(decklab.resolve()):
        raise ValueError("Choose an output directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    hashes = input_hashes()
    save(out / "frozen-inputs.json", dict(decklab_dependency_pin=PIN, playwright_core=version,
         conditions=COUNTS, readers=list(READERS), profiles=MODES, scan="coverage", max_looks=40, seed=0,
         viewport_css_px=[375, 852], device_scale_factor=2, text_scale=1, start="viewport centre", inputs_sha256=hashes))
    command = ["node", str(Path(__file__).with_suffix(".cjs")), str(module)]
    if browser:
        command.append(str(browser.resolve(strict=True)))
    captured = json.loads(subprocess.check_output(command, timeout=90, encoding="utf-8"))
    save(out / "captures.json", captured)
    report, traces = compare(captured)
    report["inputs_unchanged"] = hashes == input_hashes()
    report["scene_qualification"] &= report["inputs_unchanged"]
    save(out / "summary.json", report)
    component = out / "split-count"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    write_report(out, {component.name: report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    result = run_scene(args.decklab, args.output, args.browser)
    print(f"Scene qualification {result['scene_qualification']}. Policy checks {result['policy_checks_passed']}. "
          f"Open {args.output / 'index.html'}")
    return 0 if result["scene_qualification"] and result["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
