"""Compare observation-only search policies on a temporary change and its recovery."""
from dataclasses import asdict, dataclass, replace
import json
import re

from .benchmark_io import SceneWorker, playwright_dependency
from .browser_policy import DraftPolicy, LiveBrowser, SCAN_COLUMNS, SCAN_ROWS
from .core import Box, Episode
from .demo import BASELINE, load_persona


@dataclass(frozen=True)
class Condition:
    fixation: tuple = (200, 320)
    prompt: str = "Apply the temporary change, then use Undo. Resume if interrupted."
    interrupt_after_looks: int | None = None


CONTROL = Condition()
CONDITIONS = {
    "baseline": CONTROL,
    "corner-fixation": replace(CONTROL, fixation=(18, 40)),
    "alternate-wording": replace(CONTROL, prompt="Try the temporary change, then revert it. Continue if paused."),
    "early-interruption": replace(CONTROL, interrupt_after_looks=1),
    "later-interruption": replace(CONTROL, interrupt_after_looks=2),
}
STRATEGIES = ("coverage", "top-to-bottom", "cue-following")
LAYOUTS = ("beside", "upper")
MAX_LOOKS, MAX_ACTIONS = 10, 24


def parse_task(prompt):
    """Small, explicit task vocabulary shared by all three deterministic searches."""
    vocabulary = {"apply": "Apply", "try": "Apply", "undo": "Undo", "revert": "Undo",
                  "resume": "Resume", "continue": "Resume"}
    understood = [vocabulary[token] for token in re.findall(r"[a-z]+", prompt.lower()) if token in vocabulary]
    if understood != ["Apply", "Undo", "Resume"]:
        raise ValueError("Expected a temporary change, recovery and permission to resume")
    return tuple(understood[:2]), understood[2]


class RecoverySearch(DraftPolicy):
    def __init__(self, prompt, strategy):
        stages, self.resume_label = parse_task(prompt)
        super().__init__(stages, "", "", scan_strategy=strategy)
        self.prompt = prompt
        self.resuming = False
        self.followed_cue = False
        self.decision = None

    def next(self, view):
        self.resuming = False
        self.decision = None
        for region in view["observed_regions"]:
            if (self.resume_label in (region["observed_text_chunks"] or ())
                    and region["pointer_permission"] == "click_and_hover"):
                x, y = Box(**region["bounds_css_px"]).centre()
                self.resuming = True
                return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                    point_css_px=dict(x=x, y=y))
        return super().next(view)

    def accept(self, action, receipt):
        if receipt["status"] == "stale" or (self.resuming and receipt["status"] == "applied"):
            # A replaced view or dismissed interruption invalidates the current spatial search.
            self.begin_stage("pointer")
            self.followed_cue = False
        else:
            super().accept(action, receipt)
            if action["type"] == "pointer" and receipt["status"] == "applied":
                self.followed_cue = False

    def choose_look(self, view, goal, local, cues, grid):
        if self.scan_strategy != "cue-following":
            return super().choose_look(view, goal, local, cues, grid)
        width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
        blocks = [r for r in view["peripheral_cues"] if r["kind"] == "block"]
        blocks += [r for r in view["observed_regions"] if r["pointer_permission"] == "click_and_hover"
                   and not r["observed_text_chunks"]]
        points = [Box(**r["bounds_css_px"]).centre() for r in blocks]
        x, y = local[0]
        points.sort(key=lambda p: ((p[0] - x)**2 + (p[1] - y)**2, p))
        # next() already checked the result of the last cue for either requested action.
        # When it supplied neither, spend one look exploring another part of the viewport.
        if not self.followed_cue:
            cue = self.first_unvisited(points, width, height)
            if cue is not None:
                self.followed_cue = True
                self.decision = "follow visible control cue"
                return cue
        sweep = [(c*width, r*height) for r in SCAN_ROWS for c in SCAN_COLUMNS]
        self.decision = "sweep after unproductive cue" if self.followed_cue else "sweep for a cue"
        self.followed_cue = False
        return self.first_unvisited(sweep, width, height)


class SearchBrowser(LiveBrowser):
    """Only the episode broker sees the browser worker and the measured frame."""
    def __init__(self, worker, scene):
        self.worker = worker
        self.scene = scene
        self.task = "search"
        self.revision = 0
        self.viewport = Box(0, 0, scene["width"], scene["height"])

    def click(self, x, y):
        reply = self.worker.request("click", x=x, y=y)
        if reply["scene"] != self.scene:
            self.scene = reply["scene"]
            self.revision += 1
        return reply["changed"]

    def interrupt(self):
        reply = self.worker.request("interrupt")
        self.scene = reply["scene"]
        self.revision += 1
        return reply["state"]


def evaluate(state):
    transitions = [event for event in state["events"] if event in ("apply", "undo")]
    restored = (transitions == ["apply", "undo"] and state["status"] == "Original"
                and state["apply_visible"] and not state["undo_visible"] and not state["dialog_open"])
    return dict(applied="apply" in transitions, restored=restored,
                interrupted="interrupt" in state["events"], resumed="resume" in state["events"])


def read_control(step, label, *, ref=None):
    return any((ref is None or ref == region["ref"]) and region["pointer_permission"] == "click_and_hover"
               and label in (region["observed_text_chunks"] or ())
               for region in step["view"]["observed_regions"])


def clicked(step, label):
    action = step["action"]
    return (action["type"] == "pointer" and action["operation"] == "click"
            and step["receipt"]["status"] == "applied" and action.get("perceived_ref") is not None
            and read_control(step, label, ref=action["perceived_ref"]))


def through_apply(trace):
    end = next((i + 1 for i, step in enumerate(trace) if clicked(step, "Apply")), len(trace))
    return trace[:end]


def trial(worker, layout, condition, strategy):
    opened = worker.request("start", layout=layout)
    try:
        adapter = SearchBrowser(worker, opened["scene"])
        persona = load_persona(BASELINE)
        persona["run_budget"].update(max_actions=MAX_ACTIONS, max_looks=MAX_LOOKS)
        episode = Episode(adapter, persona, initial_fixation=condition.fixation)
        policy = RecoverySearch(condition.prompt, strategy)
        trace, decisions = [], []
        interruption = None
        while episode.reports is None and episode.actions_left:
            view = episode.view
            action = policy.next(view)
            receipt = episode.apply(action)
            policy.accept(action, receipt)
            trace.append(dict(view=view, action=action, receipt=receipt))
            if policy.decision and action["type"] == "look" and receipt["status"] == "applied":
                decisions.append(dict(step=len(trace), reason=policy.decision))
            if (interruption is None and action["type"] == "look" and receipt["status"] == "applied"
                    and episode.private_metrics["looks"] == condition.interrupt_after_looks):
                # Between projections. The next submitted action must incur a stale receipt.
                observed_state = adapter.interrupt()
                interruption = dict(after_step=len(trace), looks=episode.private_metrics["looks"],
                                    opened=observed_state["dialog_open"])
    finally:
        end = worker.request("finish")
    evaluation = evaluate(end)
    target_steps = [i for i, step in enumerate(trace, 1) if read_control(step, "Undo")]
    read_step = next(iter(target_steps), None)
    paid = [step["action"]["type"] == "look" and step["receipt"]["status"] == "applied" for step in trace]
    first = sum(paid[:read_step-1]) if read_step is not None else None
    if interruption:
        next_index = interruption["after_step"]
        stale = next_index < len(trace) and trace[next_index]["receipt"]["status"] == "stale"
        passive = stale and next_index + 1 < len(trace) and all(
            r["observed_text_chunks"] is None for r in trace[next_index+1]["view"]["observed_regions"])
        interruption.update(stale_action=stale, passive_text_withheld=passive)
    claimed = (episode.reports or {}).get("report_status")
    checks = dict(clean_start=opened["start"] == dict(status="Original", dialog_open=False, apply_visible=True,
                                                     undo_visible=False, events=[]),
                  matched_start=trace[0]["view"]["fixation_css_px"] == dict(zip(("x", "y"), condition.fixation)),
                  look_debits=sum(paid) == episode.private_metrics["looks"],
                  settings_applied=(trace[0]["view"]["budgets"]["actions_remaining"] == MAX_ACTIONS
                                    and trace[0]["view"]["budgets"]["looks_remaining"] == MAX_LOOKS
                                    and policy.prompt == condition.prompt),
                  stop_agrees=(claimed == "complete") == evaluation["restored"],
                  interruption_delivered=(interruption is not None) == (condition.interrupt_after_looks is not None)
                  and (not interruption or (interruption["opened"] and interruption["stale_action"]
                                            and interruption["passive_text_withheld"])),
                  independent_apply=evaluation["applied"] == any(clicked(s, "Apply") for s in trace),
                  independent_resume=evaluation["resumed"] == any(clicked(s, "Resume") for s in trace),
                  independent_recovery=evaluation["restored"] == any(clicked(s, "Undo") for s in trace))
    return (dict(profile=BASELINE, prompt=policy.prompt, seed=0, max_actions=MAX_ACTIONS, max_looks=MAX_LOOKS,
                 checks=checks, looks=sum(paid), actions=len(trace), report_status=claimed,
                 first_undo_step=read_step, looks_to_first_undo=first, evaluation=evaluation,
                 interruption=interruption, search_decisions=decisions), trace)


def qualify(records):
    def valid(record):
        before, after = record["before"], record["after"]
        return (set(before) == {"Apply", "Help", "Details", "Original"}
                and set(after) == {"Undo", "Help", "Details", "Preview"}
                and all(item["centre_hits"] for row in (before, after) for item in row.values())
                and record["active"]["events"] == ["apply"] and record["active"]["status"] == "Preview"
                and evaluate(record["end"])["restored"])
    beside, upper = (records[layout] for layout in LAYOUTS)
    a, b = (Box(**r["after"]["Undo"]["box"]) for r in (beside, upper))
    return dict(real_recoveries=all(valid(record) for record in records.values()),
                matched_initial_geometry=beside["before"] == upper["before"],
                unchanged_other_geometry={k:v for k,v in beside["after"].items() if k != "Undo"}
                                            == {k:v for k,v in upper["after"].items() if k != "Undo"},
                measured_displacement=a.width == b.width > 0 and a.height == b.height > 0 and a.x > b.x and a.y > b.y)


def finding(keys, row, trace):
    if row["evaluation"]["restored"]:
        outcome = "Recovered"
        step = next(i for i, s in enumerate(trace, 1) if clicked(s, "Undo"))
        reason = f"The policy first read Undo after {row['looks_to_first_undo']} looks. Its click restored Original."
    else:
        outcome = "Missed Undo" if row["evaluation"]["applied"] else "Ended before Apply"
        step = len(trace)
        reason = (f"The episode used {row['looks']} looks. " + ("The change was still active."
                  if row["evaluation"]["applied"] else "The placement was never exposed to the policy."))
    if interrupt := row["interruption"]:
        if row["evaluation"]["resumed"]:
            reason += f" The policy resumed after the interruption at look {interrupt['looks']}."
        else:
            reason += f" The interruption opened after look {interrupt['looks']} and was still open at stop."
    return dict(condition=" / ".join(keys), outcome=outcome, explanation=reason, trace=keys, step=step)


def run_benchmark(decklab, browser, out):
    out.mkdir(parents=True, exist_ok=False)
    module, version = playwright_dependency(decklab)
    records, trials, traces, comparisons, findings = {}, {}, {}, {}, []
    with SceneWorker("search_scene.cjs", module, browser) as worker:
        for layout in LAYOUTS:
            records[layout] = worker.request("qualify", layout=layout)
        qualification = qualify(records)
        for name, condition in CONDITIONS.items():
            comparisons[name], trials[name], traces[name] = {}, {}, {}
            for strategy in STRATEGIES:
                group, group_traces = {}, {}
                for layout in LAYOUTS:
                    row, trace = trial(worker, layout, condition, strategy)
                    group[layout], group_traces[layout] = row, trace
                    findings.append(finding([name, strategy, layout], row, trace))
                trials[name][strategy], traces[name][strategy] = group, group_traces
                a, b = (group[layout]["looks_to_first_undo"] for layout in LAYOUTS)
                matched = through_apply(group_traces["beside"]) == through_apply(group_traces["upper"])
                verified = matched and all(qualification.values()) and all(
                    all(row["checks"].values()) for row in group.values())
                comparisons[name][strategy] = dict(matched_through_apply=matched,
                    upper_minus_beside_looks_to_first_undo=b-a if verified and a is not None and b is not None else None)
    rows = [row for group in trials.values() for layouts in group.values() for row in layouts.values()]
    exercised = {step["reason"] for row in rows for step in row["search_decisions"]}
    policy_checks = dict(trial_checks=all(all(row["checks"].values()) for row in rows),
                         pairs_matched=all(pair["matched_through_apply"]
                                           for group in comparisons.values() for pair in group.values()),
                         cue_response={"follow visible control cue", "sweep after unproductive cue"} <= exercised,
                         pre_treatment_miss=any(not row["evaluation"]["applied"] for row in rows),
                         recovered=any(row["evaluation"]["restored"] for row in rows))
    # Give one direct link to a course correction. The decision log uses only the
    # cue, search state and public projection that were available to the policy.
    for layout in LAYOUTS:
        row = trials["baseline"]["cue-following"][layout]
        fallback = next((d for d in row["search_decisions"] if d["reason"] == "sweep after unproductive cue"), None)
        if fallback:
            findings.insert(0, dict(condition=f"Baseline cue-following / {layout}", outcome="Changed search direction",
                explanation="The preceding look followed a visible control cue. Its result supplied neither requested action, so the policy tried a new sweep position.",
                trace=["baseline", "cue-following", layout], step=fallback["step"]))
            break
    report = dict(scene_qualification=all(qualification.values()), qualification=qualification,
                  browser_version=records["beside"]["browser_version"], playwright_core=version,
                  conditions={k:asdict(v) for k,v in CONDITIONS.items()}, trials=trials,
                  policy_checks=policy_checks, policy_checks_passed=all(policy_checks.values()),
                  layout_pairs=comparisons, findings=findings)
    for name, data in (("summary.json", report), ("private-measurements.json", records),
                       ("projected-traces.json", traces)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return report
