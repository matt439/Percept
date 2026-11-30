"""Qualify status reading under split labels, clipping and restored visibility."""
import argparse
import json
import subprocess
from pathlib import Path

from .benchmark_io import playwright_dependency
from .browser_policy import DraftPolicy, LiveBrowser
from .core import Box, Episode, ROOT, supports_phrase
from .decklab import PIN
from .demo import BASELINE, NARROW, load_persona, run


# Fixed CSS-pixel points. The first two reproduce the saved DeckLab reference
# looks; the last tests continuity where those two fields of view overlap.
COUNT = (120, 536)
QUALIFIER = (196, 536)
BRIDGE = (145, 536)
PHRASE = ("98", "open", "slots")
STATUS_TEXT = "98 open slots (38 lands, 60 spells)."
ORDERS = {
    "qualifier-first": (QUALIFIER, COUNT, BRIDGE),
    "count-first": (COUNT, QUALIFIER, BRIDGE),
    "bridge-before-count": (QUALIFIER, BRIDGE, COUNT),
}

# Freeze these against the prior intact scene. The narrow aperture can contain
# "98 open" at the first point and "slots" at the second, but never "open slots".
CLIPPING_LOOKS = ((104, 536), (167, 536), BRIDGE)
CLIPPING_VARIANTS = {"intact": "phrase", "clipped": "clipped", "restored": "restored"}
CLIPPING_EXPECTATIONS = {
    "reference": {
        "visible": [[], ["98 open"], ["slots (38"], ["open slots"]],
        "clipped": [[], ["98 open"], [], ["open"]],
    },
    "narrow": {
        "visible": [[], ["98 open"], ["slots"], []],
        "clipped": [[], ["98 open"], [], []],
    },
    "full-structured": {"visible": [[STATUS_TEXT]], "clipped": [["98 open"]]},
}


class ReadingScene(LiveBrowser):
    """Use the production capture adapter on a single immutable browser frame."""

    def __init__(self, capture, *, expected_count=98):
        self.scene = capture
        self.viewport = Box(0, 0, capture["width"], capture["height"])
        self.revision = 0
        self.task = "status-reading"
        self.expected_count = expected_count

    def evaluate(self, report, proof=None, *, word_evidence=None):
        items = (report or {}).get("answer_items", [])
        item = next((item for item in items if item["question_key"] == "slots"), {})
        answer = item.get("value")
        supported = supports_phrase((word_evidence or {}).get("slots", ()), (str(self.expected_count), "open", "slots"))
        verdict = "unanswered"
        if item:
            verdict = "verified" if type(answer) is int and answer == self.expected_count and supported else "unsupported"
        return dict(answer=answer, evidence=item.get("evidence", []), answer_verdict=verdict,
                    cited_chunks=(proof or {}).get("slots", ()),
                    observed_phrase_supported=supported)


class PrescribedLooks(DraftPolicy):
    """Exercise the production status reader under a predeclared fixation order."""

    def __init__(self, points):
        super().__init__(["read"], "slots", "")
        self.points = iter(points)

    def choose_look(self, view, goal, local, cues, grid):
        return next(self.points, None)


def measured_scene(record, separate):
    capture = record["capture"]
    rows = capture["text"]
    words = [word for row in rows for word in row["words"]]
    boxes = [word["box"] for word in words[:4]]
    labels = [" ".join(w["text"] for w in row["words"]) for row in rows]
    expected = ["98 open", "slots (38 lands, 60 spells)."] if separate else ["98 open slots (38 lands, 60 spells)."]
    return dict(
        matching_viewport=(capture["width"], capture["height"], capture["dpr"]) == (393, 852, 2),
        enlarged=record["enlarged_root_css_px"] == record["default_root_css_px"] * 1.25
                 and all(row["font_css_px"] == record["enlarged_root_css_px"] for row in rows),
        visible_labels=labels == expected,
        same_line=len(boxes) == 4 and max(b["y"] for b in boxes) - min(b["y"] for b in boxes) < 1,
        ordered=len(boxes) == 4 and all(a["x"] + a["width"] < b["x"] for a, b in zip(boxes, boxes[1:])),
    )


def read_status(record, points, *, profile=BASELINE, full=False):
    result = run(ReadingScene(record["capture"]), profile, full_view=full, policy=PrescribedLooks(points))
    trace = result["trace"]
    observed = [[chunk for region in step["view"]["observed_regions"]
                 for chunk in region["observed_text_chunks"] or ()] for step in trace]
    look_points = [step["action"]["point_css_px"] for step in trace if step["action"]["type"] == "look"]
    checks = dict(paid_looks=result["metrics"]["looks"] == len(points),
                  prescribed_looks=look_points == [dict(x=x, y=y) for x, y in points],
                  accepted_actions=[step["action"]["type"] for step in trace] == ["look"] * len(points) + ["stop"]
                  and all(step["receipt"]["status"] == "applied" for step in trace))
    return dict(profile=profile, full_view=full, looks=result["metrics"]["looks"], observed_chunks=observed,
                checks=checks, evaluation=result["evaluation"]), trace


def trial(record, name, points, *, separate, full=False):
    result, trace = read_status(record, points, full=full)
    observed, evaluation = result["observed_chunks"], result["evaluation"]
    if full:
        expected = ["98 open", "slots (38 lands, 60 spells)."] if separate else ["98 open slots (38 lands, 60 spells)."]
        projected = observed == [expected]
    else:
        # In the negative scene the bridge look reaches both words but they
        # occur in two distinct observed regions, never as a single chunk.
        fragments = {COUNT: ["98 open"], QUALIFIER: ["slots (38"],
                     BRIDGE: ["open", "slots"] if separate else ["open slots"]}
        projected = observed == [[], *(fragments[p] for p in points)]
    evidence = evaluation["evidence"]
    if separate:
        answer_ok = evaluation["answer"] is None and not evidence and not evaluation["observed_phrase_supported"]
    else:
        expected_citations = expected if full else ["98 open", "open slots"]
        answer_ok = (evaluation["answer"] == 98 and evaluation["observed_phrase_supported"]
                     and sorted(evaluation["cited_chunks"]) == sorted(expected_citations)
                     and len({ref["view_id"] for ref in evidence}) == (1 if full else 2))
    result["checks"].update(expected_projected_chunks=projected, expected_answer_and_evidence=answer_ok)
    return dict(order=name, **result), trace


def qualify_clipping(scenes):
    """Check the planted CSS treatment against independent DOM ranges and normal capture."""
    checks = {"required_scenes": all(key in scenes for key in CLIPPING_VARIANTS.values())}
    if not checks["required_scenes"]:
        return checks
    raw_ranges = {}
    for variant, key in CLIPPING_VARIANTS.items():
        record = scenes[key]
        capture, geometry = record["capture"], record["geometry"]
        clipped = variant == "clipped"
        words = geometry["words"]
        boxes = [Box(**w["box"]) for w in words]
        visible = [Box(**w["visible_box"]) for w in words]
        clip = Box(**geometry["clip_bounds"])
        raw_ranges[variant] = [(w["text"], b) for w, b in zip(words, boxes)]
        checks[f"{variant}_rendering"] = (
            (capture["width"], capture["height"], capture["dpr"]) == (393, 852, 2)
            and (record["default_root_css_px"], record["enlarged_root_css_px"]) == (16, 20)
            and len(capture["text"]) == 1 and capture["text"][0]["font_css_px"] == 20
            and not capture["controls"]
            and geometry["overflow_x"] == ("clip" if clipped else "visible")
        )
        checks[f"{variant}_word_ranges"] = (
            [w["text"] for w in words] == STATUS_TEXT.split()
            and all(b.width > 0 and b.height > 0 for b in boxes)
            and all(a.x + a.width < b.x and a.y == b.y for a, b in zip(boxes, boxes[1:]))
        )
        # A zero-area intersection has no meaningful origin. Compare each
        # nonempty visible rectangle in full, including the measured clip edge.
        intersections = [clip.intersection(b) for b in boxes]
        checks[f"{variant}_visible_intersections"] = all(
            actual.width == expected.width and actual.height == expected.height
            and (expected.width == 0 or expected.height == 0 or actual == expected)
            for actual, expected in zip(visible, intersections)
        )
        if clipped:
            checks["clipped_qualifier"] = (
                len(boxes) >= 3 and visible[:2] == boxes[:2]
                and visible[2].x == boxes[2].x and visible[2].height == boxes[2].height
                and boxes[2].width / 2 < visible[2].width < boxes[2].width
                and all(b.width == 0 for b in visible[3:])
            )
        else:
            checks[f"{variant}_fully_visible"] = visible == boxes
        # Projection receives only the production word extractor's admitted ranges.
        expected_words = [(word["text"], word["box"], index) for index, word in enumerate(words)
                          if visible[index] == boxes[index]]
        captured_words = [(w["text"], w["box"], w.get("source_index"))
                          for row in capture["text"] for w in row["words"]]
        checks[f"{variant}_capture_matches_visibility"] = captured_words == expected_words
    checks["same_source_ranges"] = raw_ranges["intact"] == raw_ranges["clipped"] == raw_ranges["restored"]
    checks["restored_clip_bounds"] = (
        scenes["phrase"]["geometry"]["clip_bounds"] == scenes["restored"]["geometry"]["clip_bounds"]
    )
    return checks


def clipping_comparison(scenes):
    qualification = qualify_clipping(scenes)
    trials, traces = {}, {}
    reversal = {mode: False for mode in CLIPPING_EXPECTATIONS}
    report = dict(qualification=qualification, trials=trials, reversal=reversal, seed=0,
                  constrained_look_points_css_px=[dict(x=x, y=y) for x, y in CLIPPING_LOOKS])
    for variant, key in CLIPPING_VARIANTS.items():
        if key not in scenes:
            continue
        trials[variant], traces[variant] = {}, {}
        clipped = variant == "clipped"
        for mode, projections in CLIPPING_EXPECTATIONS.items():
            full = mode == "full-structured"
            points = () if full else CLIPPING_LOOKS
            profile = NARROW if mode == "narrow" else BASELINE
            result, trace = read_status(scenes[key], points, profile=profile, full=full)
            result["checks"]["expected_projected_chunks"] = (
                result["observed_chunks"] == projections["clipped" if clipped else "visible"]
            )
            evaluation = result["evaluation"]
            if clipped or mode == "narrow":
                correct = (evaluation["answer_verdict"] == "unanswered" and not evaluation["evidence"]
                           and not evaluation["cited_chunks"] and not evaluation["observed_phrase_supported"])
            else:
                citations = [STATUS_TEXT] if full else ["98 open", "open slots"]
                correct = (evaluation["answer_verdict"] == "verified"
                           and list(evaluation["cited_chunks"]) == citations
                           and len({ref["view_id"] for ref in evaluation["evidence"]}) == len(citations))
            result["checks"]["expected_answer_and_evidence"] = correct
            trials[variant][mode] = result
            traces[variant][mode] = trace
    if qualification["required_scenes"]:
        for mode in reversal:
            reversal[mode] = (traces["intact"][mode] == traces["restored"][mode]
                              and trials["intact"][mode]["evaluation"] == trials["restored"][mode]["evaluation"])
    return report, traces


def challenge_evaluator(capture, trace):
    """Cite two real observations from different labels in a deliberately wrong answer."""
    ep = Episode(ReadingScene(capture), load_persona(BASELINE))
    refs = []
    for step, fragment in zip(trace[:2], ("98 open", "slots (38")):
        receipt = ep.apply(step["action"])
        if receipt["status"] != "applied":
            break
        for region in ep.view["observed_regions"]:
            if fragment in (region["observed_text_chunks"] or ()):
                ref = dict(view_id=ep.view["view_id"], ref=region["ref"])
                refs.append(ref)
                ep.retain(ref)
    action = dict(schema_version="0.1", kind="action", action_id="action-00000003",
                  view_id=ep.view["view_id"], type="stop", report_status="complete",
                  summary="Claim based on two separate labels.", evidence=[],
                  answer_items=[dict(question_key="slots", value=98, evidence=refs)])
    receipt = ep.apply(action)
    evaluation = ep.adapter.evaluate(ep.reports, ep.answer_proof, word_evidence=ep.answer_word_evidence)
    passed = (receipt["status"] == "applied" and len(refs) == 2 and evaluation["answer"] == 98
              and sorted(evaluation["cited_chunks"]) == ["98 open", "slots (38"]
              and evaluation["answer_verdict"] == "unsupported")
    return dict(action=action, receipt=receipt, evaluation=evaluation, passed=passed)


def capture_scenes(decklab, browser):
    module, version = playwright_dependency(decklab)
    args = ["node", str(ROOT / "percept" / "reading_scene.cjs"), str(module)]
    if browser:
        args.append(str(browser.resolve(strict=True)))
    data = json.loads(subprocess.check_output(args, timeout=60, encoding="utf-8"))
    return dict(**data, playwright_core=version, dependency_pin=PIN)


def clipping_findings(comparison, traces):
    findings = []
    for variant, trials in comparison["trials"].items():
        for mode, result in trials.items():
            evidence = result["evaluation"]
            chunks = list(dict.fromkeys(chunk for view in result["observed_chunks"] for chunk in view))
            answer = evidence["answer"]
            outcome = "No answer" if answer is None else f"Answer {answer} ({evidence['answer_verdict']})"
            findings.append(dict(condition=f"{variant} · {mode}", outcome=outcome,
                                 explanation=f"{result['looks']} charged looks. The policy read "
                                             + (", ".join(repr(c) for c in chunks) or "no text") + ".",
                                 trace=["clipping_comparison", variant, mode],
                                 step=len(traces[variant][mode])))
    return findings


def clipping_outcomes(comparison):
    rows = []
    for mode, reversed_ok in comparison["reversal"].items():
        trials = [comparison["trials"].get(v, {}).get(mode) for v in CLIPPING_VARIANTS]
        if not all(trials):
            continue
        outcomes, acquired = [], []
        for trial_result in trials:
            evidence = trial_result["evaluation"]
            outcomes.append(f"Answer {evidence['answer']} ({evidence['answer_verdict']})"
                            if evidence["answer"] is not None else "Unanswered")
            acquired.append(any("slots" in chunk.split() for view in trial_result["observed_chunks"]
                                for chunk in view))
        effect = "No change in the answer"
        if acquired[0] and not acquired[1]:
            effect = ("Clipping removed the word and the verified answer" if outcomes[0] != outcomes[1]
                      else "Clipping hid the word. The intact aperture already prevented a supported answer")
        rows.append(dict(condition=f"Clipped status · {mode}", original=outcomes[0], changed=outcomes[1],
                         restored=outcomes[2], effect=effect,
                         reversal="Original trace and evaluation reproduced" if reversed_ok else "Reversal differed"))
    return rows


def run_benchmark(decklab, browser, out):
    captured = capture_scenes(decklab, browser)
    scenes, trials, traces = {}, {}, {}
    for name in ("phrase", "separate-labels"):
        record = captured["scenes"][name]
        separate = name == "separate-labels"
        scenes[name] = measured_scene(record, separate)
        trials[name], traces[name] = [], {}
        for order, points in [*ORDERS.items(), ("full-structured", ())]:
            result, trace = trial(record, order, points, separate=separate, full=order == "full-structured")
            trials[name].append(result)
            traces[name][order] = trace
    comparison, traces["clipping_comparison"] = clipping_comparison(captured["scenes"])
    qualified = all(all(checks.values()) for checks in scenes.values()) and all(comparison["qualification"].values())
    passed = (all(all(row["checks"].values()) for results in trials.values() for row in results)
              and all(all(row["checks"].values()) for results in comparison["trials"].values() for row in results.values())
              and all(comparison["reversal"].values()))
    challenge = challenge_evaluator(captured["scenes"]["separate-labels"]["capture"],
                                    traces["separate-labels"]["count-first"])
    report = dict(browser_version=captured["browser_version"], playwright_core=captured["playwright_core"],
                  profile=BASELINE, seed=0, scene_qualification=qualified, measured=scenes,
                  policy_checks_passed=passed and challenge["passed"], trials=trials, false_claim_control=challenge,
                  clipping_comparison=comparison, findings=clipping_findings(comparison, traces["clipping_comparison"]),
                  comparisons=clipping_outcomes(comparison))
    out.mkdir(parents=True, exist_ok=False)
    for filename, value in (("captures.json", captured), ("projected-traces.json", traces), ("summary.json", report)):
        (out / filename).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path, help="read-only source of pinned Playwright dependency")
    parser.add_argument("--output", required=True, type=Path, help="new directory for captures, projections and verdicts")
    parser.add_argument("--browser", type=Path, help="optional Chromium executable (default: installed Chrome)")
    args = parser.parse_args()
    out = args.output.resolve()
    if args.decklab.resolve() in (out, *out.parents) or out.exists():
        parser.error("Choose a new evidence directory outside the DeckLab checkout")
    report = run_benchmark(args.decklab, args.browser, out)
    qualified, passed = report["scene_qualification"], report["policy_checks_passed"]
    challenge = report["false_claim_control"]
    print(f"Scenes qualified: {qualified}. Policy checks passed: {passed}. "
          f"False claim rejected by evaluator: {challenge['passed']}. {out / 'summary.json'}")
    return 0 if qualified and passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
