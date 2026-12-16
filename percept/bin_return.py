"""Compare where the pinned AuraDream bin resumes after inspecting Harbour."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import auradream
from .benchmark import save
from .benchmark_report import write_report
from .bin_return_seed import ORDERS
from .core import Box, ROOT
from .demo import BASELINE
from .replay import _public_steps, _valid_steps
from .step_evidence import _accepted


PROFILES = ("reference", "full")
LAYOUTS = ("previous", "top")
WHEEL_COMPARISONS = ("wheel-targets", "wheel-reacquisition", "wheel-second-column")


def plan():
    return [dict(order=order, layout=layout, profile=profile, repeat=False)
            for order in ORDERS for profile in PROFILES for layout in LAYOUTS] + [
                dict(order=order, layout="previous", profile="reference", repeat=True) for order in ORDERS] + [
                dict(order=order, layout=layout, profile="reference", repeat=False, strategy="viewport-sweep")
                for order in ORDERS for layout in LAYOUTS]


def trial_name(case):
    if "placement" in case:
        name = f"{case['order']}-{case['placement']}"
        if case.get("comparison") in WHEEL_COMPARISONS:
            name += f"-{case['strategy']}"
        return name + ("-repeat" if case["repeat"] else "")
    profile = case.get("strategy", case["profile"])
    return "-".join((case["order"], profile, case["layout"])) + ("-repeat" if case["repeat"] else "")


def frozen_inputs(extra_scripts=()):
    scripts = ("bin_return.py", "bin_return_seed.py", "bin_return_worker.cjs", "bin_return_policy.py",
               "auradream.py", "auradream_server.py", "auradream_worker.cjs", "auradream_capture.cjs",
               "browser_adapter.py", "browser_policy.py", "core.py", "demo.py", "replay.py",
               "step_evidence.py", "benchmark_report.py", "benchmark_viewer.html")
    paths = [ROOT / "percept" / name for name in (*scripts, *extra_scripts)]
    paths += [ROOT / "percept" / name for name in
              ("auradream_policy.py", "auradream_viewport.cjs", "recovery_interruption.cjs")]
    paths += sorted((ROOT / "contracts").glob("*.schema.json"))
    paths += [ROOT / "contracts" / "personas" / (BASELINE + ".json")]
    return {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest() for path in paths}


def decide(previous, top):
    """Both images and the final inventory must be right before considering discovery cost."""
    if previous["recovered"] != top["recovered"]:
        return "previous" if previous["recovered"] else "top"
    if not previous["recovered"]:
        return "neither completed"
    a, b = previous["looks_after_close"], top["looks_after_close"]
    if a is None or b is None:
        raise ValueError("A verified restoration needs a post-close reading")
    return "tie" if a == b else "previous" if a < b else "top"


def _first_read(steps, after, label):
    for number, step in enumerate(steps[after:], after + 1):
        if any(region["pointer_permission"] == "click_and_hover" and label in (region["observed_text_chunks"] or ())
               for region in step["view"]["observed_regions"]):
            return number
    return None


def _input_step(steps, witness, label, *, image_target=None):
    """Resolve the DOM recipient's trusted click to its own current projected control."""
    pointers = [(number, step) for number, step in enumerate(steps, 1)
                if step["action"] and step["action"]["type"] == "pointer"
                and step["action"]["operation"] == "click" and step["receipt"]["status"] in ("applied", "no_effect")]
    ordinal = witness["pointer_index"]
    if type(ordinal) is not int or not 1 <= ordinal <= len(pointers):
        raise ValueError("Ordinary click witness has no projected action")
    number, step = pointers[ordinal - 1]
    action = step["action"]
    if (not _accepted(step, "pointer") or witness["trusted"] is not True
            or action["point_css_px"] != {"x": witness["x"], "y": witness["y"]}):
        raise ValueError("Ordinary click witness differs from the admitted action")
    target = next(r for r in step["view"]["observed_regions"] if r["ref"] == action["perceived_ref"])
    chunks = target["observed_text_chunks"] or ()
    read = any(label in chunk.split() for chunk in chunks)
    if image_target is not None and witness["recipient"]["role"] == "image":
        read = image_target(step["view"], label) == target
    if not read and label == "✕":
        from .bin_return_policy import close_from_glyph
        read = close_from_glyph(step["view"]) == target
    if (target["pointer_permission"] != "click_and_hover" or not read
            or not Box(**target["bounds_css_px"]).contains(witness["x"], witness["y"])):
        raise ValueError(f"Click missing its target reading of {label!r}")
    return number


def checked_offsets(summary, layout):
    geometry = summary["geometry"]
    offsets = dict(start=geometry["start"], maximum=geometry["maximum"], before_close=None, after_close=None)
    first_image = None
    for event in summary["clicks"]:
        role = event["recipient"]["role"]
        if role == "image" and first_image is None:
            first_image = event
        if role == "close" and offsets["after_close"] is None:
            if first_image is None or event["opened_id"] is not None:
                raise ValueError("Close did not return from an open lightbox")
            expected = first_image["offset"] if layout == "previous" else 0
            if event["offset_after"] != expected or event["offset"] != first_image["offset"]:
                raise ValueError("Measured policy return differs from its input witnesses")
            offsets.update(before_close=event["offset"], after_close=event["offset_after"])
    if summary["offsets"] != offsets:
        raise ValueError("Recorded return offsets differ from geometry and trusted close witnesses")
    return offsets


def _episode(args, case):
    output = args.output / "episodes" / trial_name(case)
    run_args = argparse.Namespace(auradream=args.auradream, fixture_python=args.fixture_python, revision=auradream.PIN,
                                  playwright=args.playwright, browser=args.browser, task="bin-return",
                                  rendering="default", scan_strategy=case.get("strategy", "coverage"), conformance=False,
                                  policy=case["profile"], layout=case["layout"], max_looks=None,
                                  broken_fixture=False, output=output)
    code = auradream.run_fixture(run_args, bin_order=case["order"], bin_caption_placement=case.get("placement"),
                                 record_wheel_targets=case.get("comparison") in WHEEL_COMPARISONS)
    if code:
        raise ValueError(f"Fixture failed in {output}. Inspect its run.json and summary.json")
    return read_episode(output, case)


def read_episode(output, case):
    run = json.loads((output / "run.json").read_bytes())
    if not (run["completed"] and run["cleanup"]["complete"] and run["source_changed_during_run"] is False
            and run["source"]["pinned_archive_commit"] == auradream.PIN):
        raise ValueError(f"Unqualified source or cleanup in {output}")
    directory = output / auradream.SUITE
    summary = json.loads((directory / "summary.json").read_bytes())
    trace = json.loads((directory / "policy-trace.json").read_bytes())
    if "placement" in case and (
        not all((run["cleanup"]["server_stopped"], run["cleanup"]["browsers_closed"],
                 run["cleanup"]["fixture_temporary_data_removed"], summary["completed"]))
        or run["interrupted"] or trace["profile"] != BASELINE or trace["full_view"] is not False or trace["seed"] != 0
        or summary["task"] != "bin-return" or summary["policy"]["metrics"] != trace["metrics"]
    ):
        raise ValueError(f"Unexpected bin caption fixture, policy settings or cleanup in {output}")
    steps = _public_steps(trace)
    if not _valid_steps(steps) or trace["evaluation"] != summary["policy"]["evaluation"]:
        raise ValueError(f"Inconsistent evaluation or projected steps in {output}")
    return case, run, summary, steps


def _measure(case, summary, steps, *, image_target=None, read_step=_first_read):
    original, final = summary["original"], summary["final_inventory"]
    geometry, treatment = summary["geometry"], summary["treatment"]
    expected_seeds = list(ORDERS[case["order"]])
    offsets = checked_offsets(summary, case["layout"])
    rows = {row["id"]: row for row in original["bin"]}
    targets = {r["prompt"]: r["id"] for r in original["bin"] if r["seed"] in (1, 2)}
    if (summary["order"] != case["order"] or summary["layout"] != case["layout"]
            or summary["policy"]["profile"] != case["profile"]
            or summary["policy"]["scan_strategy"] != case.get("strategy", "coverage")
            or not all(summary["cleanup"].values())
            or summary["seed_order"] != expected_seeds or original["active"] or len(rows) != len(expected_seeds)
            or [rows[r["id"]]["seed"] for r in geometry["rows"]] != expected_seeds
            or any(row["caption"] != rows[row["id"]]["prompt"] for row in geometry["rows"])
            or targets != summary["names"] or treatment["qualified"] is not True
            or treatment["start"] != geometry["start"] or not 0 < geometry["start"] < geometry["maximum"]
            or treatment["after_close"] != (geometry["start"] if case["layout"] == "previous" else 0)
            or summary["final_jobs"] or summary["unexpected_requests"]):
        raise ValueError(f"Bin order, return position, isolation or fixture cleanup failed in {trial_name(case)}")
    clicks = []
    for event in summary["clicks"]:
        role, identity = event["recipient"]["role"], event["recipient"]["id"]
        label = {"close": "✕", "restore": "Restore"}.get(role)
        if role == "image":
            label = rows[identity]["prompt"]
            if event["opened_id"] != identity or event["native_restore"] != treatment["native_restore"]:
                raise ValueError("Lightbox identity or native Restore bounds differ from the ordinary input")
        if label is None:
            raise ValueError("Unexpected input for the frozen label-search policy")
        clicks.append(dict(role=role, identity=identity, label=label,
                           step=_input_step(steps, event, label, image_target=image_target)))
    close = next((c["step"] for c in clicks if c["role"] == "close"), None)
    first = read_step(steps, close, "Lighthouse") if close else None
    looks = sum(_accepted(s, "look") for s in steps[close:first-1]) if first else None
    if first and case["profile"] == "reference" and not looks:
        raise ValueError("The constrained reader acquired Lighthouse after Close without paying for a look")
    wanted = [("image", targets["Harbour"]), ("close", targets["Harbour"]),
              ("image", targets["Lighthouse"]), ("restore", targets["Lighthouse"])]
    expected_final = dict(active=[rows[targets["Lighthouse"]]],
                          bin=[r for r in original["bin"] if r["id"] != targets["Lighthouse"]])
    positive = summary["positive_control"]
    events = positive["clicks"]
    if (not positive["verified"] or not positive["controls_removed"] or positive["final_jobs"]
            or positive["start_inventory"] != original or positive["final_inventory"] != expected_final
            or positive["start"] != geometry["start"] or positive["after_close"] != treatment["after_close"]
            or not all(event["trusted"] is True for event in events)
            or [(e["recipient"]["role"], e["recipient"]["id"]) for e in events] != wanted
            or [e["opened_id"] for e in events[:3]] != [targets["Harbour"], None, targets["Lighthouse"]]
            or events[1]["offset_after"] != positive["after_close"]):
        raise ValueError("Reset positive control lacks verified input on both native lightboxes and target-only restoration")
    only_target_moved = final == expected_final
    recovered = [(c["role"], c["identity"]) for c in clicks] == wanted and only_target_moved
    if (summary["verified_outcome"] is not recovered
            or summary["policy"]["evaluation"]["verified_success"] is not recovered
            or (recovered and (not first or first > clicks[2]["step"]))):
        raise ValueError("Independent inventory, projection and worker verdict disagree")
    return dict(case=case, recovered=recovered, clicks=clicks, close_step=close, first_read=first,
                looks_after_close=looks, offsets=offsets, end_step=len(steps),
                remaining_binned=len(final["bin"]))


def _decision(previous, top):
    choice = decide(previous, top)
    costs = (previous["looks_after_close"], top["looks_after_close"])
    return dict(choice=choice, previous_looks=costs[0], top_looks=costs[1],
                top_minus_previous_looks=(None if None in costs else costs[1]-costs[0]))


def both_orders(trials, profile):
    eligible = {layout for layout in LAYOUTS if all(
        trials[f"{order}-{profile}-{layout}"]["recovered"] for order in ORDERS)}
    if len(eligible) < 2:
        return next(iter(eligible), "neither completed both orders")
    choices = {decide(trials[f"{order}-{profile}-previous"], trials[f"{order}-{profile}-top"])
               for order in ORDERS} - {"tie"}
    if len(choices) == 2:
        return "depends on the order"
    return next(iter(choices), "tie")


def summarize(output, measurements):
    traces, trials, starts, environments = {}, {}, {}, []
    for case, run, summary, steps in measurements:
        name = trial_name(case)
        trials[name] = _measure(case, summary, steps)
        traces[name] = steps
        start = (summary["geometry"], summary["original"], summary["treatment"]["native_restore"])
        if starts.setdefault(case["order"], start) != start:
            raise ValueError("Fixed bin geometry, labels, order or native Restore changed between episodes")
        environments.append((run["source"], run["toolchain"], summary["browser_version"]))
    if any(env != environments[0] for env in environments):
        raise ValueError("Fixture sources or toolchain changed between episodes")
    for order in ORDERS:
        baseline = order + "-reference-previous"
        repeated = baseline + "-repeat"
        if (traces[baseline] != traces[repeated]
                or any(trials[baseline][key] != trials[repeated][key] for key in trials[baseline] if key != "case")):
            raise ValueError(f"The identical {order} repeat differed from its baseline")

    decisions, findings = {}, []
    for order in ORDERS:
        for profile in (*PROFILES, "viewport-sweep"):
            pair = order + "-" + profile
            records = [trials[pair + "-" + layout] for layout in LAYOUTS]
            left, right = [traces[pair + "-" + layout] for layout in LAYOUTS]
            close = records[0]["close_step"]
            if (close != records[1]["close_step"]
                    or (left[:close-1] != right[:close-1] if close else left != right)
                    or (close and left[close-1]["view"] != right[close-1]["view"])):
                raise ValueError("Paired searches diverged before the return-position treatment")
            decisions[pair] = decision = _decision(*records)
            sequences = [[c["label"] for c in r["clicks"]] for r in records]
            difference = next((i for i in range(max(map(len, sequences), default=0))
                               if sequences[0][i:i+1] != sequences[1][i:i+1]), None)
            decision["first_different_input_steps"] = ([
                record["clicks"][difference]["step"] if difference < len(record["clicks"]) else record["end_step"]
                for record in records] if difference is not None else None)
            for record in records:
                case = record["case"]
                trace = [trial_name(case)]
                name = f"{order} order, {profile}, {case['layout']} position"
                if record["first_read"]:
                    reason = f"First read Lighthouse after {record['looks_after_close']} paid looks after Close."
                elif record["close_step"]:
                    reason = "The search closed Harbour and ended before a post-close Lighthouse reading."
                elif record["clicks"]:
                    reason = "The search reached the first image and stopped before closing it."
                else:
                    reason = "The search ended in the starting bin before opening Harbour."
                clicks = record["clicks"]
                for click in clicks:
                    if click["role"] == "close":
                        reason_at_click = f"Closing Harbour returned the bin to {record['offsets']['after_close']} CSS pixels."
                    elif click["role"] == "restore":
                        reason_at_click = f"The gallery gained Lighthouse and all {record['remaining_binned']} other images stayed binned."
                    else:
                        reason_at_click = f"The native lightbox opened the image whose projected caption reads {click['label']}."
                    findings.append(dict(condition=name, outcome=f"{click['label']} received input",
                                         explanation=reason_at_click, trace=trace, step=click["step"]))
                findings.append(dict(condition=name, outcome=f"Pair decision: {decision['choice']}",
                                     explanation=reason + (" Both identities and the restoration were verified." if record["recovered"]
                                                           else " This path missed the required restoration."),
                                     trace=trace, step=record["first_read"] or record["end_step"]))
                if difference is not None:
                    changed_step = decision["first_different_input_steps"][LAYOUTS.index(case["layout"])]
                    findings.append(dict(condition=name, outcome="First differing input", trace=trace, step=changed_step,
                                         explanation=f"The paired paths first differed at input {difference + 1}. "
                                         + (f"This search activated {clicks[difference]['label']}."
                                            if difference < len(clicks) else "This search ended before that input.")))
    for order in ORDERS:
        name = order + "-reference-previous-repeat"
        findings.append(dict(condition=f"{order} order, identical repeat", outcome="Projected steps reproduced",
                             explanation="A fresh fixture reproduced the seeded order, click recipients, offsets and every projected step.",
                             trace=[name], step=trials[name]["first_read"] or trials[name]["end_step"]))
    combined = {profile:both_orders(trials, profile) for profile in (*PROFILES, "viewport-sweep")}
    for profile, choice in combined.items():
        name = f"farther-{profile}-" + (choice if choice in LAYOUTS else "previous")
        findings.append(dict(condition=f"Both orders, {profile}", outcome=choice,
                             explanation="Require the correct inspection and restoration in both orders, then compare discovery cost.",
                             trace=[name], step=trials[name]["end_step"]))
    report = dict(scene_qualification=True, policy_checks_passed=True, browser_version=environments[0][2],
                  decisions=decisions, both_orders=combined, trials=trials, findings=findings)
    component = output / "bin-return"
    component.mkdir()
    save(component / "projected-traces.json", traces)
    save(component / "report.json", report)
    write_report(output, {"bin-return":report})
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", type=Path, required=True)
    parser.add_argument("--fixture-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--playwright", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="new directory for the paired local fixtures")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    args = parser.parse_args(argv)
    try:
        args.output = args.output.absolute()
        if (args.output.resolve().is_relative_to(args.auradream.resolve())
                or any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
                       for p in (args.output, *args.output.parents))):
            raise ValueError("Choose a fresh directory outside the AuraDream checkout without directory links")
        inputs = frozen_inputs()
        args.output.mkdir(parents=True, exist_ok=False)
        cases = plan()
        save(args.output / "plan.json", dict(priority="Preserve correct inspection and restoration in both orders, "
             "then minimize paid looks from Close to the first reading of Lighthouse.",
             diagnostic="The development-informed viewport sweep is compared separately with the reference reader.",
             pin=auradream.PIN, seed_orders=ORDERS, cases=cases, inputs=inputs))
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            measurements = list(pool.map(lambda case: _episode(args, case), cases))
        if inputs != frozen_inputs():
            raise ValueError("Measurement inputs changed during the comparison")
        report = summarize(args.output, measurements)
        print(args.output / "index.html")
        return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Bin return comparison failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
