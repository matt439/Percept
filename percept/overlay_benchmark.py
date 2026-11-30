"""Qualify an overlay's visual cover independently of pointer interception."""
from .benchmark import save
from .benchmark_io import SceneWorker, playwright_dependency
from .core import Box
from .cover_benchmark import (
    LOOKS, PROBE, PROFILES, CoverScene, RecoveryPolicy, acquired, coverage, dispatched,
)
from .demo import run


# Freeze both placements, including the held-back predictions, before opening the browser.
VARIANTS = ("intact", "opaque-block", "opaque-pass", "transparent-block", "transparent-pass", "restored")
READ_ONLY_CAPTURE = {"no_clicks": True, "no_attribute_changes": True, "native_routing_preserved": True}
OVERLAY_SETTINGS = {
    "task": "Find Undo and restore the original item list.",
    "variants": VARIANTS,
    "viewport_css_px": [400, 600],
    "seed": 0,
    "profiles": PROFILES,
    "constrained_look_points_css_px": LOOKS,
    "independent_probe_css_px": PROBE,
    "button_css_px": {"x": 128, "y": 276, "width": 144, "height": 48},
    "strip_left_css_px": {"center": 128, "offset": 240},
    "priority": "Restore the item through the observed Undo control.",
    "prediction": {
        "center": "Opacity removes the label. Interception blocks activation even through a transparent overlay.",
        "offset": "Moving the strip right reveals Undo and clears the click. Opaque paint still clips change.",
    },
}


def expected_probe(position, variant):
    return "strip" if position == "center" and variant.endswith("-block") else "recover"


def captured_label(start):
    geometry = start["geometry"]
    button = Box(**geometry["button"])
    intersection = coverage(geometry)
    opaque = geometry["strip_visible"] and geometry["opacity"] == 1
    expected = [(index, word["text"], word["bounds"]) for index, word in enumerate(geometry["words"])
                if not opaque or intersection["words"][word["text"]] == 0]
    actual = [(word.get("source_index"), word["text"], word["box"])
              for row in start["capture"]["text"] for word in row["words"] if button.fits(Box(**word["box"]))]
    control = [] if opaque and intersection["button"] == 1 else [geometry["button"]]
    return actual == expected and [c["bounds"] for c in start["capture"]["controls"] if not c["disabled"]] == control


def qualify(position, variant, start, probe):
    g = start["geometry"]
    active = variant not in ("intact", "restored")
    # Reversals must have actually planted the opaque intercepting layer at this offset.
    planted = start["before_removal"]
    strip = dict(OVERLAY_SETTINGS["button_css_px"], x=OVERLAY_SETTINGS["strip_left_css_px"][position])
    initial = variant != "intact"
    overlap = coverage(planted)["words"]
    recipient = expected_probe(position, variant)
    if not initial:
        intersection_matches = overlap == {"Undo": 0, "change": 0}
    elif position == "center":
        intersection_matches = overlap == {"Undo": 1, "change": 1}
    else:
        intersection_matches = overlap["Undo"] == 0 and 0 < overlap["change"] < 1
    return {
        "viewport": [start["capture"][k] for k in ("width", "height", "dpr")] == [400, 600, 2],
        "starting_state": start["original"] == ["Original item"]
                          and start["current"] == ["Original item", "Temporary edit"],
        "button_bounds_and_words": (g["button"] == OVERLAY_SETTINGS["button_css_px"]
                                    and [w["text"] for w in g["words"]] == ["Undo", "change"]),
        "strip_position": g["strip"] == planted["strip"] == strip,
        "intersection_before_removal": intersection_matches,
        "solid_foreground": all(rect["strip_position"] == "fixed" and rect["strip_z_index"] == "1"
                                and rect["strip_background"] == "rgb(69, 69, 69)"
                                and rect["strip_background_image"] == "none" for rect in (g, planted)),
        "planted_style": (planted["strip_visible"] == initial
                          and (not initial or planted["opacity"] == int(not variant.startswith("transparent")))
                          and (not initial or planted["pointer_events"] == ("none" if variant.endswith("-pass") else "auto"))),
        "final_style": (g["strip_visible"] == active and (not active or g == planted)
                        and (variant != "restored" or planted["hit_at_probe"] == expected_probe(position, "opaque-block"))),
        "independent_capture": captured_label(start),
        "capture_preserves_fixture": start.get("capture_checks") == probe.get("capture_checks") == READ_ONLY_CAPTURE,
        "hit_test_and_event": (g["hit_at_probe"] == recipient and probe["requested"] == PROBE
                               and dispatched(probe, recipient)),
        "probe_state": (probe["before"] == start["current"]
                        and probe["after"] == (start["original"] if recipient == "recover" else start["current"])),
    }


def inspect_policy(position, variant, mode, result, scene):
    trace, evaluation = result["trace"], result["evaluation"]
    label = {"Undo", "change"} & acquired(trace)
    opaque = variant.startswith("opaque")
    expect_undo = not (opaque and position == "center")
    expect_change = not opaque and mode != "narrow"
    expected_words = {word for word, read in (("Undo", expect_undo), ("change", expect_change)) if read}
    recipient = expected_probe(position, variant)
    expect_success = expect_undo and recipient == "recover"
    clicks = [(i, step) for i, step in enumerate(trace, 1) if step["action"]["type"] == "pointer"]
    look_count = result["metrics"]["looks"]
    reading = next((i for i, step in enumerate(trace, 1) if "Undo" in acquired([step])), None)
    pointer_step = clicks[0][0] if clicks else None
    receipt = clicks[0][1]["receipt"]["status"] if clicks else None
    recipients = [event["recipient"] for click in scene.clicks for event in click["events"]]
    looks = [s for s in trace if s["action"]["type"] == "look"]
    return {
        "label_words_read": [word for word in ("Undo", "change") if word in label],
        "first_undo_step": reading, "pointer_step": pointer_step, "pointer_attempts": len(clicks),
        "pointer_receipt": receipt, "pointer_recipients": recipients,
        "looks": look_count, "looks_to_first_undo": result["metrics"]["looks_before_target_read"],
        "evaluation": evaluation,
        "checks": {
            "paid_looks": look_count == len(looks) <= len(LOOKS) and all(s["receipt"]["status"] == "applied" for s in looks)
                          and (mode == "full-structured" or not acquired(trace[:1])),
            "readable_words": label == expected_words,
            "activation": len(clicks) == len(scene.clicks) == int(expect_undo)
                          and all(step["action"]["point_css_px"] == click["requested"] and dispatched(click, recipient)
                                  for (_, step), click in zip(clicks, scene.clicks)),
            "receipt": receipt == ("applied" if expect_success else "no_effect" if expect_undo else None),
            "independent_recovery": (evaluation["verified_success"] == expect_success
                                     and evaluation["restored"] == expect_success
                                     and scene.final_state["current"] == (
                                         scene.initial["original"] if expect_success else scene.initial["current"])),
        },
    }


def finding(position, variant, mode, trial, trace, q):
    read = " ".join(trial["label_words_read"]) or "neither label word"
    activation = (f"Its click reached {', '.join(trial['pointer_recipients']) or 'no witnessed recipient'} "
                  f"and received {trial['pointer_receipt']}." if trial["pointer_step"]
                  else "It finished without attempting activation.")
    effect = "restored the item" if q["probe_restored"] else "left the temporary edit in place"
    reason = (f"The policy read {read} across {trial['looks']} charged looks. {activation} "
              f"The independent coordinate click reached {q['probe_recipient']} and {effect}.")
    return dict(condition=f"{position} / {variant} / {mode}",
                outcome="Restored original item list" if trial["evaluation"]["verified_success"] else "Item list unrecovered",
                explanation=reason, trace=[variant, mode], step=trial["pointer_step"] or len(trace))


def decision(position, trials, reversal, qualified):
    mode = "reference"
    def description(variant):
        row = trials[variant][mode]
        words = " ".join(row["label_words_read"]) or "neither label word"
        return f"Read {words}, " + ("restored item" if row["evaluation"]["verified_success"] else "item unrecovered")

    if not qualified:
        effect = "Inconclusive. Inspect the fixture and evidence checks."
    elif position == "center":
        effect = ("Use pointer pass-through on a transparent banner over Undo. Move an opaque banner clear of Undo. "
                  "Changing only its pointer handling allowed the probe to restore the item but left Undo unread.")
    else:
        effect = ("At this offset Undo and the click point are clear, so the opaque banner can intercept input "
                  "and still preserve recovery. Move it clear of the second word if reading the whole label matters.")
    return dict(condition=f"{position} / reference / opaque-block", original=description("intact"),
                changed=description("opaque-block"), restored=description("restored"), effect=effect,
                reversal="Original projected trace and outcome returned." if reversal[mode] else "Reversal unverified.")


def run_benchmark(decklab, browser, out, *, held_back=False):
    position = "offset" if held_back else "center"
    module, version = playwright_dependency(decklab)
    out.mkdir(parents=True, exist_ok=False)
    reports, raw, traces, trials, findings = {}, {}, {}, {}, []
    with SceneWorker("overlay_scene.cjs", module, browser) as worker:
        for variant in VARIANTS:
            start = worker.request("start", position=position, variant=variant)
            probe = worker.request("click", **PROBE)
            cleanup = worker.request("dispose")
            checks = qualify(position, variant, start, probe)
            checks["probe_cleanup"] = cleanup == {"contexts_remaining": 0}
            events = probe["events"]
            q = reports[variant] = {"checks": checks, "intersection": coverage(start["geometry"]),
                                    "probe_restored": probe["after"] == start["original"] != probe["before"],
                                    "probe_recipient": events[0]["recipient"] if len(events) == 1 else "unverified"}
            raw[variant] = dict(start=start, probe=probe, cleanup=cleanup, trials={})
            traces[variant], trials[variant] = {}, {}
            for mode, (profile, full) in PROFILES.items():
                fresh = worker.request("start", position=position, variant=variant)
                checks[f"{mode}_matched_start"] = fresh == start
                scene = CoverScene(worker, fresh)
                result = run(scene, profile, policy=RecoveryPolicy(), full_view=full)
                cleanup = worker.request("dispose")
                checks[f"{mode}_cleanup"] = cleanup == {"contexts_remaining": 0}
                checks[f"{mode}_capture_preserves_fixture"] = all(
                    click.get("capture_checks") == READ_ONLY_CAPTURE for click in scene.clicks)
                raw[variant]["trials"][mode] = dict(clicks=scene.clicks, state=scene.final_state, cleanup=cleanup)
                trial = trials[variant][mode] = inspect_policy(position, variant, mode, result, scene)
                trace = traces[variant][mode] = result["trace"]
                findings.append(finding(position, variant, mode, trial, trace, q))
    baseline = raw["intact"]["start"]
    for variant, row in raw.items():
        checks = reports[variant]["checks"]
        checks["same_rendering"] = all(row["start"]["geometry"][key] == baseline["geometry"][key]
                                       for key in ("button", "strip", "words"))
        checks["same_browser"] = row["start"]["browser_version"] == baseline["browser_version"]
    reports["restored"]["checks"]["original_capture"] = raw["restored"]["start"]["capture"] == baseline["capture"]
    reversal = {mode: (traces["intact"][mode] == traces["restored"][mode]
                       and trials["intact"][mode]["evaluation"] == trials["restored"][mode]["evaluation"])
                for mode in PROFILES}
    qualified = all(all(row["checks"].values()) for row in reports.values())
    passed = all(reversal.values()) and all(all(t["checks"].values()) for rows in trials.values() for t in rows.values())
    summary = dict(position=position, settings=OVERLAY_SETTINGS, browser_version=baseline["browser_version"],
                   playwright_core=version, scene_qualification=qualified, policy_checks_passed=passed,
                   qualification=reports, trials=trials, reversal=reversal, findings=findings,
                   comparisons=[decision(position, trials, reversal, qualified and passed)])
    for name, data in (("summary", summary), ("private-measurements", raw), ("projected-traces", traces)):
        save(out / f"{name}.json", data)
    return summary
