"""Qualify paid status reading on solid backgrounds and unresolved paint."""
import argparse
import json
import math
from pathlib import Path

from .benchmark_io import SceneWorker, playwright_dependency
from .benchmark_report import write_report
from .core import Episode
from .demo import BASELINE, load_persona
from .reading_benchmark import PHRASE, PrescribedLooks, ReadingScene


LABEL = " ".join(PHRASE)
LOOK = (320, 200)
# Expected foreground values are fixed independently of the browser measurement.
GRAY = {"above": 148, "below": 149, "restored": 148, "gradient": 148, "equality": 0}


def expected_ratio(name):
    if name == "gradient":
        return None
    # On a neutral gray, the three luminance weights sum to one.
    gray = GRAY[name] / 255
    linear = gray / 12.92 if gray <= 0.04045 else ((gray + 0.055) / 1.055) ** 2.4
    return 1.05 / (linear + 0.05)


def qualify(scenes):
    checks = dict(required_treatments=set(scenes) == set(GRAY))
    if not checks["required_treatments"]:
        return checks
    original = scenes["above"]
    for name, record in scenes.items():
        paint, capture = record["paint"], record["capture"]
        gray = GRAY[name]
        rows = capture["text"]
        checks[f"{name}_paint"] = (
            paint["foreground"] == f"rgb({gray}, {gray}, {gray})" and paint["background"] == "rgb(255, 255, 255)"
            and (paint["image"].startswith("linear-gradient(") if name == "gradient" else paint["image"] == "none")
            and paint["label"] == LABEL and paint["box"] == original["paint"]["box"]
        )
        reference = original["capture"]["text"]
        checks[f"{name}_fixed_ranges"] = (
            (capture["width"], capture["height"], capture["dpr"]) == (640, 400, 1)
            and not capture["controls"] and len(rows) == len(reference) == 1
            and rows[0]["font_css_px"] == 16 and rows[0]["words"] == reference[0]["words"]
            and [w["text"] for w in rows[0]["words"]] == list(PHRASE)
            and [w["source_index"] for w in rows[0]["words"]] == [0, 1, 2]
        )
        ratio = rows[0].get("resolved_contrast") if len(rows) == 1 else None
        expected = expected_ratio(name)
        matches = ratio is None
        if expected is not None:
            matches = (type(ratio) in (int, float) and 1 <= ratio <= 21
                       and math.isclose(ratio, expected, rel_tol=0, abs_tol=1e-12)
                       and rows[0].get("contrast_background") == paint["background"])
        checks[f"{name}_ratio"] = len(rows) == 1 and "resolved_contrast" in rows[0] and matches
        if name == "equality":
            checks["exact_boundary"] = ratio == 21
    checks["restored_capture"] = original["capture"] == scenes["restored"]["capture"]
    return checks


def read_status(capture, *, threshold, unknown_policy):
    persona = load_persona(BASELINE)
    persona["enforced_sensor"]["reading"].update(min_contrast_ratio=threshold, unknown_contrast_policy=unknown_policy)
    scene = ReadingScene(capture)
    episode = Episode(scene, persona)
    policy = PrescribedLooks((LOOK,))
    trace = []
    for _ in range(2):
        view = episode.view
        action = policy.next(view)
        for citation in policy.remember():
            episode.retain(citation)
        receipt = episode.apply(action)
        policy.accept(action, receipt)
        trace.append(dict(view=view, action=action, receipt=receipt))
        if episode.reports is not None:
            break
    evaluation = scene.evaluate(episode.reports, episode.answer_proof, word_evidence=episode.answer_word_evidence)
    return dict(threshold=threshold, unknown_policy=unknown_policy, looks=episode.private_metrics["looks"],
                evaluation=evaluation), trace


def trial_checks(result, trace, *, should_read, category):
    final = trace[-1]["view"]
    initial_chunks = [r["observed_text_chunks"] for r in trace[0]["view"]["observed_regions"]]
    rows = final["observed_regions"]
    evaluation = result["evaluation"]
    if should_read and len(rows) == 1:
        answer_ok = (evaluation["answer_verdict"] == "verified" and evaluation["answer"] == 98
                     and list(evaluation["cited_chunks"]) == [LABEL]
                     and evaluation["evidence"] == [dict(view_id=final["view_id"], ref=rows[0]["ref"])])
    else:
        answer_ok = not should_read and evaluation["answer_verdict"] == "unanswered" and not evaluation["evidence"]
    return dict(paid_look=(initial_chunks == [None] and result["looks"] == 1
                           and [s["action"]["type"] for s in trace] == ["look", "stop"]
                           and trace[0]["action"]["point_css_px"] == dict(x=LOOK[0], y=LOOK[1])
                           and all(s["receipt"]["status"] == "applied" for s in trace)),
                projection=(len(rows) == 1 and rows[0]["observed_text_chunks"] == ([LABEL] if should_read else None)
                            and rows[0]["appearance"]["contrast"] == category),
                answer_and_citation=answer_ok)


def run_benchmark(decklab, browser, out):
    if out.exists() or decklab.resolve() in (out.resolve(), *out.resolve().parents):
        raise ValueError("Choose a new evidence directory outside the DeckLab checkout")
    module, version = playwright_dependency(decklab)
    with SceneWorker("contrast_scene.cjs", module, browser) as worker:
        measured = worker.request("measure")
    scenes = measured["scenes"]
    checks = qualify(scenes)
    checks["contexts_disposed"] = measured["cleanup"]
    reading = load_persona(BASELINE)["enforced_sensor"]["reading"]
    threshold, unknown = reading["min_contrast_ratio"], reading["unknown_contrast_policy"]
    checks["preset_matches_declared_conditions"] = threshold == 3 and unknown == "allow_with_uncertainty"
    cases = [
        ("above", "above", threshold, unknown, True, "medium", "One gray level above the required ratio."),
        ("below", "below", threshold, unknown, False, "low", "One gray level below the required ratio."),
        ("restored", "restored", threshold, unknown, True, "medium", "The original foreground was restored."),
        ("gradient-allow", "gradient", threshold, unknown, True, "unknown", "Unknown contrast permits reading under this preset."),
        ("gradient-suppress", "gradient", threshold, "suppress_text", False, "unknown", "The same unknown measurement suppresses text under this setting."),
        ("equality", "equality", 21, unknown, True, "high", "Black on white meets the 21:1 equality control exactly."),
    ]
    trials, traces, findings = {}, {}, []
    for key, name, limit, unknown_policy, should_read, category, explanation in cases:
        if name not in scenes:
            continue
        row, trace = read_status(scenes[name]["capture"], threshold=limit, unknown_policy=unknown_policy)
        row["checks"] = trial_checks(row, trace, should_read=should_read, category=category)
        traces[key], trials[key] = trace, row
        evaluation = row["evaluation"]
        findings.append(dict(condition=key, outcome=f"Answer {evaluation['answer']} ({evaluation['answer_verdict']})"
                             if evaluation["answer"] is not None else "No answer cited",
                             explanation=explanation, trace=[key], step=len(trace)))
    reversal = ("above" in traces and traces["above"] == traces.get("restored")
                and trials["above"] == trials.get("restored"))
    passed = len(trials) == len(cases) and all(all(trial["checks"].values()) for trial in trials.values())
    outcomes = {f["condition"]: f["outcome"] for f in findings}
    comparisons = []
    if {"above", "below", "restored"} <= outcomes.keys():
        comparisons.append(dict(condition="Reference status reader at 3:1", original=outcomes["above"],
                                changed=outcomes["below"], restored=outcomes["restored"],
                                effect="The lighter foreground lost the cited reading.",
                                reversal="Original trace and answer reproduced" if reversal else "Reversal differed"))
    report = dict(browser_version=measured["browser_version"], playwright_core=version,
                  scene_qualification=all(checks.values()), qualification=checks,
                  policy_checks_passed=passed and reversal, restored_trace_and_answer=reversal,
                  trials=trials, findings=findings, comparisons=comparisons)
    out.mkdir(parents=True, exist_ok=False)
    for filename, data in (("captures.json", measured), ("summary.json", report), ("projected-traces.json", traces)):
        (out / filename).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", type=Path, required=True, help="local source of the pinned browser dependency")
    parser.add_argument("--output", type=Path, required=True, help="fresh experiment directory")
    parser.add_argument("--browser", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists() or args.decklab.resolve() in (out, *out.parents):
        parser.error("Choose a new evidence directory outside the DeckLab checkout")
    report = run_benchmark(args.decklab, args.browser, out / "contrast")
    print(write_report(out, {"contrast": report}))
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
