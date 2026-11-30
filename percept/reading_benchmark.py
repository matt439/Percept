"""Qualify separate paid observations of a rendered status against a split-label control."""
import argparse
import json
import subprocess
from pathlib import Path

from .browser_policy import DraftPolicy, LiveBrowser
from .core import Box, Episode, ROOT, supports_phrase
from .decklab import PIN
from .demo import BASELINE, load_persona, run


# Fixed CSS-pixel points. The first two reproduce the saved DeckLab reference
# looks; the last tests continuity where those two fields of view overlap.
COUNT = (120, 536)
QUALIFIER = (196, 536)
BRIDGE = (145, 536)
PHRASE = ("98", "open", "slots")
ORDERS = {
    "qualifier-first": (QUALIFIER, COUNT, BRIDGE),
    "count-first": (COUNT, QUALIFIER, BRIDGE),
    "bridge-before-count": (QUALIFIER, BRIDGE, COUNT),
}


class ReadingScene(LiveBrowser):
    """Use the production capture adapter on a single immutable browser frame."""

    def __init__(self, capture):
        self.scene = capture
        self.viewport = Box(0, 0, capture["width"], capture["height"])
        self.revision = 0
        self.task = "status-reading"

    def evaluate(self, report, proof=None, *, word_evidence=None):
        items = (report or {}).get("answer_items", [])
        item = next((item for item in items if item["question_key"] == "slots"), {})
        return dict(answer=item.get("value"), evidence=item.get("evidence", []),
                    cited_chunks=(proof or {}).get("slots", ()),
                    observed_phrase_supported=supports_phrase((word_evidence or {}).get("slots", ()), PHRASE))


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


def trial(record, name, points, *, separate, full=False):
    result = run(ReadingScene(record["capture"]), BASELINE, full_view=full, policy=PrescribedLooks(points))
    trace, evaluation = result["trace"], result["evaluation"]
    observed = [[chunk for region in step["view"]["observed_regions"]
                 for chunk in region["observed_text_chunks"] or ()] for step in trace]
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
    checks = dict(expected_projected_chunks=projected, expected_answer_and_evidence=answer_ok,
                  paid_looks=result["metrics"]["looks"] == len(points),
                  accepted_actions=bool(trace) and trace[-1]["action"]["type"] == "stop"
                  and all(step["receipt"]["status"] == "applied" for step in trace))
    return dict(order=name, full_view=full, checks=checks, evaluation=evaluation,
                looks=result["metrics"]["looks"]), trace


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
              and not evaluation["observed_phrase_supported"])
    return dict(action=action, receipt=receipt, evaluation=evaluation, passed=passed)


def capture_scenes(decklab, browser):
    module = decklab.resolve() / "decklab" / "ui_review" / "node_modules" / "playwright-core"
    lock = subprocess.check_output(["git", "-C", str(decklab), "show",
                                    f"{PIN}:decklab/ui_review/package-lock.json"], text=True)
    expected = json.loads(lock)["packages"]["node_modules/playwright-core"]["version"]
    version = json.loads((module / "package.json").read_text(encoding="utf-8"))["version"]
    if version != expected:
        raise ValueError(f"Local playwright-core {version} differs from pinned {expected}")
    args = ["node", str(ROOT / "percept" / "reading_scene.cjs"), str(module)]
    if browser:
        args.append(str(browser.resolve(strict=True)))
    data = json.loads(subprocess.check_output(args, timeout=60, encoding="utf-8"))
    return dict(**data, playwright_core=version, dependency_pin=PIN)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decklab", required=True, type=Path, help="read-only source of pinned Playwright dependency")
    parser.add_argument("--output", required=True, type=Path, help="new directory for captures, projections and verdicts")
    parser.add_argument("--browser", type=Path, help="optional Chromium executable (default: installed Chrome)")
    args = parser.parse_args()
    out = args.output.resolve()
    if args.decklab.resolve() in (out, *out.parents) or out.exists():
        parser.error("Choose a new evidence directory outside the DeckLab checkout")
    captured = capture_scenes(args.decklab, args.browser)
    scenes, trials, traces = {}, {}, {}
    for name, record in captured["scenes"].items():
        separate = name == "separate-labels"
        scenes[name] = measured_scene(record, separate)
        trials[name], traces[name] = [], {}
        for order, points in [*ORDERS.items(), ("full-structured", ())]:
            result, trace = trial(record, order, points, separate=separate, full=order == "full-structured")
            trials[name].append(result)
            traces[name][order] = trace
    qualified = set(scenes) == {"phrase", "separate-labels"} and all(all(checks.values()) for checks in scenes.values())
    passed = all(all(row["checks"].values()) for results in trials.values() for row in results)
    challenge = challenge_evaluator(captured["scenes"]["separate-labels"]["capture"],
                                    traces["separate-labels"]["count-first"])
    report = dict(browser_version=captured["browser_version"], playwright_core=captured["playwright_core"],
                  profile=BASELINE, seed=0, scene_qualification=qualified, measured=scenes,
                  policy_checks_passed=passed, trials=trials, false_claim_control=challenge)
    out.mkdir(parents=True, exist_ok=False)
    for filename, value in (("captures.json", captured), ("projected-traces.json", traces), ("summary.json", report)):
        (out / filename).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(f"Scenes qualified: {qualified}. Policy checks passed: {passed}. "
          f"False claim rejected by evaluator: {challenge['passed']}. {out / 'summary.json'}")
    return 0 if qualified and passed and challenge["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
