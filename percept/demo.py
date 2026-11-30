"""Synthetic apply/read/undo benchmark; no network, browser, or model required."""
from copy import deepcopy
from pathlib import Path
import argparse
import json

from .core import Box, Region, Episode, ROOT, word_boxes

BASELINE = "attentive-foveated-baseline"
NARROW = "narrow-field-only"


class Synthetic:
    viewport = Box(0, 0, 400, 640)

    def __init__(self, layout):
        if layout not in ("near", "far"):
            raise ValueError("unknown layout")
        self.layout = layout
        self.revision = 0
        self.active = False
        self.history = []

    @staticmethod
    def _region(key, label, x, y, w=104, button=False):
        return Region(key, Box(x, y, w, 32), word_boxes(label, x + (w - len(label)*7)/2, y + 8, 14),
                      button, font_css_px=14, private_ax_name=f"PRIVATE_APP_{key}")

    def capture(self):
        r = self._region
        shapes = [r("header", "Settings", 144, 56)]
        if self.active:
            shapes.append(r("status", "Mode: trial", 148, 304))
            x, y = (148, 352) if self.layout == "near" else (280, 544)
            shapes.append(r("undo", "Undo", x, y, button=True))
        else:
            shapes.append(r("apply", "Apply", 148, 304, button=True))
        shapes += [r("help", "Help", 40, 448, button=True),
                   r("details", "Details", 256, 160, button=True)]
        return self.revision, tuple(shapes)

    def click(self, x, y):
        target = next((r.key for r in self.capture()[1] if r.button and r.box.contains(x, y)), None)
        if target not in ("apply", "undo"):
            return False
        self.history.append(target)
        self.active = target == "apply"
        self.revision += 1
        return True

    @staticmethod
    def matches_target(chunk):
        return chunk == "Undo"

    def evaluate(self, report, proof=None):
        applied = "apply" in self.history
        restored = self.history == ["apply", "undo"] and not self.active
        answer = bool(report and any(a["question_key"] == "mode" and a["value"] == "trial"
                                     and a["evidence"] for a in report["answer_items"])
                      and "Mode: trial" in (proof or {}).get("mode", ()))
        complete = bool(report and report["report_status"] == "complete")
        return dict(applied=applied, restored=restored, answer_correct=answer,
                    verified_success=applied and restored and answer and complete)


class ScanPolicy:
    """One observation-only deterministic policy, shared by all matched conditions."""
    def __init__(self, stages, question_key, read_prefix):
        self.stages = tuple(stages)
        self.question_key = question_key
        self.read_prefix = read_prefix
        self.stage = 0
        self.visited = set()
        self.answer = None
        self.n = 0

    def _action(self, view, kind, **fields):
        self.n += 1
        return dict(schema_version="0.1", kind="action", action_id=f"action-{self.n:08x}",
                    view_id=view["view_id"], type=kind, **fields)

    def read_answer(self, label, view, region):
        if label.startswith(self.read_prefix):
            return label.removeprefix(self.read_prefix).strip()
        return None

    def answer_evidence(self):
        return [self.answer[1]] if self.answer else []

    def remember(self):
        return self.answer_evidence()

    def answer_items(self):
        if not self.answer:
            return []
        return [dict(question_key=self.question_key, value=self.answer[0], evidence=self.answer_evidence())]

    def preferred_looks(self, view, goal):
        return []

    def matches_button(self, label, goal):
        return label == goal

    def choose_look(self, view, goal, local, cues, grid):
        return next((p for p in self.preferred_looks(view, goal) + local + cues + grid
                     if p not in self.visited), None)

    def begin_stage(self, reason):
        self.visited.clear()

    def next(self, view):
        a = self._action
        if self.stage == len(self.stages):
            return a(view, "stop", report_status="complete", summary="Attempted all task steps.",
                     answer_items=self.answer_items(), evidence=[])
        goal = self.stages[self.stage]
        seen = view["observed_regions"]
        for obs in seen:
            for label in obs["observed_text_chunks"] or []:
                answer = self.read_answer(label, view, obs) if goal == "read" else None
                if answer is not None:
                    self.answer = (answer,
                                   dict(view_id=view["view_id"], ref=obs["ref"]))
                    self.stage += 1
                    self.begin_stage('read')
                    return self.next(view)
                if self.matches_button(label, goal) and obs["pointer_permission"] == "click_and_hover":
                    b = Box(**obs["bounds_css_px"])
                    x, y = b.centre()
                    return a(view, "pointer", operation="click",
                             perceived_ref=obs["ref"], point_css_px=dict(x=x, y=y))
        return self.search(view, goal)

    def search(self, view, goal):
        a = self._action
        seen = view["observed_regions"]
        if view["budgets"]["looks_remaining"] <= 0 or view["budgets"]["actions_remaining"] <= 1:
            return a(view, "stop", report_status="confused", summary="Task could not be verified with remaining looks.",
                     answer_items=self.answer_items(), evidence=[])
        start = view["fixation_css_px"]
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        local = [(start["x"], start["y"])]
        cues = [Box(**r["bounds_css_px"]).centre() for r in
                [*view["peripheral_cues"], *seen] if r.get("reading_availability") != "readable_now"]
        cues = list(dict.fromkeys((round(x / 4) * 4, round(y / 4) * 4) for x, y in cues))
        cues.sort(key=lambda p: ((p[0]-start["x"])**2 + (p[1]-start["y"])**2, p))
        # Scan a regular lattice when no relevant cue is available. No fixtures/targets are passed in.
        # Sort against a fixed origin so successive looks cannot drift indefinitely.
        grid = [(w * i / 10, h * j / 10) for j in (1, 3, 5, 7, 9) for i in (1, 3, 5, 7, 9)]
        grid.sort(key=lambda p: ((p[0]-w/2)**2 + (p[1]-h/2)**2, p))
        point = self.choose_look(view, goal, local, cues, grid)
        if point is None:
            return a(view, "stop", report_status="confused", summary="Scan finished without finding the next step.",
                     answer_items=self.answer_items(), evidence=[])
        self.visited.add(point)
        return a(view, "look", point_css_px=dict(zip(("x", "y"), point)), dwell_ms=250)

    def accept(self, action, receipt):
        if action["type"] == "pointer" and receipt["status"] == "applied":
            self.stage += 1
            self.begin_stage('pointer')


def load_persona(name):
    return json.loads((ROOT / "contracts" / "personas" / (name + ".json")).read_text(encoding="utf-8"))


def run(adapter, profile, seed=0, *, full_view=False, policy=None, max_looks=None, initial_fixation=None):
    persona = load_persona(profile)
    if max_looks is not None:
        limit = persona["run_budget"]["max_looks"]
        if type(max_looks) is not int or not 1 <= max_looks <= limit:
            raise ValueError(f"max_looks must be an integer from 1 to {limit}")
        persona["run_budget"]["max_looks"] = max_looks
    ep = Episode(adapter, persona, seed, full_view=full_view, initial_fixation=initial_fixation)
    policy = policy or ScanPolicy(["Apply", "read", "Undo"], "mode", "Mode:")
    trace = []
    contextual = getattr(policy, "next_with_context", None)
    initial_view = ep.view
    while ep.reports is None and ep.actions_left:
        view = deepcopy(ep.view)
        action = contextual(view, ep.retained_context()) if contextual else policy.next(view)
        if action is None:
            break
        for proof in policy.remember():
            ep.retain(proof)
        result = ep.apply(action)
        policy.accept(action, result)
        trace.append(dict(view=view, action=action, receipt=result))
    # Adapters that supply private source positions can check the provenance of cited words.
    evidence = {"word_evidence": ep.answer_word_evidence} if ep.answer_word_evidence else {}
    result = dict(metrics={**ep.private_metrics, "actions": len(trace)},
                  evaluation=adapter.evaluate(ep.reports, ep.answer_proof, **evidence), trace=trace, profile=profile,
                  full_view=full_view, seed=seed)
    external_report = getattr(policy, "report", None)
    if external_report:
        result["external"] = external_report(initial_view, seed)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--trace", type=Path, help="write private synthetic evidence to a new JSON file")
    args = parser.parse_args()
    results = []
    for layout in ("near", "far"):
        for profile, full in ((BASELINE, False), (NARROW, False), (BASELINE, True)):
            results.append(dict(layout=layout, **run(Synthetic(layout), profile, args.seed, full_view=full)))
    if args.trace:
        with args.trace.open("x", encoding="utf-8") as handle:
            json.dump(results, handle, indent=2)
            handle.write("\n")
    for result in results:
        print(json.dumps({k: v for k, v in result.items() if k != "trace"}, sort_keys=True))
    return 0 if all(r["evaluation"]["verified_success"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
