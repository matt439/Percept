"""Compare keyboard entry to Commander search and the return to the empty editor."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from .benchmark import save
from .benchmark_report import _component
from .core import ROOT
from .decklab import PIN, SUITE
from .decklab_tasks import SCENARIOS
from .demo import BASELINE, load_persona
from .matrix import fingerprint, measured_box
from .navigation_benchmark import focused_region, passive_reading_check
from .replay import _public_steps, _valid_steps
from .suite_matrix import _digest, _fixture_intact, _toolchain
from .suite_types import SuiteCase


TASK = "commander-keyboard"
LAYOUTS = ("native", "search-on-open")
PROFILES = ("reference", "full")
PLAN = tuple((layout, profile) for profile in PROFILES for layout in LAYOUTS) + (("obscured", "reference"),)
PRIORITY = ("Preserve a keyboard route from Build through Commander search and back to Build. "
            "Prefer the layout requiring fewer forward Tabs to reach observed search when recovery is preserved.")


def _read(path):
    return json.loads(path.read_bytes())


def _inputs():
    inputs = fingerprint()
    for name in ("commander_keyboard.py", "commander_keyboard_policy.py", "commander_keyboard_worker.cjs",
                 "navigation_benchmark.py", "benchmark_report.py", "suite_viewer.html", "suite_matrix.py",
                 "decklab_tasks.py", "suite_types.py", "replay.py"):
        path = Path(__file__).with_name(name)
        inputs[f"percept/{name}"] = sha256(path.read_bytes()).hexdigest()
    return inputs


def _delivered(step, chord):
    """Check delivery to the very node with focus before the key."""
    events = [event for event in step["events"] if event["trusted"] is True]
    return (step["dispatched"] is True and step["chord"] == chord
            and any(event["type"] == "keydown" and event["key"] == chord
                    and event["target"] == step["before"]["focus"] and not event["shift"]
                    for event in events))


def _controls_verified(proof, layout):
    keyboard, pointer = proof["keyboard_control"], proof["pointer_control"]
    expected = ["build", "find-commanders", "search", "head-close"]
    clicks = [event["target"] for hit in pointer["hits"] for event in hit["events"]
              if event["type"] == "click" and event["trusted"] is True and event["detail"] == 1]
    if (proof["layout"] != layout or proof["qualified"] is not True or keyboard["qualified"] is not True
            or proof["route_verified"] is not True or pointer["verified"] is not True
            or pointer["editor_unchanged"] is not True or clicks != expected or pointer["recipients"] != expected):
        return False
    if layout == "obscured":
        return (len(keyboard["steps"]) == 1 and keyboard["steps"][0]["dispatched"] is False
                and not any(event["type"] in ("keydown", "click") for event in keyboard["steps"][0]["events"])
                and all(keyboard[key] is True for key in ("button_retained", "focus_obscured", "native_focused",
                                                          "strips_hit", "activation_blocked", "editor_preserved")))
    sheet = keyboard["sheet"]
    route = [("Enter", "build", "head-close"), ("Tab", "head-close", "find-cards"),
             ("Tab", "find-cards", "find-commanders")]
    if layout == "native":
        route += [("Enter", "find-commanders", "head-close"), ("Tab", "head-close", "search")]
    else:
        route += [("Enter", "find-commanders", "search")]
    route.append(("Escape", "search", "build"))
    # A private preflight may observe a newer scene and refresh its handle.
    # Keep that retry in the trusted evidence, and require that it sent no input.
    for probe in keyboard["steps"]:
        if not probe["dispatched"] and any(e["type"] in ("keydown", "click") and e["trusted"] for e in probe["events"]):
            return False
    native = [probe for probe in keyboard["steps"] if probe["dispatched"]]
    recipients = [event["target"] for step in native for event in step["events"]
                  if event["type"] == "click" and event["trusted"] is True and event["detail"] == 0]
    return (len(native) == len(route) and all(_delivered(step, chord) and step["before"]["focus"] == before
            and step["after"]["focus"] == after for step, (chord, before, after) in zip(native, route))
            and recipients == ["build", "find-commanders"]
            and proof["geometry_unchanged"] is True and bool(sheet["before"]) and sheet["before"] == sheet["after"]
            and any(row["role"] == "search" and measured_box(row["box"]) for row in sheet["after"])
            and sheet["original_focus"] == "head-close"
            and sheet["actual_focus"] == ("search" if layout == "search-on-open" else "head-close")
            and keyboard["route"] is True and keyboard["focus_returned"] is True and keyboard["editor_unchanged"] is True)


def _focused_goal(view, goal):
    from .commander_keyboard_policy import target_region
    region = target_region(view, goal)
    return bool(region and region == focused_region(view) and "focus_ring" in region["visible_cues"])


def _keyboard_path(steps, witness):
    """Tie native recipients and before/after focus to the exact projected key actions."""
    from .commander_keyboard_policy import BUILD, FIND, SEARCH
    requests = [(i, step) for i, step in enumerate(steps, 1) if step["action"]["type"] == "key"
                and step["receipt"]["status"] != "rejected"]
    native = witness["steps"]
    matched = len(requests) == len(native)
    clicks, citations = [], {}
    tabs = 0
    for (i, step), event in zip(requests, native):
        chord = step["action"]["chord"]
        if step["receipt"]["status"] == "stale":
            matched = (matched and chord == event["chord"] and event["dispatched"] is False
                       and not any(item["type"] in ("keydown", "click") and item["trusted"] for item in event["events"]))
            continue
        matched = matched and _delivered(event, chord)
        recipients = [item["target"] for item in event["events"] if item["type"] == "click" and item["trusted"]
                      and item["detail"] == 0]
        clicks.extend(recipients)
        if chord == "Enter":
            expected = {"build": (BUILD, "build"), "find-commanders": (FIND, "find")}.get(event["before"]["focus"])
            if not expected or not _focused_goal(step["view"], expected[0]) or recipients != [event["before"]["focus"]]:
                matched = False
            else:
                citations[expected[1]] = i
        elif chord == "Escape" and event["before"]["focus"] == "search" and _focused_goal(step["view"], SEARCH):
            citations["search"] = i
        elif chord == "Tab" and "search" not in citations:
            tabs += 1
        if chord != "Enter" and recipients:
            matched = False
    if "search" in citations and steps[-1]["action"]["type"] == "stop" and _focused_goal(steps[-1]["view"], BUILD):
        citations["return"] = len(steps)
    path = (clicks == ["build", "find-commanders"]
            and list(citations) == ["build", "find", "search", "return"]
            and witness["final"]["original_build_focused"] is True and witness["final"]["dialog"] is None)
    return matched, bool(path), citations, tabs


def _negative(steps, witness):
    # The probe proposes activation with the label present and the indicator hidden.
    from .commander_keyboard_policy import BUILD, target_region
    attempts = [(i, step) for i, step in enumerate(steps, 1) if step["action"]["type"] == "key"]
    if len(attempts) != 1:
        return False, None
    i, step = attempts[0]
    view = step["view"]
    verified = (step["action"]["chord"] == "Enter" and step["receipt"]["status"] == "rejected"
                and view["focus_ref"] is None and "Enter" not in view["allowed_key_chords"]
                and bool(target_region(view, BUILD)) and not witness["steps"]
                and witness["initial"]["focus"] == witness["final"]["focus"] == "build"
                and witness["final"]["dialog"] is None)
    return verified, i


def _rendering_verified(rendering, initial):
    return (rendering["qualified"] is True and rendering["name"] == "default"
            and rendering["viewport"] == {"width": 393, "height": 852} and rendering["dpr"] == 2
            and rendering["root_font_css_px"] == 16 and rendering["visual_scale"] == 1
            and rendering["build_font_css_px"] > 0 and measured_box(initial["focus_box"]) is not None
            and initial["original_build_focused"] is True and initial["focus_visible"] is True
            and initial["focus_paint"] == {"style": "solid", "color": "rgb(17, 34, 85)", "width": "3px", "offset": "-3px"})


def _episode(directory, layout, profile, returncode):
    evidence = directory / SUITE
    row = dict(layout=layout, profile=profile, fixture_qualified=False, policy_checked=False,
               verified_success=None, negative_verified=False, start=None, browser=None, source=None,
               looks=None, tabs_to_search=None, citations={}, errors=[])
    steps = []
    try:
        summary, envelope = _read(evidence / "summary.json"), _read(directory / "run.json")
        # These two tasks share the same disposable inventory and empty-editor prerequisites.
        spec = SuiteCase(SCENARIOS["commander-discovery"], profile, "default", "coverage")
        proof = summary["treatment"]
        witness = summary["keyboard_episode"]
        row["browser"] = summary["browser_version"]
        row["source"] = envelope["source"]["digest"]
        row["fixture_qualified"] = (returncode == 0 and _fixture_intact(envelope, summary, directory, spec, PIN)
                                    and summary["task"] == TASK and summary["layout"] == layout
                                    and _rendering_verified(summary["rendering"], witness["initial"])
                                    and _controls_verified(proof, layout))
        if layout != "obscured":
            row["sheet_geometry"] = _digest(proof["keyboard_control"].get("sheet", {}).get("after"))
        trace = _read(evidence / "policy-trace.json")
        policy = summary["policy"]
        evaluation = trace["evaluation"]
        steps = _public_steps(trace)
        if not steps or not _valid_steps(steps) or any(not step["action"] for step in steps):
            raise ValueError("Missing or discontinuous projected trace")
        initial, final = steps[0]["view"], steps[-1]
        row["start"] = _digest(dict(view=initial, initial_focus=witness["initial"], browser=row["browser"], source=row["source"],
                                    dependencies=summary["playwright_core_version"], fixture=summary["fixture"],
                                    rendering=summary["rendering"], seed=trace["seed"]))
        limits = load_persona(BASELINE)["run_budget"]
        looks = sum(s["action"]["type"] == "look" and s["receipt"]["status"] == "applied" for s in steps)
        checked = (policy["profile"] == profile and trace["profile"] == BASELINE and trace["full_view"] is (profile == "full")
                   and trace["seed"] == 0 and policy["metrics"] == trace["metrics"] and policy["evaluation"] == evaluation
                   and initial["budgets"]["actions_remaining"] == limits["max_actions"]
                   and initial["budgets"]["looks_remaining"] == limits["max_looks"]
                   and all(s["action"]["type"] in ("look", "key", "stop") for s in steps)
                   and final["action"]["type"] == "stop" and final["receipt"]["status"] == "applied"
                   and looks == trace["metrics"]["looks"] and (profile == "full" or passive_reading_check(steps)))
        row.update(looks=looks, projected_sha256=_digest(steps), verified_success=evaluation["verified_success"])
        if layout == "obscured":
            ok, citation = _negative(steps, witness)
            row.update(negative_verified=ok, citations={"negative": citation} if ok else {},
                       policy_checked=checked and ok and row["verified_success"] is False and evaluation["editor_unchanged"] is True)
        else:
            matched, path, citations, tabs = _keyboard_path(steps, witness)
            complete = all(evaluation[key] is True for key in ("build_activated", "find_activated", "search_focused",
                                                                "search_escape", "dialog_closed", "focus_returned", "editor_unchanged"))
            # Native recovery is independent of the policy's claim. The path also
            # requires observable target and return readings before making a recommendation.
            row.update(citations=citations, tabs_to_search=tabs if "search" in citations else None,
                       native_search_focused=evaluation["search_focused"],
                       scroll_changes=sum(step["before"]["scroll"] != step["after"]["scroll"] for step in witness["steps"]),
                       policy_checked=(checked and matched and row["verified_success"] is complete
                                       and (not complete or path and final["action"]["report_status"] == "complete")))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        row["errors"].append(str(error))
        if not steps or not _valid_steps(steps):
            steps = []
    return row, steps


def _decision(native, changed, qualified):
    if not qualified or not all(row["policy_checked"] for row in (native, changed)):
        return "The comparison is inconclusive because a qualification or evidence check failed."
    if native["verified_success"] and changed["verified_success"]:
        delta = changed["tabs_to_search"] - native["tabs_to_search"]
        if delta < 0:
            unit = "Tab" if delta == -1 else "Tabs"
            return f"Focus search on entry. It preserved recovery and took {abs(delta)} fewer forward {unit} to reach search."
        if delta > 0:
            unit = "Tab" if delta == 1 else "Tabs"
            return f"Keep native focus. It preserved recovery and took {delta} fewer forward {unit} to reach search."
        return "Both layouts preserved recovery with the same number of forward Tabs to search."
    if native["verified_success"]:
        return "Keep native focus for this policy. Only the native route verified recovery."
    if changed["verified_success"]:
        return "Focus search on entry for this policy. Only that route verified recovery."
    return "The keyboard policy did not verify recovery on either route. The focus-order choice remains open."


def _collect(root):
    manifest = _read(root / "frozen-inputs.json")
    exits = _read(root / "fixture-exits.json")
    if (manifest["application_revision"] != PIN or manifest["episodes"] != [list(cell) for cell in PLAN]
            or manifest["priority"] != PRIORITY or type(exits["unchanged_inputs"]) is not bool):
        raise ValueError("The evidence does not match the declared keyboard comparison")
    rows, traces, findings = {}, {}, []
    for layout, profile in PLAN:
        name = f"{profile}-{layout}"
        row, steps = _episode(root / name, layout, profile, exits["returncodes"][name])
        rows[name], traces[name] = row, steps
    browsers = {row["browser"] for row in rows.values()}
    comparable = (exits["unchanged_inputs"] and all(row["fixture_qualified"] for row in rows.values())
                  and len(browsers) == 1 and None not in browsers)
    decisions = {}
    for profile in PROFILES:
        native, changed = (rows[f"{profile}-{layout}"] for layout in LAYOUTS)
        matched = (native["start"] is not None and native["start"] == changed["start"] and native.get("sheet_geometry")
                   and native.get("sheet_geometry") == changed.get("sheet_geometry"))
        decisions[profile] = _decision(native, changed, comparable and matched)
        comparable = bool(comparable and matched)
    for name, row in rows.items():
        if not traces[name]:
            continue
        condition = f"{row['profile']}, {row['layout']}"
        if row["layout"] == "obscured":
            text = ("Enter was rejected while Build remained physically focused. The browser received no key."
                    if row["negative_verified"] else "The hidden-indicator check did not verify rejection.")
            findings.append(dict(condition=condition, outcome="Obscured indicator probe", explanation=text,
                                 trace=[name], step=row["citations"].get("negative", len(traces[name]))))
            continue
        count = row["tabs_to_search"]
        tabs = f"{count} forward Tabs to observed search" if count is not None else "Search was not read with visible focus"
        verdict = {True: "Verified recovery", False: "Recovery missed", None: "Missing verdict"}[row["verified_success"]]
        scrolls = row.get("scroll_changes")
        scrolling = f" {scrolls} key actions changed a measured scroll offset." if scrolls is not None else ""
        if "find" in row["citations"] and "search" not in row["citations"]:
            focus = "the field received native focus" if row.get("native_search_focused") else "the field never received native focus"
            tabs += f". Find commanders opened the sheet and {focus}"
        findings.append(dict(condition=condition, outcome=verdict, explanation=f"{tabs}. {row['looks']} paid looks.{scrolling}",
                             trace=[name], step=row["citations"].get("search", len(traces[name]))))
        labels = {"build": "Build activated", "find": "Find commanders activated", "return": "Build focus returned"}
        for key, label in labels.items():
            if key in row["citations"]:
                findings.append(dict(condition=condition, outcome=label, explanation="The projected label and ring identify the focused button.",
                                     trace=[name], step=row["citations"][key]))
    report = dict(application_revision=PIN, priority=PRIORITY, scene_qualification=comparable,
                  policy_checks_passed=all(row["policy_checked"] for row in rows.values()),
                  browser_version=", ".join(sorted(v for v in browsers if v)) or "unavailable",
                  decisions=decisions, runs=rows, findings=findings)
    return report, traces


def _export(report, traces, output):
    output.mkdir(parents=True, exist_ok=False)
    section, steps = _component("Keyboard trials", report, traces, "keyboard")
    decisions = "".join(f"<li>{escape(profile)} · {escape(text)}</li>" for profile, text in report["decisions"].items())
    pointer = ("All five independent pointer controls verified the Build, Find commanders, search field and Close "
               "click recipients and preserved the editor." if report["scene_qualification"]
               else "See each fixture's separate trusted pointer-control record.")
    intro = (f"<section><h2>Should search take focus when the Commander sheet opens?</h2>"
             f"<p>Begin with Build focused in the empty editor. Both layouts use the same geometry and a solid inset "
             f"focus indicator. The changed sheet places initial focus on the search field.</p>"
             f"<ul>{decisions}</ul><p>{pointer}</p></section>")
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    path = output / "index.html"
    path.write_text(template.replace("<!-- APPLICATION -->", "DeckLab keyboard recovery").replace(
        "<!-- REPORT -->", intro + section + steps, 1), encoding="utf-8")
    print(f"Fixture qualification = {report['scene_qualification']}. Policy checks = {report['policy_checks_passed']}. Open {path}")
    return 0 if report["scene_qualification"] and report["policy_checks_passed"] else 1


def run(args):
    root, checkout = args.output.absolute(), args.decklab.resolve(strict=True)
    if (args.jobs < 1 or root.resolve().is_relative_to(checkout)
            or any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in (root, *root.parents))):
        raise ValueError("Choose a positive job count and fresh evidence outside the DeckLab checkout")
    inputs, toolchain = _inputs(), _toolchain(args.fixture_python)
    root.mkdir(parents=True, exist_ok=False)
    save(root / "frozen-inputs.json", dict(application_revision=PIN, episodes=PLAN, priority=PRIORITY,
                                         input_sha256=inputs, toolchain=toolchain))

    def measure(cell):
        layout, profile = cell
        name = f"{profile}-{layout}"
        cmd = [sys.executable, "-m", "percept.decklab", "--decklab", str(checkout),
               "--fixture-python", str(args.fixture_python), "--task", TASK, "--policy", profile,
               "--layout", layout, "--output", str(root / name)]
        if args.browser:
            cmd.extend(("--browser", args.browser))
        return name, subprocess.run(cmd, cwd=ROOT, check=False).returncode

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        codes = dict(executor.map(measure, PLAN))
    stable = inputs == _inputs() and toolchain == _toolchain(args.fixture_python)
    save(root / "fixture-exits.json", dict(unchanged_inputs=stable, returncodes=codes))
    report, traces = _collect(root)
    save(root / "matrix.json", report)
    return _export(report, traces, root / "replay")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview", help="show the five fixtures and decision priority")
    live = commands.add_parser("run", help="run both keyboard layouts and the obscured-indicator probe")
    live.add_argument("--decklab", type=Path, required=True)
    live.add_argument("--fixture-python", default=sys.executable)
    live.add_argument("--output", type=Path, required=True)
    live.add_argument("--jobs", type=int, default=1)
    live.add_argument("--browser")
    replay = commands.add_parser("replay", help="recheck saved browser evidence and export the projected steps")
    replay.add_argument("evidence", type=Path)
    replay.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "preview":
        print(PRIORITY)
        for layout, profile in PLAN:
            print(profile, layout)
        return 0
    try:
        if args.command == "run":
            return run(args)
        report, traces = _collect(args.evidence)
        if report != _read(args.evidence / "matrix.json"):
            raise ValueError("Saved keyboard matrix differs from the rechecked evidence")
        return _export(report, traces, args.output)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Commander keyboard {args.command} failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
