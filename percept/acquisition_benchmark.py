"""Measure viewport reflow and matched reading constraints using real browser frames."""
from itertools import groupby
import json

from jsonschema.exceptions import ValidationError

from contracts.validate_contracts import ContractError, check_transition, validate
from .benchmark_io import SceneWorker, playwright_dependency
from .browser_policy import LiveBrowser
from .core import Box, Episode, supports_phrase
from .demo import BASELINE, NARROW, ScanPolicy, load_persona, run


PHRASE = "We can see it now"
REFLOW_TEXT = "Review the temporary draft before applying changes"
LABEL_POINT = (300, 155)
CONTROL_POINT = (300, 230)
PROFILES = {"reference": BASELINE, "short-reading": "short-reading-only",
            "larger-text": "larger-text-only", "narrow": NARROW, "full-structured": BASELINE}
EXPECTED_LABEL = {
    "reference": (PHRASE, PHRASE),
    "short-reading": ("We can see", PHRASE),
    "larger-text": ("", ""),
    "narrow": ("can see it", "can see it"),
    "full-structured": (PHRASE, PHRASE),
}


def chunks(view):
    return [chunk for region in view["observed_regions"]
            for chunk in (region["observed_text_chunks"] or [])]


class AcquisitionProbe(ScanPolicy):
    """Same observation-only script across profiles and button variants."""

    def __init__(self):
        super().__init__((), "status", "")

    def next(self, view):
        index = self.n
        if index in (0, 1, 2, 5):
            x, y = LABEL_POINT if index < 2 else CONTROL_POINT
            return self._action(view, "look", point_css_px=dict(x=x, y=y), dwell_ms=250)
        if index == 3:
            for region in view["observed_regions"]:
                if (region["pointer_permission"] == "click_and_hover"
                        and "Apply" in (region["observed_text_chunks"] or ())):
                    x, y = Box(**region["bounds_css_px"]).centre()
                    return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                        point_css_px=dict(x=round(x), y=round(y)))
        if index == 4:
            return self._action(view, "wait", duration_ms=0)
        if index == 6:
            for region in view["observed_regions"]:
                for label in region["observed_text_chunks"] or ():
                    if label in ("Ready", "Saved"):
                        self.answer = label, dict(view_id=view["view_id"], ref=region["ref"])
        return self._action(view, "stop", report_status="complete" if self.answer else "confused",
                            summary="Finished checking the status.", evidence=[], answer_items=self.answer_items())


class Capture(LiveBrowser):
    def __init__(self, scene):
        self.scene = scene
        self.viewport = Box(0, 0, scene["width"], scene["height"])
        self.revision = 0
        self.task = "acquisition"


class ButtonScene(Capture):
    def __init__(self, worker, initial):
        super().__init__(initial["capture"])
        self.worker = worker
        self.final = initial
        self.dispatch = None

    def click(self, x, y):
        self.final = self.worker.request("click", x=x, y=y)
        self.dispatch = self.final["click"]
        changed = self.final["capture"] != self.scene
        if changed:
            self.scene = self.final["capture"]
            self.revision += 1
        return changed

    def evaluate(self, report, proof=None, *, word_evidence=None):
        state = self.final["state"]
        answer = next((item["value"] for item in (report or {}).get("answer_items", ())
                       if item["question_key"] == "status"), None)
        supported = (answer == state["status"] and answer in ("Ready", "Saved")
                     and supports_phrase((word_evidence or {}).get("status", ()), (answer,)))
        return dict(reported=answer, cited_chunks=(proof or {}).get("status", ()), status_supported=supported,
                    applied=state["applied"], browser_status=state["status"],
                    verified_success=state["applied"] and state["status"] == "Saved" and supported)


def capture_lines(scene):
    return [[dict(text=w["text"], box=w["box"]) for w in row["words"]] for row in scene["text"]]


def qualify_reflow(frames):
    checks = {}
    for name, width, line_count in (("wide", 660, 1), ("narrow", 330, 2), ("restored", 660, 1)):
        frame = frames[name]
        scene, words = frame["capture"], frame["words"]
        lines = [list(group) for _, group in groupby(words, key=lambda word: word["box"]["y"])]
        viewport = Box(0, 0, width, 400)
        container = Box(**frame["container_box"])
        checks[name + "_rendering"] = (
            frame["viewport"] == dict(width=width, height=400)
            and (scene["width"], scene["height"], scene["dpr"]) == (width, 400, 1)
            and frame["font_css_px"] == 16 and viewport.fits(container)
            and all(row["font_css_px"] == 16 for row in scene["text"])
        )
        checks[name + "_words_and_wrap"] = (
            [w["text"] for w in words] == REFLOW_TEXT.split()
            and len(lines) == line_count and capture_lines(scene) == lines
            and all(container.fits(Box(**w["box"])) and w["box"]["width"] > 0 for w in words)
            and [w["source_index"] for row in scene["text"] for w in row["words"]] == list(range(len(words)))
            and len({row["source_node"] for row in scene["text"]}) == 1
        )
    checks["same_word_sizes"] = all(
        [(w["box"]["width"], w["box"]["height"]) for w in frames["wide"]["words"]]
        == [(w["box"]["width"], w["box"]["height"]) for w in frames[name]["words"]]
        for name in ("narrow", "restored")
    )
    checks["container_reflowed"] = frames["narrow"]["container_box"]["height"] > frames["wide"]["container_box"]["height"]
    checks["wide_restored"] = frames["wide"] == frames["restored"]
    return checks


def reflow_projection(scene):
    episode = Episode(Capture(scene), load_persona(BASELINE), full_view=True)
    view = episode.view
    action = dict(schema_version="0.1", kind="action", action_id="action-00000001", view_id=view["view_id"],
                  type="stop", report_status="complete", summary="Recorded the rendered lines.",
                  evidence=[], answer_items=[])
    return [dict(view=view, action=action, receipt=episode.apply(action))]


def qualified_event(dispatch, point):
    """Use browser input event evidence independently of the executor receipt."""
    return bool(dispatch and dispatch["hit_control"] and dispatch["requested"] == point
                and dispatch["received"] == [dict(**point, trusted=True, on_control=True)])


def qualify_buttons(controls):
    checks = {}
    for variant, record in controls.items():
        before, after = record["before"], record["after"]
        scene, geometry = before["capture"], before["geometry"]
        phrase, status, button = (geometry[k] for k in ("phrase", "status", "button"))
        checks[variant + "_rendering"] = (
            (scene["width"], scene["height"], scene["dpr"]) == (600, 400, 1)
            and [w["text"] for w in phrase["words"]] == PHRASE.split()
            and [w["text"] for w in status["words"]] == ["Ready"]
            and [w["text"] for w in button["words"]] == ["Apply"]
            and (phrase["font_css_px"], status["font_css_px"], button["font_css_px"]) == (16, 20, 20)
            and len(scene["controls"]) == 1 and not scene["controls"][0]["disabled"]
            and scene["controls"][0]["bounds"] == button["box"]
            and capture_lines(scene) == [phrase["words"], status["words"], button["words"]]
        )
        checks[variant + "_coordinate_click"] = qualified_event(after["click"], {"x": 300, "y": 245})
        working = variant == "working"
        expected_status = "Saved" if working else "Ready"
        checks[variant + "_fixture_effect"] = (
            before["state"] == dict(applied=False, status="Ready")
            and after["state"] == dict(applied=working, status=expected_status)
            and [w["text"] for row in after["capture"]["text"] for w in row["words"]]
            == [*PHRASE.split(), expected_status, "Apply"]
            and (after["capture"] != scene) == working
        )
    a, b = (controls[v]["before"] for v in ("working", "inert"))
    checks["identical_initial_capture"] = a["capture"] == b["capture"]
    checks["identical_visual_geometry"] = all(a["geometry"][k] == b["geometry"][k] for k in ("phrase", "status", "button"))
    checks["different_hidden_names"] = a["geometry"]["hidden_name"] != b["geometry"]["hidden_name"]
    return checks


def contract_holds(trace, persona, *, full):
    """Audit the public trial, including the accepted stop and its current-view citation."""
    seen_actions = set()
    try:
        for i, step in enumerate(trace):
            view, action, receipt = step["view"], step["action"], step["receipt"]
            following = trace[i + 1]["view"] if i + 1 < len(trace) else None
            if full:
                # Full structured control uses the same wire schemas but can see
                # outside the constrained aperture and read before the first look.
                for schema, value in (("view", view), ("action", action), ("action-result", receipt)):
                    validate(schema, value)
                if (view["view_id"] != action["view_id"] or receipt["view_id"] != action["view_id"]
                        or receipt["action_id"] != action["action_id"]
                        or receipt["new_view_id"] != (following["view_id"] if following else None)):
                    return False
            else:
                check_transition(action, receipt, view, following, persona)
            if action["action_id"] in seen_actions:
                return False
            seen_actions.add(action["action_id"])
            if action["type"] == "stop":
                # This probe remembers its answer only when it reads the final
                # status. Earlier observations were never retained for citation.
                readable = {(view["view_id"], region["ref"]) for region in view["observed_regions"]
                            if region["observed_text_chunks"]}
                cited = action["evidence"] + [ref for item in action["answer_items"] for ref in item["evidence"]]
                if (following is not None or receipt["status"] != "applied" or receipt["evidence_refs"]
                        or any((ref["view_id"], ref["ref"]) not in readable for ref in cited)):
                    return False
    except (ContractError, ValidationError):
        return False
    return bool(trace and trace[-1]["action"]["type"] == "stop")


def check_trial(result, dispatch, variant, mode):
    trace = result["trace"]
    working = variant == "working"
    receipt_status = ["applied"] * 7
    receipt_status[3] = "applied" if working else "no_effect"
    receipt_status[4] = "no_effect"
    shape = [s["action"]["type"] for s in trace] == ["look", "look", "look", "pointer", "wait", "look", "stop"]
    checks = dict(prescribed_actions=shape)
    full = mode == "full-structured"
    envelope = "full_structured_wire_contract" if full else "constrained_view_and_transition_contract"
    checks[envelope] = contract_holds(trace, load_persona(PROFILES[mode]), full=full)
    if not shape or not checks[envelope]:
        return checks
    observations = [chunks(step["view"]) for step in trace]
    first, second = EXPECTED_LABEL[mode]
    for index, expected in ((1, first), (2, second)):
        label = [c for c in observations[index] if c not in ("Apply", "Ready")]
        checks[f"look_{index}_phrase"] = label == ([expected] if expected else [])
    checks["initial_acquisition"] = ("Ready" in observations[0] and PHRASE in observations[0]
                                     if full else not observations[0])
    checks["paid_looks"] = result["metrics"]["looks"] == 4
    checks["receipts"] = [step["receipt"]["status"] for step in trace] == receipt_status
    checks["coordinate_click"] = qualified_event(dispatch, trace[3]["action"]["point_css_px"])
    checks["observed_control_and_status"] = all(word in observations[3] for word in ("Ready", "Apply"))
    status = "Saved" if working else "Ready"
    for index, phase in ((4, "click"), (5, "wait")):
        expected = ([status] if full or not working else [])
        checks[phase + "_passive_status"] = [c for c in observations[index] if c in ("Saved", "Ready")] == expected
    evaluation = result["evaluation"]
    checks["inspected_status"] = (
        status in observations[6] and evaluation["browser_status"] == status
        and evaluation["reported"] == status and evaluation["status_supported"]
        and evaluation["applied"] == working and evaluation["verified_success"] == working
    )
    return checks


def run_benchmark(decklab, browser, out):
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    controls, trials, frames, traces = {}, {}, {}, {"buttons": {}, "reflow": {}}
    with SceneWorker("acquisition_scene.cjs", module, browser) as worker:
        browser_version = worker.request("version")
        reflow = worker.request("reflow")
        for name, frame in reflow.items():
            traces["reflow"][name] = reflow_projection(frame["capture"])
        for variant in ("working", "inert"):
            before = worker.request("start", variant=variant)
            try:
                after = worker.request("click", x=300, y=245)
                controls[variant] = dict(before=before, after=after)
            finally:
                worker.request("finish")
            trials[variant], frames[variant], traces["buttons"][variant] = {}, {}, {}
            for mode, profile in PROFILES.items():
                initial = worker.request("start", variant=variant)
                try:
                    adapter = ButtonScene(worker, initial)
                    result = run(adapter, profile, full_view=mode == "full-structured", policy=AcquisitionProbe())
                    result["checks"] = check_trial(result, adapter.dispatch, variant, mode)
                    frames[variant][mode] = dict(initial=initial, final=adapter.final)
                    traces["buttons"][variant][mode] = result.pop("trace")
                    trials[variant][mode] = result
                finally:
                    worker.request("finish")
    qualification = {**qualify_buttons(controls), **qualify_reflow(reflow)}
    qualification["matched_starts"] = all(frame["initial"] == controls[v]["before"]
                                            for v, variants in frames.items() for frame in variants.values())
    for mode in PROFILES:
        left, right = (traces["buttons"][v][mode] for v in ("working", "inert"))
        same = len(left) >= 4 and len(right) >= 4 and left[:3] == right[:3]
        same = same and all(left[3][key] == right[3][key] for key in ("view", "action"))
        trials["inert"][mode]["checks"]["identical_pre_click_observations_and_actions"] = same

    reflow_lines = {name: chunks(steps[0]["view"]) for name, steps in traces["reflow"].items()}
    reflow_checks = {name: labels == [" ".join(w["text"] for w in row) for row in capture_lines(reflow[name]["capture"])]
                     for name, labels in reflow_lines.items()}
    passed = (all(all(result["checks"].values()) for variants in trials.values() for result in variants.values())
              and all(reflow_checks.values()))
    qualified = all(qualification.values())
    findings = []
    if qualified:
        for mode, steps in traces["buttons"]["working"].items():
            if len(steps) < 3:
                continue
            first, second = (" ".join(c for c in chunks(steps[i]["view"]) if c not in ("Apply", "Ready"))
                             for i in (1, 2))
            explanation = f"The first look showed “{first}”." if first else "The first look yielded no words."
            explanation += f" The second showed “{second}”." if second else " The second also yielded no words."
            findings.append(dict(condition=f"{mode} at 16 CSS pixels", outcome=second or "Unread",
                                 explanation=explanation, trace=["buttons", "working", mode], step=3))
        for variant, rows in trials.items():
            evaluation = rows["reference"]["evaluation"]
            verified_input = rows["reference"]["checks"].get("coordinate_click", False)
            explanation = "The requested click reached Apply." if verified_input else "The requested click was unverified."
            if evaluation["status_supported"]:
                explanation += " The policy cited the displayed status."
            findings.append(dict(condition=f"Reference click, {variant} control", outcome=evaluation["browser_status"],
                                 explanation=explanation, trace=["buttons", variant, "reference"],
                                 step=len(traces["buttons"][variant]["reference"])))
        findings.append(dict(condition="330 CSS-pixel viewport", outcome=f"{len(reflow_lines['narrow'])} projected lines",
                             explanation="Narrowing the viewport wrapped the measured words. Restoring its width reproduced the initial frame.",
                             trace=["reflow", "narrow"], step=1))
    report = dict(scene_qualification=qualified, qualification=qualification, policy_checks_passed=passed,
                  browser_version=browser_version, playwright_core=version, trials=trials,
                  reflow_lines=reflow_lines, reflow_projection_checks=reflow_checks, findings=findings)
    for filename, value in (("captures.json", dict(controls=controls, buttons=frames, reflow=reflow)),
                            ("projected-traces.json", traces), ("summary.json", report)):
        (out / filename).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return report
