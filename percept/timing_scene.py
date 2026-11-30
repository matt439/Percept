"""Measure reading and recovery on each side of a browser timer's expiry."""
from .benchmark import save
from .benchmark_io import SceneWorker, playwright_dependency
from .browser_adapter import BrowserAdapter
from .core import Box
from .cover_benchmark import acquired, same_point
from .demo import BASELINE, ScanPolicy, run
from .recovery_timing_plan import CLOCK_RULE, EXPIRY_MS, PRIORITY, SCHEDULES, VARIANTS


PROBE = {"x": 200, "y": 300}
ORIGINAL = ["Original item"]
EDITED = ["Original item", "Temporary edit"]
APPEARED = {"name": "appeared", "ms": 0}
EXPIRED = {"name": "expired", "ms": EXPIRY_MS}


def event_at_point(click, recipient, ms):
    events = click["after"]["clicks"]
    return (not click["before"]["clicks"] and len(events) == 1 and events[0]["trusted"] is True
            and events[0]["ms"] == ms and events[0]["recipient"] == recipient
            and same_point(click["requested"], events[0]))


def restored(original, clicks, final):
    return (original == ORIGINAL and len(clicks) == 1 and clicks[0]["before"]["items"] == EDITED
            and event_at_point(clicks[0], "recover", final["ms"])
            and clicks[0]["after"] == final and final["items"] == original)


class TimingScene(BrowserAdapter):
    def __init__(self, worker, original, observed, pointer_ms):
        self.worker = worker
        self.original = original
        self.scene = observed
        self.viewport = Box(0, 0, observed["width"], observed["height"])
        self.pointer_ms = pointer_ms
        self.revision = 0
        self.clicks = []

    @staticmethod
    def matches_target(chunk):
        return chunk == "Undo"

    def click(self, x, y):
        # Admission used the current projected ref. A timer may fire in transit
        # before the actual coordinate input; time passing is not a click effect.
        click = self.worker.request("click", ms=self.pointer_ms, x=x, y=y)
        scene = click.pop("capture")
        self.clicks.append(click)
        if self.scene != scene:
            self.revision += 1
            self.scene = scene
        return click["before"]["items"] != click["after"]["items"]

    def evaluate(self, report, proof=None):
        self.final = self.worker.request("evaluate")
        return {"claimed_complete": bool(report and report["report_status"] == "complete"),
                "verified_success": restored(self.original, self.clicks, self.final)}


def inspect_observation(observed, ms, variant):
    state = observed["state"]
    capture = observed["capture"]
    available = variant == "persistent" or ms < EXPIRY_MS
    controls = [control["label"] for control in capture["controls"] if not control["disabled"]]
    words = [w["text"] for row in capture["text"] for w in row["words"]]
    return (state["ms"] == ms and state["visible"] == available and state["items"] == EDITED
            and state["label"] == "Undo" and state["recipient"] == ("recover" if available else "main")
            and not state["clicks"] and state["events"] == ([APPEARED] if available else [APPEARED, EXPIRED])
            and controls == (["Undo"] if available else []) and words.count("Undo") == int(available))


def inspect_probe(variant, ms, click):
    available = variant == "persistent" or ms < EXPIRY_MS
    before, after = click["before"], click["after"]
    used = {"name": "used", "ms": ms}
    return (before["ms"] == after["ms"] == ms and before["items"] == EDITED and before["visible"] == available
            and click["requested"] == PROBE and event_at_point(click, "recover" if available else "main", ms)
            and before["events"] == ([APPEARED] if available else [APPEARED, EXPIRED])
            and after["events"] == ([APPEARED, used] if available else [APPEARED, EXPIRED])
            and after["items"] == (ORIGINAL if available else EDITED) and not after["visible"])


def inspect_trial(name, variant, result, scene):
    schedule = SCHEDULES[name]
    trace, final = result["trace"], scene.final
    read = next((i for i, step in enumerate(trace, 1) if "Undo" in acquired([step])), None)
    pointers = [(i, step) for i, step in enumerate(trace, 1) if step["action"]["type"] == "pointer"]
    looks = [step for step in trace if step["action"]["type"] == "look"]
    scheduled_read = variant == "persistent" or schedule["look_ms"] < EXPIRY_MS
    scheduled_recovery = variant == "persistent" or schedule["pointer_ms"] < EXPIRY_MS
    evaluation = result["evaluation"]
    now = schedule["pointer_ms"] if pointers else schedule["look_ms"]
    expected_receipt = "applied" if scheduled_recovery else "no_effect"
    final_event = {"name": "used", "ms": now} if scheduled_recovery else EXPIRED
    checks = {
        "charged_reading": (len(looks) == result["metrics"]["looks"] == 1
                            and looks[0] == trace[0] and looks[0]["receipt"]["status"] == "applied"
                            and not acquired(trace[:1]) and (read == 2 if scheduled_read else read is None)
                            and result["metrics"]["looks_before_target_read"] == (1 if scheduled_read else None)),
        "dispatch": (len(scene.clicks) == len(pointers) == int(scheduled_read)
                     and all(step["action"]["point_css_px"] == click["requested"]
                             and click["before"]["ms"] == now
                             and event_at_point(click, "recover" if scheduled_recovery else "main", now)
                             and step["receipt"]["status"] == expected_receipt
                             for (_, step), click in zip(pointers, scene.clicks))),
        "clock_and_state": (final["ms"] == now and final["events"] == [APPEARED, final_event]
                            and final["items"] == (ORIGINAL if scheduled_recovery else EDITED)
                            and not final["visible"]),
        "independent_verdict": (evaluation["verified_success"] == scheduled_recovery
                                and trace[-1]["action"]["type"] == "stop"
                                and trace[-1]["receipt"]["status"] == "applied"),
    }
    return dict(schedule=name, variant=variant, trace_path=[name, variant], first_read_step=read,
                looks_to_first_read=result["metrics"]["looks_before_target_read"],
                pointer_step=pointers[0][0] if pointers else None,
                pointer_receipt=pointers[0][1]["receipt"]["status"] if pointers else None,
                verified_recovery=evaluation["verified_success"], checks=checks)


def finding(row, trace):
    schedule = SCHEDULES[row["schedule"]]
    if row["first_read_step"]:
        explanation = (f"The paid look at {schedule['look_ms']} ms exposed Undo. The coordinate click "
                       f"at {schedule['pointer_ms']} ms received {row['pointer_receipt']}.")
    else:
        explanation = (f"The first paid look at {schedule['look_ms']} ms found no Undo. "
                       "The policy finished without clicking.")
    return dict(condition=f"{row['schedule']} / {row['variant']}",
                outcome="Original item list restored" if row["verified_recovery"] else "Temporary edit remained",
                explanation=explanation, trace=row["trace_path"], step=row["pointer_step"] or len(trace))


def run_scene(decklab, browser, out):
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    save(out / "schedule.json", dict(clock=CLOCK_RULE, priority=PRIORITY, expiry_ms=EXPIRY_MS, schedules=SCHEDULES,
                                     policy="Reference reader, one paid look at the starting fixation, then click observed Undo."))
    raw, probes, traces, trials, findings, checks = {}, {}, {}, [], [], {}
    baseline = None
    with SceneWorker("timing_scene.cjs", module, browser) as worker:
        def start(variant):
            nonlocal baseline
            opened = worker.request("start", variant=variant, expiry_ms=EXPIRY_MS)
            if baseline is None:
                baseline = opened
            return opened

        for variant in VARIANTS:
            probes[variant] = []
            for ms in (EXPIRY_MS - 1, EXPIRY_MS, EXPIRY_MS + 1):
                opened = start(variant)
                click = worker.request("click", ms=ms, **PROBE)
                cleanup = worker.request("dispose")
                probes[variant].append(dict(ms=ms, start=opened, click=click, cleanup=cleanup))
                checks[f"probe_{variant}_{ms}"] = (
                    opened == baseline and inspect_probe(variant, ms, click) and cleanup == {"contexts_remaining": 0})

        for name, schedule in SCHEDULES.items():
            raw[name], traces[name] = {}, {}
            for variant in VARIANTS:
                opened = start(variant)
                observed = worker.request("observe", ms=schedule["look_ms"])
                scene = TimingScene(worker, opened["original"], observed["capture"], schedule["pointer_ms"])
                result = run(scene, BASELINE, policy=ScanPolicy(["Undo"], "", ""), max_looks=1)
                cleanup = worker.request("dispose")
                checks[f"fixture_{name}_{variant}"] = (
                    opened == baseline and inspect_observation(observed, schedule["look_ms"], variant)
                    and cleanup == {"contexts_remaining": 0})
                raw[name][variant] = dict(start=opened, observed=observed, clicks=scene.clicks,
                                          final=scene.final, cleanup=cleanup)
                trace = traces[name][variant] = result["trace"]
                row = inspect_trial(name, variant, result, scene)
                trials.append(row)
                findings.append(finding(row, trace))

    checks["initial_scene"] = (baseline["original"] == ORIGINAL and inspect_observation(baseline, 0, "timed")
                               and [baseline["capture"][k] for k in ("width", "height", "dpr")] == [400, 600, 2])
    checks["unchanged_repeat"] = raw["delayed"] == raw["delayed-repeat"]
    repeat = traces["delayed"] == traces["delayed-repeat"]
    report = dict(browser_version=baseline["browser_version"], playwright_core=version, trials=trials, findings=findings,
                  checks=checks, scene_qualification=all(checks.values()), repeat_projected_trace=repeat,
                  policy_checks_passed=repeat and all(all(row["checks"].values()) for row in trials))
    save(out / "private-measurements.json", {"probes": probes, "trials": raw})
    save(out / "projected-traces.json", traces)
    save(out / "summary.json", report)
    return report
