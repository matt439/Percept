"""Compare readers when every word of an enlarged status needs a separate narrow look."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .benchmark import save
from .benchmark_io import playwright_dependency
from .benchmark_report import write_report
from .core import Box, ROOT, visual_fields
from .decklab import PIN
from .demo import load_persona
from .draft_line_reader import LineFollowingDraftPolicy
from .draft_line_scene import run_reader
from .draft_wrap_scene import MODES
from .suite_matrix import _digest
from .word_following_reader import WordFollowingDraftPolicy


COUNTS = {"intact": 98, "second-count": 47, "missing-open": 98, "unrelated-labels": 98, "repeat": 98}
READERS = {"follow-line": LineFollowingDraftPolicy, "word-following": WordFollowingDraftPolicy}
RECEIPT_FILES = ("frozen-inputs.json", "captures.json", "summary.json", "word-following/projected-traces.json")


def _manifest(version):
    names = ("word_following_scene.py", "word_following_scene.cjs", "word_following_reader.py",
             "draft_line_reader.py", "draft_line_scene.py", "draft_wrap_scene.py", "reading_benchmark.py",
             "benchmark_io.py", "benchmark.py", "benchmark_report.py", "benchmark_viewer.html",
             "replay.py", "suite_matrix.py", "decklab_worker.cjs", "decklab.py", "browser_policy.py",
             "browser_adapter.py", "demo.py", "core.py")
    files = [ROOT / "percept" / name for name in names]
    files.extend(ROOT / "contracts" / "personas" / f"{name}.json" for name in set(MODES.values()))
    files.extend(ROOT.glob("contracts/*.schema.json"))
    return dict(decklab_dependency_pin=PIN, playwright_core=version, conditions=COUNTS, readers=list(READERS),
                profiles=MODES, scan="coverage", budget=40, seed=0, start="viewport centre",
                viewport_css_px=[375, 852], dpr=2, text_scale=1.25,
                inputs_sha256={p.relative_to(ROOT).as_posix(): sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                               for p in files})


def qualify(record, condition):
    geometry, capture = record["geometry"], record["capture"]
    words = geometry["words"]
    boxes = [Box(**w["box"]) for w in words]
    viewport = Box(0, 0, capture["width"], capture["height"])
    field = load_persona(MODES["narrow"])["enforced_sensor"]["field"]
    _, narrow = visual_fields(viewport, viewport.centre(), field["aperture"], False)
    expected = [str(COUNTS[condition]), "slots"]
    if condition != "missing-open":
        expected.insert(1, "open")
    # The independent DOM ranges number status elements. The production capture numbers text nodes.
    sources, captured = {}, []
    for row in capture["text"]:
        source = sources.setdefault(row["source_node"], len(sources))
        captured.extend(dict(text=w["text"], box=w["box"], index=w["source_index"], source=source)
                        for w in row["words"])
    separate = condition == "unrelated-labels"
    expected_sources = [(0, 0), (0, 1), (1, 0)] if separate else [(0, i) for i in range(len(expected))]
    spans = [b.x + b.width - a.x for a, b in zip(boxes, boxes[1:])]
    checks = dict(enlarged_viewport=(viewport.width, viewport.height, capture["dpr"]) == (375, 852, 2)
                  and (geometry["default_root_css_px"], geometry["root_font_css_px"]) == (16, 20)
                  and all(row["font_css_px"] == 20 for row in capture["text"]) and not capture["controls"],
                  expected_words=[w["text"] for w in words] == expected,
                  ordered_visible_line=bool(boxes) and all(b.width > 0 and b.height > 0 and viewport.fits(b)
                        and b.y == boxes[0].y for b in boxes) and all(a.x + a.width < b.x
                        for a, b in zip(boxes, boxes[1:])),
                  separate_looks=narrow.width == 75 and all(b.width <= narrow.width for b in boxes)
                        and (condition == "missing-open" or all(s > narrow.width for s in spans)),
                  measured_sources=geometry["sources"] == len(sources) == (2 if separate else 1)
                        and [(w["source"], w["index"]) for w in words] == expected_sources,
                  capture_matches_ranges=captured == words)
    return checks, dict(narrow_field_width=narrow.width, adjacent_word_spans=spans)


def _same_placement(left, right):
    # Splitting a text run across inline elements can round its trailing glyph by a layout unit.
    return (len(left) == len(right) and all(a["text"] == b["text"] and
            all(abs(a["box"][k] - b["box"][k]) <= .5 for k in ("x", "y", "width", "height"))
            for a, b in zip(left, right)))


def compare(captured):
    scenes = captured["scenes"]
    checks, geometry = {}, {}
    for condition in COUNTS:
        checks[condition], geometry[condition] = qualify(scenes[condition], condition)
    checks["controls"] = dict(all_contexts_closed=captured["closed_contexts"] == list(COUNTS),
                              browser_closed=captured["browser_closed"] is True,
                              repeated_capture=scenes["repeat"] == scenes["intact"],
                              adjacent_labels_match_placement=_same_placement(
                                  scenes["intact"]["geometry"]["words"], scenes["unrelated-labels"]["geometry"]["words"]))
    trials, traces, findings, pairs, rejected = {}, {}, [], [], []
    for condition, count in COUNTS.items():
        traces[condition], trials[condition] = {}, {}
        for profile in MODES:
            steps = traces[condition][profile] = {}
            runs = trials[condition][profile] = {}
            for name, reader in READERS.items():
                row, trace = run_reader(scenes[condition]["capture"], count, profile, reader)
                steps[name], runs[name] = trace, row
                verdict = row["evaluation"]["answer_verdict"]
                if condition == "unrelated-labels":
                    row["checks"]["source_control"] = verdict in ("unanswered", "unsupported")
                elif condition == "missing-open":
                    row["checks"]["missing_word"] = verdict == "unanswered" and not any(
                        "open" in chunk.split() for step in trace for region in step["view"]["observed_regions"]
                        for chunk in region["observed_text_chunks"] or ())
                elif profile == "full-structured":
                    row["checks"]["positive_control"] = verdict == "verified" and row["looks"] == 0
                elif profile == "narrow" and verdict == "verified":
                    citations = row["citations"]
                    row["checks"]["three_paid_readings"] = (len({c["step"] for c in citations}) == 3
                        and sorted(chunk for c in citations for chunk in c["chunks"]) == sorted([str(count), "open", "slots"]))
                path = [condition, profile, name]
                if verdict == "unsupported":
                    rejected.append(dict(condition=condition, profile=profile, reader=name,
                                         claim=row["evaluation"]["answer"], citations=row["citations"]))
                explanation = {"unsupported": "The cited words do not support the submitted count in one source.",
                               "unanswered": "The policy did not submit a count.",
                               "verified": f"The cited words support {count} open slots in order in one source."}
                findings.append(dict(condition=" / ".join(path), outcome=f"{verdict.capitalize()} after {row['looks']} looks",
                                     explanation=explanation[verdict], trace=path, step=len(trace)))
                for citation in row["citations"]:
                    findings.append(dict(condition=" / ".join(path), outcome="Cited reading",
                                         explanation=", ".join(citation["chunks"]), trace=path, step=citation["step"]))
            old, new = runs.values()
            both_verified = all(row["evaluation"]["answer_verdict"] == "verified" for row in runs.values())
            pairs.append(dict(condition=condition, profile=profile,
                matched_start=steps["follow-line"][0]["view"] == steps["word-following"][0]["view"],
                difference_in_looks_to_verified_count=new["looks"] - old["looks"] if both_verified else None))
    repeat = trials["intact"] == trials["repeat"] and traces["intact"] == traces["repeat"]
    policy_checks = (repeat and all(pair["matched_start"] for pair in pairs) and
                     all(all(row["checks"].values()) for profiles in trials.values()
                         for readers in profiles.values() for row in readers.values()))
    qualified_counts = all(trials[c]["narrow"]["word-following"]["evaluation"]["answer_verdict"] == "verified"
                           for c in ("intact", "second-count"))
    narrow_control = trials["unrelated-labels"]["narrow"]["word-following"]
    rejected_control = (narrow_control["evaluation"]["answer_verdict"] == "unsupported"
                        and narrow_control["evaluation"]["answer"] == COUNTS["unrelated-labels"]
                        and narrow_control["citations"] == trials["intact"]["narrow"]["word-following"]["citations"])
    return dict(browser_version=captured["browser_version"], qualification=checks, geometry=geometry,
                scene_qualification=all(all(group.values()) for group in checks.values()),
                policy_checks_passed=policy_checks, repeated_trials=repeat, narrow_verified_both_counts=qualified_counts,
                narrow_wrong_source_rejected=rejected_control, rejected_claims=rejected,
                trials=trials, pairs=pairs, findings=findings), traces


def qualified_scene(directory):
    """Verify the saved browser evidence before admitting the new reader to the application."""
    settings, captured, recorded, recorded_traces = [json.loads((Path(directory) / name).read_bytes())
                                                      for name in RECEIPT_FILES]
    if _digest(settings) != _digest(_manifest(captured["playwright_core"])):
        raise ValueError("The scene settings or frozen reader sources differ from this implementation")
    report, traces = compare(captured)
    if (_digest(recorded) != _digest(dict(report, inputs_unchanged=True)) or _digest(recorded_traces) != _digest(traces)
            or not report["scene_qualification"] or not report["policy_checks_passed"]
            or not report["narrow_verified_both_counts"] or not report["narrow_wrong_source_rejected"]):
        raise ValueError("Expected reproducible scene evidence for both narrow counts and the rejected source control")
    return dict(settings_sha256=_digest(settings), captures_sha256=_digest(captured),
                report_sha256=_digest(recorded), traces_sha256=_digest(traces))


def run_scene(decklab, output, browser=None):
    if output.resolve().is_relative_to(decklab.resolve()):
        raise ValueError("Choose a fresh output directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    output.mkdir(parents=True, exist_ok=False)
    settings = _manifest(version)
    save(output / RECEIPT_FILES[0], settings)
    command = ["node", str(Path(__file__).with_suffix(".cjs")), str(module)]
    if browser:
        command.append(str(browser.resolve(strict=True)))
    captured = json.loads(subprocess.check_output(command, timeout=90, encoding="utf-8"))
    if captured["playwright_core"] != version:
        raise ValueError("The captured browser dependency differs from the frozen version")
    save(output / RECEIPT_FILES[1], captured)
    report, traces = compare(captured)
    report["inputs_unchanged"] = settings == _manifest(version)
    report["scene_qualification"] &= report["inputs_unchanged"]
    save(output / RECEIPT_FILES[2], report)
    trace_file = output / RECEIPT_FILES[3]
    trace_file.parent.mkdir()
    save(trace_file, traces)
    write_report(output, {trace_file.parent.name: report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    report = run_scene(args.decklab, args.output, args.browser)
    print(f"Scene qualification {report['scene_qualification']}. Policy checks {report['policy_checks_passed']}. "
          f"Narrow verified both counts {report['narrow_verified_both_counts']}. Open {args.output / 'index.html'}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
