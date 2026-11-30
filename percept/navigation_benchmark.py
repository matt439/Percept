"""Measure a browser focus-order detour during recovery from a temporary edit."""
import json
from pathlib import Path

from .benchmark_io import SceneWorker, playwright_dependency
from .browser_policy import LiveBrowser
from .core import Box, Episode
from .demo import BASELINE, ScanPolicy, load_persona, run


VARIANTS = ("original", "detour", "restored")
PROFILES = ("reference", "full-structured")
TASK = "Open Recovery, review the temporary edit, use Undo, then close the review dialog."


class NavigationScene(LiveBrowser):
    """Private measurement channel. Only Episode's projections reach the policy."""

    def __init__(self, worker, variant, method):
        self.worker = worker
        self.task = "navigation"
        self.key_chords = ("Tab", "Shift+Tab", "Enter", "Space", "Escape") if method == "keyboard" else ()
        self.history = [worker.request("start", variant=variant)]
        self.scene = self.history[0]["scene"]
        self.viewport = Box(0, 0, self.scene["width"], self.scene["height"])
        self.revision = 0

    @property
    def state(self):
        return self.history[-1]["state"]

    def input(self, operation, **fields):
        reply = self.worker.request(operation, **fields)
        self.history.append(dict(operation=operation, requested=fields, **reply))
        changed = self.scene != reply["scene"]
        if changed:
            self.scene = reply["scene"]
            self.revision += 1
        return changed

    def press_key(self, chord):
        changed = self.input("key", chord=chord)
        if not self.history[-1]["dispatched"]:
            return "stale"
        return "applied" if changed else "no_effect"

    def click(self, x, y):
        return self.input("click", x=x, y=y)

    def scroll(self, x, y, dx, dy):
        previous = self.state["scroll_top"]
        self.input("wheel", x=x, y=y, dy=dy)
        return previous != self.state["scroll_top"]

    def evaluate(self, report, proof=None):
        state = self.state
        initial = self.history[0]["state"]
        activations = [event["target"] for record in self.history for event in record["events"]
                       if event["type"] == "click" and event["trusted"]]
        opened = any(record["state"]["dialog_open"] for record in self.history)
        restored = (initial["edit_value"] != initial["original_value"]
                    and state["edit_value"] == initial["original_value"] and state["undo_count"] == 1)
        closed = opened and not state["dialog_open"]
        expected = ["recovery", "review", "undo"] + ([] if self.key_chords else ["close"])
        return dict(verified_success=restored and closed and activations == expected,
                    edit_restored=restored, dialog_closed=closed, focus_returned=closed and state["focus"] == "review",
                    claimed_complete=bool(report and report["report_status"] == "complete"))


def focused_region(view):
    return next((region for region in view["observed_regions"] if region["ref"] == view["focus_ref"]), None)


class RecoveryPolicy(ScanPolicy):
    """Read a focused label before activating; native traversal supplies the next candidate."""

    def __init__(self, method):
        super().__init__(("Recovery", "Review", "Undo", "Close"), "", "")
        self.method = method

    def next(self, view):
        if self.method == "pointer" or self.stage == len(self.stages):
            return super().next(view)
        if view["budgets"]["actions_remaining"] <= 1:
            return self._action(view, "stop", report_status="confused", summary="Ran out of navigation actions.",
                                evidence=[], answer_items=[])
        if self.stages[self.stage] == "Close":
            return self._action(view, "key", chord="Escape")
        region = focused_region(view)
        if region:
            labels = region["observed_text_chunks"] or []
            if self.stages[self.stage] in labels and "Enter" in view["allowed_key_chords"]:
                return self._action(view, "key", chord="Enter")
            if not labels and view["budgets"]["looks_remaining"]:
                return self._action(view, "look", point_css_px=centre(region["bounds_css_px"]), dwell_ms=250)
        return self._action(view, "key", chord="Tab")

    def accept(self, action, receipt):
        super().accept(action, receipt)
        if action.get("chord") in ("Enter", "Escape") and receipt["status"] == "applied":
            self.stage += 1


def centre(bounds):
    x, y = Box(**bounds).centre()
    return dict(x=x, y=y)


def native_delivery(record):
    """Correlate each executor request with the event Chromium delivered."""
    fields = record["requested"]
    if not record["dispatched"]:
        return False
    events = [event for event in record["events"] if event["trusted"]]
    if record["operation"] == "key":
        chord = fields["chord"]
        key = {"Shift+Tab": "Tab", "Space": " "}.get(chord, chord)
        return any(event["type"] == "keydown" and event["key"] == key
                   and event["shift"] == (chord == "Shift+Tab") for event in events)
    if record["operation"] == "click":
        return any(event["type"] == "click" and abs(event["x"] - fields["x"]) < 1
                   and abs(event["y"] - fields["y"]) < 1 for event in events)
    return any(event["type"] == "wheel" for event in events)


def qualifier(adapter, variant):
    """Independently exercise the planted tab order, scroll clipping and native dialog return."""
    ep = Episode(adapter, load_persona(BASELINE))
    trace, checks = [], {}

    def apply(kind, **fields):
        view = ep.view
        action = dict(schema_version="0.1", kind="action", action_id=f"action-{len(trace) + 1:08x}",
                      view_id=view["view_id"], type=kind, **fields)
        receipt = ep.apply(action)
        trace.append(dict(view=view, action=action, receipt=receipt))
        return receipt["status"]

    def press(chord, target):
        status = apply("key", chord=chord)
        return status == "applied" and adapter.state["focus"] == target

    initial = adapter.state
    checks["initial"] = (initial["focus"] is None and not initial["expanded"] and not initial["dialog_open"]
                         and initial["edit_value"] == "temporary" and initial["undo_count"] == 0
                         and initial["detour_tab_index"] == (0 if variant == "detour" else -1)
                         and initial["restored_from_detour"] == (variant == "restored"))
    checks["disclosure_focus"] = press("Tab", "recovery") and focused_region(ep.view) is not None
    checks["expanded"] = press("Space", "recovery") and adapter.state["expanded"]
    if variant == "detour":
        checks["extra_tab_stop"] = press("Tab", "detour")
    checks["review_focused"] = press("Tab", "review") and adapter.state["visible"]["review"]
    previous = "detour" if variant == "detour" else "recovery"
    checks["reverse_order"] = press("Shift+Tab", previous)
    checks["forward_order"] = press("Tab", "review")

    # A wheel can leave the active element outside the clipped disclosure. The
    # qualifier deliberately points inside the scroller; the executor still
    # requires an observed region for the wheel, and observed focus for Enter.
    box = adapter.state["boxes"]["review"]
    point = centre(box)
    checks["read_before_wheel"] = (apply("look", point_css_px=point, dwell_ms=250) == "applied"
                                   and (focused_region(ep.view) or {}).get("observed_text_chunks") == ["Review"])
    before = adapter.state["scroll_top"]
    checks["wheel_left_focus_offscreen"] = (
        apply("scroll", at_css_px=point, delta_x_css_px=0, delta_y_css_px=800) == "applied"
        and adapter.state["scroll_top"] > before and adapter.state["focus"] == "review"
        and not adapter.state["visible"]["review"] and ep.view["focus_ref"] is None)
    prior_count = len(adapter.history)
    checks["hidden_focus_activation_rejected"] = (
        apply("key", chord="Enter") == "rejected" and prior_count == len(adapter.history)
        and not adapter.state["dialog_open"])
    point = centre(adapter.state["boxes"]["detour"])
    checks["wheel_restored_visible_focus"] = (
        apply("scroll", at_css_px=point, delta_x_css_px=0, delta_y_css_px=-800) == "applied"
        and adapter.state["visible"]["review"] and adapter.state["focus"] == "review"
        and focused_region(ep.view) is not None)
    checks["dialog_opened"] = press("Enter", "undo") and adapter.state["dialog_open"]
    checks["undo_applied"] = (press("Enter", "undo") and adapter.state["edit_value"] == initial["original_value"]
                              and adapter.state["undo_count"] == 1)
    checks["focus_returned"] = (press("Escape", "review") and not adapter.state["dialog_open"]
                                and focused_region(ep.view) is not None)
    apply("stop", report_status="complete" if all(checks.values()) else "confused",
          summary="Finished native focus probes.", evidence=[], answer_items=[])
    checks["all_requested_input_delivered"] = all(native_delivery(row) for row in adapter.history[1:])
    return checks, trace


def visible_readings(view):
    return {(tuple(sorted(region["bounds_css_px"].items())), chunk)
            for region in view["observed_regions"] for chunk in region["observed_text_chunks"] or ()}


def passive_reading_check(trace):
    if not trace or visible_readings(trace[0]["view"]):
        return False
    for step, following in zip(trace, trace[1:]):
        if step["action"]["type"] == "look":
            continue
        new_readings = visible_readings(following["view"])
        # The navigation adapter starts a new capture revision when input changes
        # the scene. Previously read text cannot reappear in that revision for free.
        if step["receipt"]["status"] == "applied" and new_readings:
            return False
        if new_readings - visible_readings(step["view"]):
            return False
    return True


def trial(adapter, method, profile):
    full = profile == "full-structured"
    result = run(adapter, BASELINE, full_view=full, policy=RecoveryPolicy(method))
    trace = result["trace"]
    inputs = adapter.history[1:]
    tabs = [record for record in inputs if record["requested"].get("chord") == "Tab"]
    focused_labels = [(focused_region(step["view"]) or {}).get("observed_text_chunks")
                      for step in trace if step["action"].get("chord") == "Enter"]
    checks = dict(native_input=bool(inputs) and all(native_delivery(record) for record in inputs),
                  input_method=all(record["operation"] == ("key" if method == "keyboard" else "click")
                                   for record in inputs),
                  observed_activation=focused_labels == ([["Recovery"], ["Review"], ["Undo"]]
                                                        if method == "keyboard" else []),
                  focus_return_after_close=result["evaluation"]["focus_returned"],
                  reading=result["metrics"]["looks"] == 0 if full else (
                      result["metrics"]["looks"] > 0 and passive_reading_check(trace)))
    return dict(checks=checks, evaluation=result["evaluation"], looks=result["metrics"]["looks"],
                actions=len(trace), tab_count=len(tabs)), trace


def decisive_step(trace, method, variant):
    for index, step in enumerate(trace, 1):
        if method == "keyboard":
            region = focused_region(step["view"])
            label = "Details" if variant == "detour" else "Review"
            if region and label in (region["observed_text_chunks"] or []):
                return index
        elif step["action"]["type"] == "pointer":
            ref = step["action"].get("perceived_ref")
            if any(region["ref"] == ref and "Undo" in (region["observed_text_chunks"] or [])
                   for region in step["view"]["observed_regions"]):
                return index
    return len(trace)


def outcome_description(row):
    verdict = "Recovered" if row["evaluation"]["verified_success"] else "Recovery unverified"
    return f"{verdict}, {row['tab_count']} forward Tabs, {row['looks']} paid looks"


def run_benchmark(decklab: Path, browser: Path | None, out: Path):
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    traces, measurements, qualification, trials, findings = {}, {}, {}, {}, []
    with SceneWorker("navigation_scene.cjs", module, browser) as worker:
        for variant in VARIANTS:
            traces[variant], measurements[variant], trials[variant] = {}, {}, {}
            adapter = NavigationScene(worker, variant, "keyboard")
            checks, trace = qualifier(adapter, variant)
            checks["context_disposed"] = worker.request("finish")["closed"]
            qualification[variant] = checks
            traces[variant]["qualification"] = trace
            measurements[variant]["qualification"] = adapter.history
            for method in ("keyboard", "pointer"):
                traces[variant][method], measurements[variant][method], trials[variant][method] = {}, {}, {}
                for profile in PROFILES:
                    adapter = NavigationScene(worker, variant, method)
                    row, trace = trial(adapter, method, profile)
                    qualification[variant][f"{method}_{profile}_disposed"] = worker.request("finish")["closed"]
                    traces[variant][method][profile] = trace
                    measurements[variant][method][profile] = adapter.history
                    trials[variant][method][profile] = row
    initial = [measurements[variant]["qualification"][0] for variant in VARIANTS]
    starts = [*initial, *(measurements[name][method][profile][0] for name in VARIANTS
                           for method in ("keyboard", "pointer") for profile in PROFILES)]
    same_start = all(record["scene"] == initial[0]["scene"]
                     and record["state"]["boxes"] == initial[0]["state"]["boxes"] for record in starts)
    expanded = [next((record for record in measurements[name]["qualification"]
                      if record["state"]["expanded"]), None) for name in VARIANTS]
    same_opened = all(expanded) and all(record["state"]["boxes"] == expanded[0]["state"]["boxes"]
                                        and record["scene"] == expanded[0]["scene"] for record in expanded)
    qualified = same_start and same_opened and all(all(checks.values()) for checks in qualification.values())
    reversal = {method: {profile: traces["original"][method][profile] == traces["restored"][method][profile]
                         and trials["original"][method][profile] == trials["restored"][method][profile]
                         for profile in PROFILES} for method in ("keyboard", "pointer")}
    expected_effects, comparisons = {}, []
    for method in ("keyboard", "pointer"):
        expected_effects[method] = {}
        for profile in PROFILES:
            baseline, changed, restored = (trials[name][method][profile] for name in VARIANTS)
            delta = changed["tab_count"] - baseline["tab_count"]
            extra_looks = changed["looks"] - baseline["looks"]
            matches = reversal[method][profile]
            recovered = baseline["evaluation"]["verified_success"], changed["evaluation"]["verified_success"]
            outcome_change = ("Recovery gained" if recovered[1] else "Recovery lost") if recovered[0] != recovered[1] else (
                "Recovery preserved" if recovered[0] else "Recovery unverified in both")
            comparisons.append(dict(condition=f"{method}, {profile}", original=outcome_description(baseline),
                                    changed=outcome_description(changed), restored=outcome_description(restored),
                                    effect=f"{outcome_change}, forward Tabs {delta:+d}, paid looks {extra_looks:+d}",
                                    reversal="Original trace and verdict restored" if matches else "Reversal unverified"))
            expected_effects[method][profile] = (delta == (1 if method == "keyboard" else 0)
                                                  and (method == "keyboard" or traces["original"][method][profile]
                                                       == traces["detour"][method][profile]))
            for variant, row in zip(VARIANTS, (baseline, changed, restored)):
                trial_trace = traces[variant][method][profile]
                outcome = "recovered" if row["evaluation"]["verified_success"] else "recovery unverified"
                explanation = outcome_description(row) + (". Focus returned to Review." if
                               row["evaluation"]["focus_returned"] else ". Focus return unverified.")
                findings.append(dict(condition=f"{variant}, {method}, {profile}", outcome=outcome,
                                     explanation=explanation, trace=[variant, method, profile],
                                     step=decisive_step(trial_trace, method, variant)))
    probe = traces["original"]["qualification"]
    rejection = next((i for i, step in enumerate(probe, 1) if step["receipt"]["status"] == "rejected"
                      and step["action"].get("chord") == "Enter"), None)
    if rejection and qualification["original"]["hidden_focus_activation_rejected"]:
        findings.append(dict(condition="Offscreen focus, original", outcome="Activation rejected",
                             explanation="Scrolling hid Review inside the disclosure. Enter never reached Chromium.",
                             trace=["original", "qualification"], step=rejection))
    passed = (all(all(row["checks"].values()) and row["evaluation"]["verified_success"]
                  for variant in trials.values() for method in variant.values() for row in method.values())
              and all(all(profiles.values()) for profiles in reversal.values())
              and all(all(profiles.values()) for profiles in expected_effects.values()))
    report = dict(scene_qualification=qualified, policy_checks_passed=passed, task=TASK,
                  browser_version=initial[0]["browser_version"], playwright_core=version,
                  same_starting_capture_and_boxes=same_start, same_expanded_capture_and_boxes=same_opened,
                  qualification=qualification, trials=trials, measured_detour=expected_effects,
                  reversal=reversal, findings=findings, comparisons=comparisons)
    for name, value in (("projected-traces", traces), ("private-measurements", measurements), ("summary", report)):
        (out / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return report
