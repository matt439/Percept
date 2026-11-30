"""Export the four-layout Undo decision and its projected browser episodes."""
from html import escape
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .benchmark_report import _render_step
from .decklab import PIN
from .draft_line_routes import _same_search
from .replay import _valid_steps
from .suite_matrix import _digest


LAYOUT_NAMES = {
    "native": "Native alone",
    "native-plus-raised": "Native plus raised",
    "native-plus-heading": "Native plus heading",
    "native-plus-row": "Native plus Marwyn row",
}
SEARCH_NAMES = {"coverage": "outward", "top-to-bottom": "top-to-bottom"}
READERS = {"default": "standard", "enlarged": "follow-line"}
CONDITIONS = tuple(product((393, 375), READERS))
PATHS = tuple(product(("reference", "narrow", "full"), SEARCH_NAMES))


def _choice(eligible, issues):
    eligible = [key for key in LAYOUT_NAMES if key in eligible]
    if issues:
        return dict(status="inconclusive", eligible_layouts=[], recommended_layouts=[],
                    recommendation="The comparisons do not establish a placement.", issues=issues)
    if not eligible:
        return dict(status="unmet", eligible_layouts=[], recommended_layouts=[],
                    recommendation="No tested placement preserves all required recoveries.", issues=[])
    preferred = eligible[:1] if eligible[0] in ("native", "native-plus-raised") else eligible
    advice = {
        "native": "Keep native Undo alone.",
        "native-plus-raised": "Keep native Undo and the current raised button.",
        "native-plus-heading": "Keep native Undo and add a second button beside the editor heading.",
        "native-plus-row": "Keep native Undo and add a second button beside the changed Marwyn row.",
    }
    recommendation = (advice[preferred[0]] if len(preferred) == 1 else
                      "Either new placement preserves every required recovery. Keep native Undo with either one.")
    return dict(status="recommended", eligible_layouts=eligible, recommended_layouts=preferred,
                recommendation=recommendation, issues=[])


def _episode(row, steps, replay):
    if not steps or not _valid_steps(steps) or row["projected_trace_sha256"] != _digest(steps):
        raise ValueError("Projected replay differs from the independently evaluated episode")
    count, applied, first, restored = row["milestones"]
    for milestone in row["milestones"]:
        if (bool(milestone["steps"]) != milestone["verified"] or any(
                type(n) is not int or not 1 <= n <= len(steps) for n in milestone["steps"])):
            raise ValueError("An Undo milestone is missing a valid projected citation")
    routes = row["routes"]
    activations = [(name, r["activation_step"]) for name, r in routes.items() if r["activation_step"]]
    reads = [r["first_read_step"] for r in routes.values() if r["first_read_step"] is not None]
    if (restored["steps"] != [n for _, n in activations] or len(activations) > 1
            or first["steps"] != ([min(reads)] if reads else [])
            or row["treatment_reached"] != applied["verified"]
            or row["verified_success"] and not all(m["verified"] for m in row["milestones"])):
        raise ValueError("Independent milestones disagree with the measured recovery route")
    if set(routes) not in ({"native"}, {"native", "secondary"}):
        raise ValueError("Expected one or two measured Undo controls")
    for route in routes.values():
        step, looks = route["first_read_step"], route["first_read_looks"]
        if ((step is None) != (looks is None) or step is not None and
                (type(step) is not int or not 1 <= step <= len(steps) or type(looks) is not int or looks < 0)):
            raise ValueError("Missing or inconsistent reading cost")
    if not count["verified"]:
        outcome = "No supported count"
    elif not applied["verified"]:
        outcome = "Stopped before Apply"
    elif not activations:
        outcome = "Undo unread" if not reads else "Undo read without recovery"
    else:
        outcome = "Restored via " + activations[0][0] + " Undo"
    recovered = bool(count["verified"] and applied["verified"] and activations)
    decisive = activations[0][1] if recovered else len(steps)
    apply_budget = steps[applied["steps"][0] - 1]["view"]["budgets"]["looks_remaining"] if applied["steps"] else None
    unread_fixation = None
    secondary = row.get("boxes", {}).get("secondary")
    if secondary and count["verified"] and applied["steps"] and routes["secondary"]["first_read_step"] is None:
        for number, step in enumerate(steps[applied["steps"][0]:], applied["steps"][0] + 1):
            x, y = (step["view"]["fixation_css_px"][key] for key in ("x", "y"))
            if (secondary["x"] <= x < secondary["x"] + secondary["width"]
                    and secondary["y"] <= y < secondary["y"] + secondary["height"]):
                unread_fixation = number
                break
    return dict(replay=replay, href=f"{replay}#step-{decisive}", decisive_step=decisive,
                outcome=outcome, recovered=recovered, reached=applied["verified"],
                assessed=bool(count["verified"] and applied["verified"]),
                count_steps=count["steps"], apply_steps=applied["steps"], routes=routes,
                looks_left_at_apply=apply_budget, unread_secondary_fixation=unread_fixation,
                end_step=len(steps), looks=row["looks"], first_read_looks=row["first_read_looks"],
                fixture_intact=row["fixture_intact"], fixture_qualified=row["fixture_qualified"],
                policy_valid=row["policy_valid"], policy_passed=row["verified_success"],
                actual_route=activations[0][0] if activations else None)


def _link(run, n, label, *, local=False):
    path = "" if local else run["replay"]
    return f'<a href="{escape(path)}#step-{n}">{escape(label)}</a>'


def _detail(run, *, local=False):
    def link(n, label):
        return _link(run, n, label, local=local)

    count = ", ".join(link(n, str(n)) for n in run["count_steps"]) or "unverified"
    applied = ", ".join(link(n, str(n)) for n in run["apply_steps"]) or "unverified"
    lines = [f"Count evidence {count} · Apply {applied}"]
    if run["assessed"]:
        for name, route in run["routes"].items():
            n = route["first_read_step"]
            label = (f'{name.capitalize()} read at step {n} ({route["first_read_looks"]} paid looks)'
                     if n is not None else f"{name.capitalize()} unread")
            lines.append(link(n, label) if n is not None else label)
    else:
        lines.append("Post-Apply discovery unassessed")
    lines.append(link(run["decisive_step"], f'{run["outcome"]} at step {run["decisive_step"]}'))
    return "<br>".join(lines)


def _page(title, content):
    template = Path(__file__).with_name("suite_viewer.html").read_text(encoding="utf-8")
    style = ("<style>.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}"
             "td,th{vertical-align:top;text-align:left;border-bottom:1px solid #ccd7d0;padding:.45rem}"
             "td small{display:block}th[scope=row]{min-width:8em}"
             "@media(max-width:46rem){table,tbody,tr,td,th[scope=row]{display:block}thead{position:absolute;"
             "clip-path:inset(50%);width:1px;height:1px;overflow:hidden}td::before{content:attr(data-layout);"
             "font-weight:bold;display:block}th[scope=row]{padding-top:1.1rem;background:#edf2ef}}</style>")
    return (template.replace("<!-- APPLICATION --> layout comparisons", escape(title))
            .replace("</head>", style + "</head>").replace("<!-- REPORT -->", content))


def _replay(folder, row, steps, run, title, anchor):
    box, delta = row["original_box"], row["displacement_css_px"]
    geometry = ""
    if box and delta:
        geometry = f'<p>Native Undo at ({box["x"]:g}, {box["y"]:g}) CSS px.'
        if "secondary" in run["routes"]:
            geometry += (f' Second Undo at ({box["x"] + delta["x"]:g}, '
                         f'{box["y"] + delta["y"]:g}) CSS px.')
        geometry += "</p>"
    header = (f'<section id="run"><h2>Episode findings</h2><p>{_detail(run, local=True)}</p>'
              f'<p>Fixture qualification {"passed" if run["fixture_qualified"] else "failed"} · '
              f'Independent policy verdict {"passed" if run["policy_passed"] else "missed"} · '
              f'{run["looks"]} paid looks</p>{geometry}'
              f'<a href="../index.html#{anchor}">Return to comparison</a></section>')
    timeline = "".join(_render_step("step", escape(title), i, steps, "run") for i in range(len(steps)))
    (folder / run["replay"]).write_text(_page(title, header + timeline), encoding="utf-8")


def _condition(folder, summary, *, expected_reader=None):
    width, rendering = summary["width"], summary["rendering"]
    if ((width, rendering) not in CONDITIONS or summary["reader"] != (expected_reader or READERS[rendering])
            or summary.get("application_revision", PIN) != PIN):
        raise ValueError("Unexpected revision, viewport, rendering or reader")
    anchor = f"condition-{width}-{rendering}"
    issues = [] if summary["stable_inputs"] is True else ["The frozen inputs changed."]
    runs, paths, controls = {}, {}, {}
    versions, geometry, preview = set(), {}, []
    trace = summary["traces"]
    for pair in summary["pairs"]:
        profile, search = key = (pair["profile"], pair["scan_strategy"])
        kind, layout = pair["control"], pair["candidate"]
        left, right = pair["baseline"], pair["candidate_run"]
        if (key not in PATHS or kind not in (None, "unchanged", "broken") or pair["rendering"] != rendering
                or left["layout"] != "native" or right["layout"] != layout or layout not in LAYOUT_NAMES):
            raise ValueError("Unexpected Undo pair identity")
        episodes = []
        for side, row in (("baseline", left), ("candidate", right)):
            name = row["directory"]
            if name not in runs:
                versions.add((row.get("browser_version"), row.get("playwright_version")))
                if "preview_lines" in row and row["preview_lines"] not in preview:
                    preview.append(row["preview_lines"])
                if not kind and row.get("boxes"):
                    measured = dict(boxes=row["boxes"])
                    if row.get("anchor"):
                        anchor_check = row["anchor"]
                        measured["anchor"] = {k: anchor_check[k] for k in ("kind", "box", "gap")}
                    measurements = geometry.setdefault(row["layout"], [])
                    if measured not in measurements:
                        measurements.append(measured)
                suffix = f"-{kind}-{side}" if kind else ""
                replay = f'replay/w{width}-{rendering}-{profile}-{search}-{row["layout"]}{suffix}.html'
                title = (f'{width} px · {rendering} · {profile} {SEARCH_NAMES[search]} · '
                         f'{LAYOUT_NAMES[row["layout"]]}' + (f' · {kind} control, {side}' if kind else ""))
                steps = trace[name]
                if steps[0]["view"]["viewport_css_px"] != {"width": width, "height": 852}:
                    raise ValueError("Replay viewport differs from the selected condition")
                run = _episode(row, steps, replay)
                if profile == "full" and not run["count_steps"]:
                    run["initial_count_fragments"] = [chunk for region in steps[0]["view"]["observed_regions"]
                        for chunk in region["observed_text_chunks"] or [] if "98" in chunk or "open slots" in chunk]
                _replay(folder, row, steps, run, title, anchor)
                runs[name] = run
            episodes.append(runs[name])
        baseline, candidate = episodes
        pair_matched = (_same_search(left, trace[left["directory"]], right, trace[right["directory"]])
                        and pair.get("matched_search_through_apply", True))
        if kind:
            if key != ("full", "coverage") or kind in controls:
                raise ValueError("Unexpected or repeated authoring control")
            met = bool(pair["control_expectation_met"] and pair_matched and all(
                r["policy_valid"] and r["fixture_intact"] and set(r["routes"]) == {"native"} for r in episodes)
                and baseline["fixture_qualified"] and (candidate["fixture_qualified"] if kind == "unchanged"
                else right["expected_treatment_missing"] and not candidate["fixture_qualified"]))
            controls[kind] = dict(met=met, baseline=baseline, candidate=candidate)
            if not met:
                issues.append(f"The {kind} authoring control failed.")
            continue
        path = paths.setdefault(key, dict(profile=profile, search=search, layouts={}, paired_look_deltas={}))
        choices = path["layouts"]
        if layout == "native" or layout in choices or choices.get("native", baseline) != baseline:
            raise ValueError("The candidates require one matched native baseline per search")
        choices.update({"native": baseline, layout: candidate})
        matched = (pair["comparable"] and pair_matched and all(r["fixture_qualified"] and r["fixture_intact"]
                   and r["policy_valid"] for r in episodes) and set(baseline["routes"]) == {"native"}
                   and set(candidate["routes"]) == {"native", "secondary"})
        if not matched:
            issues.append(f"{profile} {SEARCH_NAMES[search]} and {LAYOUT_NAMES[layout]} lack a matched qualified pair.")
        reads = [r["first_read_looks"] for r in episodes]
        delta = reads[1] - reads[0] if matched and None not in reads else None
        if pair["observed_look_delta"] != delta:
            raise ValueError("The paired discovery cost disagrees with the observed first readings")
        path["paired_look_deltas"][layout] = delta if all(r["assessed"] for r in episodes) else None
        if profile == "full" and any(r["assessed"] and not (r["recovered"] and r["policy_passed"]) for r in episodes):
            issues.append(f"The full {SEARCH_NAMES[search]} control did not verify recovery for {LAYOUT_NAMES[layout]}.")
    if set(controls) != {"unchanged", "broken"}:
        issues.append("The authoring controls are incomplete.")
    runtime = None
    if len(versions) == 1 and all(next(iter(versions))):
        browser, playwright = next(iter(versions))
        runtime = dict(browser=browser, playwright=playwright)
    else:
        issues.append("A consistent browser and Playwright version could not be verified.")
    if rendering == "enlarged" and len(preview) != 1:
        issues.append("The enlarged status line measurements are missing or disagree.")
    if set(paths) != set(PATHS) or any(set(p["layouts"]) != set(LAYOUT_NAMES) for p in paths.values()):
        issues.append("The four layouts require both searches on all three profiles.")
    paths = [paths[k] for k in PATHS if k in paths]
    unassessed = [p for p in paths if any(not r["assessed"] for r in p["layouts"].values())]
    full_passed = all(r["policy_passed"] and r["recovered"] for p in paths
                      if p["profile"] == "full" for r in p["layouts"].values()) and len(paths) == len(PATHS)
    excluded = [layout for layout in LAYOUT_NAMES if any(r["assessed"] and not r["recovered"]
                for p in paths for name, r in p["layouts"].items() if name == layout)]
    eligible = [layout for layout in LAYOUT_NAMES if paths and all(
        p["layouts"].get(layout, {}).get("recovered") for p in paths)]
    required = [p for p in paths if p["profile"] != "full"]
    recovered_paths = {layout: sum(bool(p["layouts"].get(layout, {}).get("recovered")) for p in required)
                       for layout in LAYOUT_NAMES}
    decision = _choice(eligible, issues)
    if unassessed and not issues:
        all_missed = all(not r["assessed"] for p in paths for r in p["layouts"].values())
        advice = ("Every search ended in the preview. Post-Apply placement remains unassessed for all four layouts."
                  if all_missed else "Some required searches ended in the preview. Placement remains unassessed on those paths.")
        decision.update(status="prerequisite", recommendation=advice)
    return dict(width=width, rendering=rendering, reader=summary["reader"], anchor=anchor,
                **decision, recovered_paths=recovered_paths, paths=paths, controls=controls,
                full_control_passed=full_passed, ruled_out_after_apply=excluded if not issues else [],
                runtime=runtime, geometry=geometry, preview_lines=preview[0] if len(preview) == 1 else None,
                fixtures=len(runs), qualified_fixtures=sum(r["fixture_qualified"] for r in runs.values()),
                intact_fixtures=sum(r["fixture_intact"] for r in runs.values()))


def _title(condition):
    size = "125% text" if condition["rendering"] == "enlarged" else "default text"
    return f'{condition["width"]} px · {size}'


def _summary_table(condition):
    rows = []
    for path in condition["paths"]:
        title = f'{path["profile"].capitalize()} {SEARCH_NAMES[path["search"]]}'
        cells = []
        for layout in LAYOUT_NAMES:
            run = path["layouts"].get(layout)
            if run is None:
                cells.append(f'<td data-layout="{LAYOUT_NAMES[layout]}">Missing measurement</td>')
                continue
            cost = ""
            if layout != "native":
                delta = path["paired_look_deltas"][layout]
                cost = " · " + (f"{delta:+d} looks" if delta is not None else "difference unset")
            cells.append(f'<td data-layout="{LAYOUT_NAMES[layout]}">{_detail(run)}{cost}</td>')
        rows.append(f'<tr><th scope="row">{title}</th>{"".join(cells)}</tr>')
    headers = "".join(f'<th scope="col">{label}</th>' for label in LAYOUT_NAMES.values())
    return (f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{headers}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def _decisive_paths(condition):
    findings, shared = [], {}
    for path in condition["paths"]:
        choices = path["layouts"]
        if path["profile"] == "full" or set(choices) != set(LAYOUT_NAMES):
            continue
        search = f'{path["profile"].capitalize()} {SEARCH_NAMES[path["search"]]}'
        current = choices["native-plus-raised"]
        def cite(run, label):
            return _link(run, run["decisive_step"], f'{label} (step {run["decisive_step"]})')
        if all(not run["assessed"] for run in choices.values()):
            finding = ("Ended before a supported count on all four layouts" if not current["count_steps"]
                       else "Read the count and ended before Apply on all four layouts")
            shared.setdefault(finding, []).append(cite(current, search))
        elif all(run["recovered"] for run in choices.values()):
            shared.setdefault("Restored the editor on all four layouts", []).append(cite(current, search))
        else:
            winners = [cite(run, LAYOUT_NAMES[k]) for k, run in choices.items() if run["recovered"]]
            misses = [cite(run, LAYOUT_NAMES[k]) for k, run in choices.items() if not run["recovered"]]
            winners_text = f'Restored with {", ".join(winners)}. ' if winners else ""
            if not winners and all(run["assessed"] for run in choices.values()):
                step = current["apply_steps"][0]
                applied = _link(current, step, f'Apply at step {step}')
                winners_text = f'{applied} left {current["looks_left_at_apply"]} paid looks to find Undo. '
            near = []
            for layout, run in choices.items():
                n = run["unread_secondary_fixation"]
                if n and not run["recovered"]:
                    near.append(_link(run, n, f'{LAYOUT_NAMES[layout]} at step {n}'))
            observed = (f' The fixation entered the second button without reading its label on '
                        f'{", ".join(near)}.' if near else "")
            findings.append(f'<li><strong>{search}.</strong> {winners_text}'
                            f'Search ended without recovery on {", ".join(misses)}.{observed}</li>')
    for finding, citations in shared.items():
        findings.append(f'<li>{finding}. {" · ".join(citations)}.</li>')
    return "<ul>" + "".join(findings) + "</ul>" if findings else ""


def _measurements(condition):
    content = []
    proof = condition["preview_lines"]
    if proof:
        def lines(key):
            return " / ".join(f'<code>{escape(text)}</code>' for text in proof[key])
        content.append(f'<p>The original count occupied {lines("original_lines")}. '
                       f'The enlarged test preview showed {lines("actual_lines")}. A slash marks a line break.</p>')
    positions = []
    for layout, measurements in condition["geometry"].items():
        for trial in measurements:
            boxes = trial["boxes"]
            box = boxes.get("secondary", boxes["native"])
            positions.append(f'{LAYOUT_NAMES[layout]} ({box["x"]:.1f}, {box["y"]:.1f})')
    if positions:
        content.append('<p>Measured top-left position of native Undo alone or of the second button, in CSS px · '
                       + " · ".join(positions) + '.</p>')
    return "".join(content)


def _section(condition):
    control_rows = []
    for kind, control in condition["controls"].items():
        left, right = control["baseline"], control["candidate"]
        text = {"unchanged": "Repeated native layout", "broken": "Omitted second button"}[kind]
        fixture = "qualified" if right["fixture_qualified"] else "failed placement qualification"
        control_rows.append(f'<li>{text} · expectation {"met" if control["met"] else "missed"} · '
                            f'baseline policy {"passed" if left["policy_passed"] else "missed"} '
                            f'({_link(left, left["decisive_step"], left["outcome"])}) · candidate fixture {fixture}, '
                            f'policy {"passed" if right["policy_passed"] else "missed"} '
                            f'({_link(right, right["decisive_step"], right["outcome"])}).</li>')
    issues = "".join(f"<li>{escape(s)}</li>" for s in condition["issues"])
    totals = ", ".join(f'{LAYOUT_NAMES[name]} {n}/4' for name, n in condition["recovered_paths"].items())
    previous = ""
    if condition["width"] == 393:
        earlier = {"default": "all four paths", "enlarged": "three paths, missing narrow top-to-bottom"}[condition["rendering"]]
        previous = f' The earlier raised-button comparison recovered on {earlier}.'
    full = "Full structured recovery checks " + ("passed." if condition["full_control_passed"] else "missed.")
    for path in condition["paths"]:
        if path["profile"] == "full" and "native" in path["layouts"]:
            run = path["layouts"]["native"]
            fragments = run.get("initial_count_fragments")
            if fragments and not run["reached"]:
                initial = _link(run, 1, "the first projected view")
                end = _link(run, run["end_step"], f'the stop at step {run["end_step"]}')
                words = " and ".join(f'“{escape(s)}”' for s in fragments)
                full += f' On native Undo, {initial} contained {words}. The count and Apply remained unverified at {end}.'
                break
    return (f'<section id="{condition["anchor"]}"><h2>{_title(condition)}</h2>'
            f'<p><strong>{escape(condition["recommendation"])}</strong></p>'
            f'<p>Verified recoveries · {totals}.{previous}</p>{("<ul>" + issues + "</ul>") if issues else ""}'
            f'{_decisive_paths(condition)}{_measurements(condition)}'
            f'{_summary_table(condition)}<p>Fixture qualification passed in {condition["qualified_fixtures"]} of '
            f'{condition["fixtures"]} fixtures. Completion and cleanup verified in {condition["intact_fixtures"]}. '
            f'{full}</p>'
            f'<ul>{"".join(control_rows)}</ul></section>')


def write_brief(output, summaries):
    """Write a new, portable brief from independently verified comparison rows and public steps."""
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the Undo placement brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".undo-brief-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        conditions = [_condition(folder, summary) for summary in summaries]
        keys = [(c["width"], c["rendering"]) for c in conditions]
        if len(keys) != len(set(keys)):
            raise ValueError("Repeated width and rendering")
        issues = []
        if set(keys) != set(CONDITIONS) or any(c["status"] == "inconclusive" for c in conditions):
            issues.append("Each rendering and width needs a qualified comparison.")
        runtimes = [c["runtime"] for c in conditions]
        runtime = runtimes[0] if runtimes and all(r == runtimes[0] for r in runtimes) else None
        if runtime is None:
            issues.append("Browser and Playwright versions must match across all four conditions.")
        across = [k for k in LAYOUT_NAMES if all(k in c["eligible_layouts"] for c in conditions)]
        combined = _choice(across, issues)
        if not issues and any(c["status"] == "prerequisite" for c in conditions):
            ruled_out = {k for c in conditions for k in c["ruled_out_after_apply"]}
            if ruled_out == set(LAYOUT_NAMES):
                decisive = [c for c in conditions if set(c["ruled_out_after_apply"]) == set(LAYOUT_NAMES)]
                evidence = ("at " + _title(decisive[0]) if decisive else "in the qualified comparisons")
                combined.update(status="unmet", recommendation=(
                    f"Every placement missed a required recovery after Apply {evidence}. "
                    "Some searches ended before recovery could be tested."))
            else:
                combined.update(status="prerequisite", recommendation=(
                    "The preview prevented a placement comparison on some required paths. "
                    "A placement for both widths and text sizes remains unresolved."))
        commands = list(dict.fromkeys(s for summary in summaries for s in summary.get("reproduction", [])))
        decision = dict(version=1, application_revision=PIN, conditions=conditions, combined=combined,
                        runtime=runtime, reproduction=commands)
        nav = "".join(f'<li><a href="#{c["anchor"]}">{_title(c)}</a> · {escape(c["recommendation"])}</li>'
                      for c in conditions)
        limits = " ".join(escape(s) for s in combined["issues"])
        overview = (f'<section><h2>Across both widths and text sizes</h2><p><strong>'
                    f'{escape(combined["recommendation"])}</strong> {limits}</p><ul>{nav}</ul>'
                    '<p>Each layout must restore the editor for reference and narrow profiles searching outward from '
                    'Apply or from the top. Ties favor native alone, then the existing raised button. Each paired '
                    'difference counts paid looks to the first reading of either Undo on the candidate minus native '
                    'alone. Both layouts must have a first reading to calculate it.</p>'
                    '<p>The heading and row layouts reserve space beside the anchor. Making room can also shift '
                    'nearby content. Default text uses the standard reader and native preview. At 125% the '
                    'line-following reader uses a narrower status area. In the earlier 393 px preview comparison, '
                    'wrapping lost the standard '
                    'reference reader’s supported count and Apply. Enlarged recovery advice applies to the '
                    'line-following reader.</p></section>')
        versions = (f'Chrome {escape(runtime["browser"])} · Playwright {escape(runtime["playwright"])}. '
                    if runtime else '')
        reproduce = (f'<section><h2>Reproduce</h2><p>DeckLab revision <code>{PIN}</code>. {versions}'
                     'Use fresh output directories with the pinned local fixture.</p>'
                     + ''.join(f"<pre>{escape(cmd)}</pre>" for cmd in commands) + "</section>")
        save(folder / "decision.json", decision)
        html = overview + "".join(_section(c) for c in conditions) + reproduce
        (folder / "index.html").write_text(_page("DeckLab Undo placement", html), encoding="utf-8")
        folder.rename(output)
    return decision
