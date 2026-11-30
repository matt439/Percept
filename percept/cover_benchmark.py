"""Measure an opaque sticky strip over an ordinary pointer recovery control."""
import json

from .benchmark_io import SceneWorker, playwright_dependency
from .browser_policy import LiveBrowser
from .core import Box
from .demo import BASELINE, NARROW, ScanPolicy, run


PROFILES = {"reference": (BASELINE, False), "narrow": (NARROW, False), "full-structured": (BASELINE, True)}
LOOKS = ((200, 300), (176, 300))
PROBE = {"x": 200, "y": 300}
COVER_SETTINGS = {
    "task": "Find Undo and restore the original item list.",
    "input": "pointer",
    "seed": 0,
    "viewport_css_px": [400, 600],
    "initial_fixation_css_px": [200, 300],
    "constrained_look_points_css_px": LOOKS,
    "independent_probe_css_px": PROBE,
    "profiles": PROFILES,
    "budgets": "Unmodified named persona presets; at most two prescribed looks and one pointer attempt.",
    "policy": "Click the center of a currently permitted region when one of its visible words is Undo.",
    "development": ["intact", "covered", "restored"],
    "held_back": ["intact", "offset-cover", "offset-restored"],
    "prediction": {
        "covered": "The strip hides change and intercepts the button center. Undo is visible without a button ref.",
        "offset-cover": "The offset hides the end of change. Undo remains actionable and recovery should succeed.",
    },
}


class RecoveryPolicy(ScanPolicy):
    def __init__(self):
        super().__init__(["Undo"], "", "")
        self.points = iter(LOOKS)
        self.attempted = False

    def matches_button(self, label, goal):
        return goal in label.split()

    def choose_look(self, view, goal, local, cues, grid):
        return next(self.points, None)

    def next(self, view):
        if self.attempted and self.stage == 0:
            return self._action(view, "stop", report_status="confused", summary="The click did not change the view.",
                                answer_items=[], evidence=[])
        return super().next(view)

    def accept(self, action, receipt):
        self.attempted |= action["type"] == "pointer"
        super().accept(action, receipt)


def same_point(left, right):
    # DOM click client coordinates are integer CSS pixels.
    return all(int(left[k]) == right[k] for k in ("x", "y"))


def dispatched(click, recipient):
    events = click["events"]
    return (len(events) == 1 and events[0]["trusted"] and events[0]["recipient"] == recipient
            and same_point(click["requested"], events[0]))


class CoverScene(LiveBrowser):
    def __init__(self, worker, record):
        self.worker = worker
        self.initial = record
        self.scene = record["capture"]
        self.viewport = Box(0, 0, self.scene["width"], self.scene["height"])
        self.revision = 0
        self.clicks = []

    @staticmethod
    def matches_target(chunk):
        return "Undo" in chunk.split()

    def click(self, x, y):
        click = self.worker.request("click", x=x, y=y)
        scene = click.pop("capture")
        self.clicks.append(click)
        changed = scene != self.scene
        if changed:
            self.revision += 1
            self.scene = scene
        return changed

    def evaluate(self, report, proof=None):
        state = self.worker.request("evaluate")
        restored = (self.initial["current"] != self.initial["original"]
                    and state["current"] == state["original"] == self.initial["original"])
        observed_click = len(self.clicks) == 1 and dispatched(self.clicks[0], "recover")
        claimed = bool(report and report["report_status"] == "complete")
        self.final_state = state
        return {"claimed_complete": claimed, "recovery_click": observed_click, "restored": restored,
                "verified_success": observed_click and restored}


def coverage(geometry):
    """Fraction occluded for this benchmark's opaque axis-aligned rectangles."""
    strip = Box(**geometry["strip"])

    def overlap(rect):
        box = Box(**rect)
        covered = box.intersection(strip)
        return (covered.width * covered.height / (box.width * box.height)
                if geometry["strip_visible"] and box.width and box.height else 0)

    return {"button": overlap(geometry["button"]),
            "words": {word["text"]: overlap(word["bounds"]) for word in geometry["words"]}}


def measured_capture(geometry, capture):
    overlaps = coverage(geometry)["words"]
    button = Box(**geometry["button"])
    expected = [(word["text"], word["bounds"], index) for index, word in enumerate(geometry["words"])
                if overlaps[word["text"]] == 0]
    observed = [(word["text"], word["box"], word.get("source_index"))
                for row in capture["text"] for word in row["words"] if button.fits(Box(**word["box"]))]
    controls = [control["bounds"] for control in capture["controls"]]
    return (expected == observed and
            controls == ([geometry["button"]] if geometry["hit_at_probe"] == "recover" else []))


def qualify(variant, start, probe):
    g = start["geometry"]
    scrolled, before = start["before_removal"], start["before_scroll"]
    overlap = coverage(g)
    words = overlap["words"]
    covered = variant in ("covered", "offset-cover")
    offset = variant.startswith("offset-")
    hit = "strip" if variant == "covered" else "recover"
    # Check the real treatment even in the reversal trial, before removing it.
    planted = coverage(scrolled)
    checks = {
        "viewport": (start["capture"]["width"], start["capture"]["height"], start["capture"]["dpr"]) == (400, 600, 2),
        "temporary_state": start["original"] == ["Original item"] and start["current"] == ["Original item", "Temporary edit"],
        "range_and_control_capture": measured_capture(g, start["capture"]),
        "opaque_sticky_strip": g["sticky_position"] == "sticky" and g["strip_background"] == "rgb(69, 69, 69)",
        "sticky_during_scroll": (before["scroll_y"] == 0 and scrolled["scroll_y"] == 40
                                and before["strip"] == scrolled["strip"]
                                and before["button"]["y"] - scrolled["button"]["y"] == 40),
        "initial_treatment": (scrolled["strip_visible"] == (variant != "intact")
                              and (planted["words"] == {"Undo": 0, "change": 0} if variant == "intact" else
                                   planted["words"]["Undo"] == 0 and
                                   (0 < planted["words"]["change"] < 1 if offset else planted["words"]["change"] == 1))),
        "measured_coverage": (g["strip_visible"] == covered and words["Undo"] == 0 and
                              (0 < words["change"] < 1 if variant == "offset-cover" else
                               words["change"] == int(covered))
                              and (0 < overlap["button"] < 1 if covered else overlap["button"] == 0)),
        "point_hit": g["hit_at_probe"] == hit and probe["requested"] == PROBE and dispatched(probe, hit),
        "probe_recovery": (probe["before"] == start["current"] and
                           probe["after"] == (start["original"] if hit == "recover" else start["current"])),
    }
    return checks


def acquired(trace):
    return {word for step in trace for region in step["view"]["observed_regions"]
            for chunk in region["observed_text_chunks"] or () for word in chunk.split()}


def inspect_trial(variant, result, scene, trace):
    metrics = result["metrics"]
    words = acquired(trace)
    clicks = [step for step in trace if step["action"]["type"] == "pointer"]
    looks = [step for step in trace if step["action"]["type"] == "look"]
    changed = variant in ("covered", "offset-cover")
    full = result["full_view"]
    expected_success = variant != "covered"
    checked_pointer = (len(clicks) == len(scene.clicks) and
                       all(step["action"]["point_css_px"] == click["requested"]
                           and len(click["events"]) == 1 and same_point(click["requested"], click["events"][0])
                           for step, click in zip(clicks, scene.clicks)))
    checks = {
        "look_budget": metrics["looks"] == len(looks) and len(looks) <= len(LOOKS)
                       and all(step["receipt"]["status"] == "applied" for step in looks),
        "initial_acquisition": full or not acquired(trace[:1]),
        "projection": ("Undo" in words and ("change" in words) == (not changed and result["profile"] != NARROW)),
        "clicked_requested_point": checked_pointer,
        "verified_outcome": result["evaluation"]["verified_success"] == expected_success,
        "action_receipts": (len(clicks) == int(expected_success)
                            and all(step["receipt"]["status"] == "applied" for step in clicks)),
    }
    return dict(looks=metrics["looks"], looks_to_first_undo=metrics["looks_before_target_read"],
                read_undo="Undo" in words, read_change="change" in words, pointer_attempts=len(clicks),
                pointer_receipts=[s["receipt"]["status"] for s in clicks], evaluation=result["evaluation"], checks=checks)


def finding(variant, mode, trial, trace, qualification):
    success = trial["evaluation"]["verified_success"]
    outcome = "Restored original item list" if success else "Original item list unrecovered"
    step = next((i for i, s in enumerate(trace, 1) if s["action"]["type"] == "pointer"), len(trace))
    if trial["pointer_attempts"]:
        effect = f"The policy requested a click and received {trial['pointer_receipts'][0]}."
    else:
        effect = "The policy finished without requesting a click."
    fragment = ("both label words" if trial["read_undo"] and trial["read_change"]
                else "Undo only" if trial["read_undo"] else "change only" if trial["read_change"] else "neither label word")
    measured = qualification["coverage"]
    explanation = (f"The policy read {fragment} across {trial['looks']} charged looks. {effect} "
                   f"The strip covered {measured['button']:.0%} of the control. "
                   f"The independent center click reached the {qualification['probe_recipient']}.")
    return dict(condition=f"Sticky cover / {variant} / {mode}", outcome=outcome,
                explanation=explanation, trace=[variant, mode], step=step)


def cover_comparisons(variants, trials, qualification, reversal):
    def result(row):
        words = " ".join(word for word in ("Undo", "change") if row["read_" + word.lower()]) or "neither word"
        state = "restored" if row["evaluation"]["verified_success"] else "unrecovered"
        return f"Read {words}; {state}"

    original, changed, restored = variants
    qualified = all(all(q["checks"].values()) for q in qualification.values())
    rows = []
    for mode in PROFILES:
        base, treatment, reverse = (trials[v][mode] for v in variants)
        policy_ok = all(all(row["checks"].values()) for row in (base, treatment, reverse))
        if not qualified or not policy_ok:
            effect = "Inconclusive. Inspect failed fixture or policy checks."
        else:
            read_diff = (base["read_undo"], base["read_change"]) != (treatment["read_undo"], treatment["read_change"])
            recovered = treatment["evaluation"]["verified_success"]
            if base["evaluation"]["verified_success"] != recovered:
                effect = "Detected a recovery " + ("gain." if recovered else "loss.")
                effect += " The acquired words changed." if read_diff else " The acquired words stayed the same."
            elif read_diff:
                effect = "Detected a change in readable words. The verified recovery outcome stayed the same."
            else:
                effect = "The policy missed the measured cover. Its acquired words and recovery outcome stayed the same."
        rows.append(dict(condition=f"Sticky cover / {changed} / {mode}", original=result(base),
                         changed=result(treatment), restored=result(reverse), effect=effect,
                         reversal=("Original trace and evaluator outcome returned." if reversal[mode] and qualified
                                   and policy_ok else "Reversal unverified.")))
    return rows


def run_benchmark(decklab, browser, out, *, held_back=False):
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    variants = COVER_SETTINGS["held_back" if held_back else "development"]
    measurements, traces, qualification, trials, findings = {}, {}, {}, {}, []
    with SceneWorker("cover_scene.cjs", module, browser) as worker:
        for variant in variants:
            start = worker.request("start", variant=variant)
            probe = worker.request("click", **PROBE)
            worker.request("dispose")
            checks = qualify(variant, start, probe)
            measure = dict(checks=checks, coverage=coverage(start["geometry"]),
                           probe_recipient=probe["events"][0]["recipient"] if probe["events"] else "unknown")
            qualification[variant] = measure
            measurements[variant] = dict(start=start, probe=probe, trials={})
            traces[variant], trials[variant] = {}, {}
            for mode, (profile, full) in PROFILES.items():
                fresh = worker.request("start", variant=variant)
                checks[f"{mode}_matched_start"] = fresh == start
                scene = CoverScene(worker, fresh)
                result = run(scene, profile, policy=RecoveryPolicy(), full_view=full)
                trace = result["trace"]
                trial = inspect_trial(variant, result, scene, trace)
                measurements[variant]["trials"][mode] = dict(clicks=scene.clicks, state=scene.final_state)
                traces[variant][mode], trials[variant][mode] = trace, trial
                findings.append(finding(variant, mode, trial, trace, measure))
                worker.request("dispose")
    original, changed, restored = variants
    base = measurements[original]["start"]
    for variant in (changed, restored):
        g = measurements[variant]["start"]["geometry"]
        qualification[variant]["checks"]["unchanged_label_geometry"] = (
            (g["button"], g["words"]) == (base["geometry"]["button"], base["geometry"]["words"]))
    qualification[restored]["checks"]["restored_original_capture"] = (
        base["capture"] == measurements[restored]["start"]["capture"])
    reversal = {mode: traces[original][mode] == traces[restored][mode] and
                trials[original][mode]["evaluation"] == trials[restored][mode]["evaluation"] for mode in PROFILES}
    report = dict(browser_version=base["browser_version"], playwright_core=version,
                  scene_qualification=all(all(q["checks"].values()) for q in qualification.values()),
                  policy_checks_passed=all(all(t["checks"].values()) for rows in trials.values() for t in rows.values())
                  and all(reversal.values()), qualification=qualification, settings=COVER_SETTINGS,
                  trials=trials, reversal=reversal, findings=findings,
                  comparisons=cover_comparisons(variants, trials, qualification, reversal))
    for name, data in (("summary", report), ("projected-traces", traces), ("private-measurements", measurements)):
        (out / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return report
