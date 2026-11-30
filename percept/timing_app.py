"""Measure the lifetime of native Restore in the disposable AuraDream lightbox."""
import json
from math import floor
from pathlib import Path

from .auradream import PIN, SUITE, argument_parser, run_episode
from .auradream_tasks import gallery_evidence
from .benchmark import save
from .recovery_timing_plan import APP_SCHEDULES, CLOCK_RULE, EXPIRY_MS, SCHEDULES, VARIANTS
from .step_evidence import _accepted


def _read(path):
    return json.loads(path.read_bytes())


def _clock_checks(timing, schedule, variant, placement):
    config = dict(variant=variant, schedule=schedule, expiry_ms=EXPIRY_MS, **SCHEDULES[schedule])
    phases, events = timing["phases"], timing["events"]
    look, pointer = config["look_ms"], config["pointer_ms"]
    input_events = [e for e in events if e["kind"] == "input"]
    expired = variant == "timed" and look >= EXPIRY_MS
    expected_events = ["appeared"] + (["expired"] if expired else []) + ["input"] * len(input_events)
    expected_phases = [("observation", look)] + [("pointer", pointer)] * len(input_events)
    return {
        "schedule": timing["config"] == config,
        "dispatch_times": [(p["operation"], p["at_ms"]) for p in phases] == expected_phases,
        "lifecycle": [e["kind"] for e in events] == expected_events and len(input_events) <= 1,
        "native_visible_at_zero": bool(events) and events[0]["at_ms"] == 0
                                  and events[0]["visible"] is True and events[0]["actionable"] is True,
        "expiry_observed": all(e["at_ms"] == EXPIRY_MS and e["visible"] is False and e["actionable"] is False
                               for e in events if e["kind"] == "expired"),
        "observation_state": all(p["visible"] is (not expired) and p["actionable"] is (not expired) for p in phases),
        "native_control_held_fixed": all(p["bounds"] == placement and p["label"] == "↶ Restore"
                                         for p in [*events, *phases]),
        "clock_stopped": timing["final"]["at_ms"] == (pointer if input_events else look),
        "effect_removed": timing["removed"] is True,
    }


def _classify(directory, schedule, variant):
    launch = _read(directory / "run.json")
    case = _read(directory / SUITE / "summary.json")
    trace = _read(directory / SUITE / "policy-trace.json")
    start = _read(directory / SUITE / "suite-start.json")
    timing = case["recovery_timing"]
    checks = _clock_checks(timing, schedule, variant, case["treatment"]["before"])
    cleanup = timing["cleanup"]
    checks["inline_treatment_removed"] = cleanup["original"] == cleanup["restored"]
    if any(e["kind"] == "expired" for e in timing["events"]):
        checks["control_reappeared_after_removal"] = (cleanup["control"]["visible"] is True
                                                      and cleanup["control"]["actionable"] is True
                                                      and cleanup["control"]["bounds"] == case["treatment"]["before"])
    original, binned = timing["original"], timing["start"]
    checks.update(
        source=launch["source"]["pinned_archive_commit"] == PIN and launch["source_changed_during_run"] is False,
        cleanup=all(launch["cleanup"].values()) and all(case["cleanup"].values()),
        native=case["treatment"]["qualified"] and case["treatment"]["center_receives_input"]
               and case["treatment"]["before"] == case["treatment"]["after"],
        fixture=launch["completed"] and case["completed"] and case["milestones"]["isolated_start_verified"]
                and case["task"] == "gallery-restore" and case["layout"] == "native",
        matched_start=original["bin"] == [] and [r["seed"] for r in original["active"]] == [1, 2]
                      and binned["active"] == original["active"][:1] and binned["bin"] == original["active"][1:],
        isolated=not case["unexpected_write_requests"] and not timing["final_jobs"],
        rendering=case["rendering"]["qualified"] and case["rendering"]["name"] == "default"
                  and case["rendering"]["actual"]["viewport"] == {"width": 960, "height": 720, "dpr": 1},
    )
    result = gallery_evidence(trace, trace["evaluation"], case)
    first, looks = result["first_read_step"], result["first_read_looks"]
    restored = timing["final_inventory"] == original
    pointer = next(iter(result["milestones"][1]["steps"]), None)
    inputs = [e for e in timing["events"] if e["kind"] == "input"]
    steps = trace["trace"]
    projected_clicks = [i for i, step in enumerate(steps, 1) if step["action"]["type"] == "pointer"]
    paid = sum(_accepted(step, "look") for step in steps)
    empty_view = not any(r["observed_text_chunks"] for r in steps[0]["view"]["observed_regions"])
    click_ok = not inputs and not projected_clicks and pointer is None
    if len(inputs) == 1 and projected_clicks == [pointer]:
        event = inputs[0]
        point = steps[pointer - 1]["action"]["point_css_px"]
        click_ok = (event["trusted"] and event["at_ms"] == SCHEDULES[schedule]["pointer_ms"]
                    and all(event[k] == floor(point[k]) for k in ("x", "y")))
    policy_checks = dict(
        evidence=case["policy"]["evaluation"] == trace["evaluation"]
                 and case["policy"]["metrics"] == trace["metrics"],
        ordinary_input=click_ok,
        acquisition=empty_view and paid == trace["metrics"]["looks"] and (first is None or looks > 0)
                    and trace["metrics"]["errors"] == 0 and _accepted(steps[-1], "stop"),
        independent_state=trace["evaluation"]["verified_success"] is restored
                          and trace["evaluation"]["image_restored"] is restored and restored == bool(inputs)
                          and (restored or timing["final_inventory"] == binned),
    )
    path = [schedule, variant]
    trial = dict(schedule=schedule, variant=variant, first_read_step=first, looks_to_first_read=looks,
                 pointer_step=pointer, verified_recovery=restored, trace_path=path, looks=paid)
    outcome = "Requested image returned" if restored else "Requested image remained binned"
    look_ms = SCHEDULES[schedule]["look_ms"]
    if first is not None:
        reason = f"The reference search read the native Restore button after {looks} paid looks at {look_ms} ms."
    else:
        expired = any(e["kind"] == "expired" for e in timing["events"])
        status = f"The native cue expired at {EXPIRY_MS} ms." if expired else "The cue remained actionable."
        reason = f"{status} The reference search made {paid} paid looks at {look_ms} ms without reading Restore."
    if pointer is not None:
        reason += (f" Its click at {SCHEDULES[schedule]['pointer_ms']} ms reached Restore and the original"
                   " gallery membership returned.")
    else:
        reason += " The bin membership stayed unchanged."
    finding = dict(condition=f"{schedule} / {variant} / reference", outcome=outcome, explanation=reason,
                   trace=path, step=pointer or first or len(steps))
    # Compare the whole pre-policy capture and the same independently measured app state across arms.
    common = dict(start=start, original=original, binned=binned, baseline=case["treatment"],
                  rendering=case["rendering"], fixture=case["fixture"], source=launch["source"],
                  toolchain=launch["toolchain"], browser=case["browser_version"],
                  budgets=steps[0]["view"]["budgets"], profile=trace["profile"], strategy=case["policy"]["scan_strategy"])
    return trial, finding, steps, checks, policy_checks, common


def run_app(auradream: Path, fixture_python: Path, playwright: Path, browser: Path | None, out: Path):
    out.mkdir(parents=True, exist_ok=False)
    trials, findings, proof, traces = [], [], {}, {}
    baseline = None
    for schedule in APP_SCHEDULES:
        proof[schedule], traces[schedule] = {}, {}
        for variant in VARIANTS:
            directory = out / f"{schedule}-{variant}"
            argv = ["--auradream", str(auradream), "--fixture-python", str(fixture_python),
                    "--playwright", str(playwright), "--output", str(directory), "--task", "gallery-restore",
                    "--layout", "native", "--policy", "reference", "--recovery-lifetime", variant,
                    "--timing-schedule", schedule]
            if browser:
                argv.extend(["--browser", str(browser)])
            if run_episode(argument_parser().parse_args(argv)) != 0:
                raise RuntimeError(f"AuraDream timing fixture did not finish: {directory}")
            trial, finding, trace, checks, policy_checks, common = _classify(directory, schedule, variant)
            if baseline is None:
                baseline = common
            checks["common_inputs"] = common == baseline
            trials.append(trial)
            findings.append(finding)
            traces[schedule][variant] = trace
            proof[schedule][variant] = dict(fixture=checks, policy=policy_checks, run=directory.name)
    rows = [result for pair in proof.values() for result in pair.values()]
    summary = dict(scene_qualification=all(all(r["fixture"].values()) for r in rows),
                   policy_checks_passed=all(all(r["policy"].values()) for r in rows), browser_version=baseline["browser"],
                   settings=dict(clock=CLOCK_RULE, source_pin=PIN, profile="reference", strategy="coverage",
                                 start="Lightbox on the binned seed-2 image", cue="Native Restore button"),
                   qualification=proof, findings=findings, trials=trials)
    save(out / "private-measurements.json", {schedule: {
        variant: _read(out / records["run"] / SUITE / "summary.json")["recovery_timing"]
        for variant, records in pair.items()} for schedule, pair in proof.items()})
    save(out / "projected-traces.json", traces)
    save(out / "summary.json", summary)
    return summary
