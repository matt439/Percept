"""Measure enlarged draft-count reading before, during and after a CSS line wrap."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from .benchmark import save
from .benchmark_io import playwright_dependency
from .benchmark_report import write_report
from .core import Box, ROOT
from .decklab import PIN
from .demo import BASELINE, NARROW, run
from .reading_benchmark import PrescribedLooks, ReadingScene


COUNTS = {"draft-count": 98, "different-count": 47, "unrelated-labels": 98}
LAYOUTS = ("native", "wrapped", "restored")
MODES = {"narrow": NARROW, "reference": BASELINE, "full-structured": BASELINE}
# Same schedule in each constrained trial. The reader can stop once it has an answer.
LOOKS = ((280, 565), (45, 590), (320, 565), (342, 565))


def qualify(records, condition):
    checks = {}
    count = str(COUNTS[condition])
    separate = condition == "unrelated-labels"
    for layout in LAYOUTS:
        record = records[layout]
        capture, geometry = record["capture"], record["geometry"]
        words, rows = geometry["words"], capture["text"]
        captured = [(w["text"], w["box"]) for row in rows for w in row["words"]]
        sources = [(row["source_node"], w["source_index"]) for row in rows for w in row["words"]]
        nodes = set(node for node, _ in sources)
        wrapped = layout == "wrapped"
        checks[f"{layout}_rendering"] = (
            (capture["width"], capture["height"], capture["dpr"]) == (393, 852, 2)
            and record["default_root_px"] == 16 and geometry["root_px"] == 20
            and geometry["width"] == (310 if wrapped else 350)
            and geometry["font"] == records["native"]["geometry"]["font"]
            and all(row["font_css_px"] == 20 for row in rows) and not capture["controls"])
        checks[f"{layout}_sources"] = (
            [w["text"] for w in words] == [count, "open", "slots"]
            and captured == [(w["text"], w["box"]) for w in words]
            and len(nodes) == geometry["status_count"] == (2 if separate else 1)
            and [i for _, i in sources] == ([0, 1, 0] if separate else [0, 1, 2]))
        boxes = [Box(**w["box"]) for w in words]
        positioned = False
        if len(boxes) == 3:
            number, modifier, qualifier = boxes
            positioned = (
                number.y == modifier.y and number.x + number.width < modifier.x
                and all(b.width > 0 and b.height > 0 and Box(0, 0, 393, 852).fits(b) for b in boxes)
                and (qualifier.x == geometry["left"] and qualifier.y > number.y if wrapped
                     else qualifier.y == number.y and qualifier.x > modifier.x + modifier.width))
        checks[f"{layout}_line_break"] = positioned
    original, changed = (records[layout]["geometry"]["words"] for layout in LAYOUTS[:2])
    # Blink can round a glyph run's width one layout unit differently at a new x.
    checks["only_qualifier_moved"] = (
        len(original) == len(changed) == 3 and original[:2] == changed[:2]
        and original[2]["box"]["height"] == changed[2]["box"]["height"]
        and abs(original[2]["box"]["width"] - changed[2]["box"]["width"]) <= 1/64)
    checks["restored_positions_and_capture"] = records["restored"] == records["native"]
    return checks


def trial(capture, count, mode):
    full = mode == "full-structured"
    episode = run(ReadingScene(capture, expected_count=count), MODES[mode], full_view=full,
                  policy=PrescribedLooks(() if full else LOOKS))
    trace, verdict = episode["trace"], episode["evaluation"]
    looks = episode["metrics"]["looks"]
    points = [s["action"]["point_css_px"] for s in trace if s["action"]["type"] == "look"]
    budget = trace[0]["view"]["budgets"]["looks_remaining"]
    readings = {(s["view"]["view_id"], r["ref"]): (i, r["observed_text_chunks"])
                for i, s in enumerate(trace, 1) for r in s["view"]["observed_regions"]
                if r["observed_text_chunks"]}
    citations = [readings.get((c["view_id"], c["ref"])) for c in verdict["evidence"]]
    checks = dict(
        prescribed_points=points == [dict(x=x, y=y) for x, y in LOOKS[:looks]] and (not full or not looks),
        paid_acquisition=(full or not any(r["observed_text_chunks"] for r in trace[0]["view"]["observed_regions"]))
            and len(trace) == looks + 1 and all(s["view"]["budgets"]["looks_remaining"] == budget - i
                                                 for i, s in enumerate(trace)),
        actions_accepted=all(s["receipt"]["status"] == "applied" for s in trace)
            and [s["action"]["type"] for s in trace] == ["look"] * looks + ["stop"],
        citations_resolve=all(c and (full or c[0] > 1) for c in citations),
    )
    return dict(evaluation=verdict, looks=looks, checks=checks,
                citations=[dict(step=c[0], chunks=c[1]) for c in citations if c]), trace


def compare(captured):
    scene_checks, trials, traces, findings, reversals = {}, {}, {}, [], {}
    for condition, count in COUNTS.items():
        records = captured["scenes"][condition]
        scene_checks[condition] = qualify(records, condition)
        trials[condition], traces[condition] = {}, {}
        for layout in LAYOUTS:
            trials[condition][layout], traces[condition][layout] = {}, {}
            for mode in MODES:
                row, trace = trial(records[layout]["capture"], count, mode)
                trials[condition][layout][mode], traces[condition][layout][mode] = row, trace
                verdict = row["evaluation"]
                if condition == "unrelated-labels":
                    expected = "unsupported" if layout == "wrapped" else "unanswered"
                else:
                    expected = "unanswered" if layout != "wrapped" and mode == "narrow" else "verified"
                row["checks"]["evaluator_control"] = (
                    verdict["answer_verdict"] == expected and verdict["observed_phrase_supported"] == (expected == "verified")
                    and (verdict["answer"] is None if expected == "unanswered" else verdict["answer"] == count))
                explanation = f"{row['looks']} paid looks."
                if row["citations"]:
                    explanation += " Cited " + " and ".join(
                        f"{', '.join(c['chunks'])!r} at step {c['step']}" for c in row["citations"]) + "."
                if verdict["answer_verdict"] == "unsupported":
                    explanation += " The two cited labels belong to different status sources."
                path = [condition, layout, mode]
                findings.append(dict(condition=" / ".join(path), outcome=verdict["answer_verdict"].capitalize(),
                                     explanation=explanation, trace=path, step=len(trace)))
                for citation in row["citations"]:
                    if citation["step"] != len(trace):
                        findings.append(dict(condition=" / ".join(path), outcome="Cited reading",
                                             explanation=", ".join(citation["chunks"]), trace=path, step=citation["step"]))
        reversals[condition] = (trials[condition]["native"] == trials[condition]["restored"]
                                and traces[condition]["native"] == traces[condition]["restored"])
    qualified = (all(all(checks.values()) for checks in scene_checks.values())
                 and captured["closed_contexts"] == len(COUNTS) and captured["browser_closed"] is True)
    passed = all(all(row["checks"].values()) for by_layout in trials.values()
                 for by_mode in by_layout.values() for row in by_mode.values()) and all(reversals.values())
    return dict(browser_version=captured["browser_version"], scene_qualification=qualified,
                qualification=scene_checks, policy_checks_passed=passed, reversals=reversals,
                trials=trials, findings=findings), traces


def inputs():
    files = [Path(__file__).with_name(name) for name in ("draft_wrap_scene.py", "draft_wrap_scene.cjs",
        "reading_benchmark.py", "benchmark_io.py", "browser_policy.py", "decklab_worker.cjs", "core.py",
        "demo.py", "browser_adapter.py", "benchmark_report.py", "benchmark_viewer.html", "replay.py")]
    files.extend(ROOT / "contracts" / "personas" / f"{profile}.json" for profile in (NARROW, BASELINE))
    files.extend(ROOT.glob("contracts/*.schema.json"))
    return {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}


def run_scene(decklab, out, browser=None):
    if out.resolve().is_relative_to(decklab.resolve()):
        raise ValueError("Choose a fresh directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    hashes = inputs()
    save(out / "frozen-inputs.json", dict(priority="Verify cited count and qualifier at 125% text.",
         decklab_dependency_pin=PIN, playwright_core=version, prescribed_looks_css_px=LOOKS,
         conditions=COUNTS, layouts=LAYOUTS, profiles=MODES, seed=0, inputs_sha256=hashes))
    args = ["node", str(Path(__file__).with_suffix(".cjs")), str(module)]
    if browser:
        args.append(str(browser.resolve(strict=True)))
    captured = json.loads(subprocess.check_output(args, timeout=90, encoding="utf-8"))
    save(out / "captures.json", captured)
    report, traces = compare(captured)
    report["inputs_unchanged"] = inputs() == hashes
    report["scene_qualification"] &= report["inputs_unchanged"]
    save(out / "summary.json", report)
    component = out / "draft-wrap"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    write_report(out, {component.name: report})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    report = run_scene(args.decklab, args.output, args.browser)
    print(f"Scene qualification {report['scene_qualification']}. Policy checks {report['policy_checks_passed']}. "
          f"Open {args.output / 'index.html'}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
