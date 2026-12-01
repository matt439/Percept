"""Publish the three Undo placements on the enlarged count-above-Apply preview."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .apply_label_brief import _reading_link
from .benchmark import save
from .core import Box, visual_fields
from .count_undo_evidence import LAYOUTS, decision
from .decklab import PIN
from .demo import BASELINE, NARROW, load_persona
from .preview_height_brief import _paired_paths
from .step_evidence import _accepted
from .undo_placement_brief import LAYOUT_NAMES, _choice, _episode, _link, _page, _replay


PRIORITY = ("Restore the original editor on both outward searches and both searches from the top, "
            "with both full structured controls recovering. Prefer native alone when it qualifies, "
            "then the existing raised placement. Compare reading costs separately.")


def _name(path):
    profile = "Full structured" if path["profile"] == "full" else path["profile"].capitalize()
    search = "outward from Apply" if path["search"] == "coverage" else "from the top"
    return f"{profile}, {search}"


def _unread_undo(row, steps, run, profile):
    """Locate the last acquired reading field to cross a measured Undo word."""
    words = {route: Box(**box) for route, box in row["undo_words"].items()}
    aperture = load_persona(NARROW if profile == "narrow" else BASELINE)["enforced_sensor"]["field"]["aperture"]
    applied = run["apply_steps"][0]
    final = None
    for index in range(len(steps) - 1, applied - 1, -1):
        # A constrained reader can acquire the editor's words only in the view after a paid look.
        if profile != "full" and not _accepted(steps[index - 1], "look"):
            continue
        view = steps[index]["view"]
        fixation = view["fixation_css_px"]
        _, field = visual_fields(Box(0, 0, **view["viewport_css_px"]), (fixation["x"], fixation["y"]),
                                 aperture, profile == "full")
        current = dict(step=index + 1, fixation_css_px=fixation, reading_field_css_px=vars(field))
        if final is None:
            final = current
        for route, word in words.items():
            if field.overlaps(word):
                name = _route_name(row["layout"], route)
                covered = field.intersection(word)
                description = (f'The last reading field to reach {name} Undo covered {covered.width:.2f} × '
                               f'{covered.height:.2f} of its {word.width:.2f} × {word.height:.2f} px word')
                return dict(current, kind="undo-word-overlap", route=route, word_css_px=vars(word),
                            description=description)
    if final:
        pt = final["fixation_css_px"]
        return dict(final, kind="undo-outside-search", description=(
            f'The search ended at ({pt["x"]:.2f}, {pt["y"]:.2f}) without a reading field reaching an Undo word'))
    return dict(kind="no-look-after-apply", step=applied, description="The search applied the draft and took no further look")


def _miss_evidence(row, steps, run, profile):
    if not run["count_steps"]:
        readings = row["partial_readings"]
        last = readings[-1] if readings else None
        finding = dict(kind="count", step=last["step"] if last else run["end_step"],
                       description=("Count unverified after reading “" + " · ".join(last["chunks"]) + "”"
                                    if last else "Search stopped without a verified count"))
    elif not run["apply_steps"]:
        finding = dict(kind="apply", step=run["end_step"], description="Search verified the count and stopped before Apply")
    elif run["first_read_looks"] is not None:
        step = min(r["first_read_step"] for r in run["routes"].values() if r["first_read_step"] is not None)
        finding = dict(kind="activation", step=step, description="The policy read Undo and ended without restoring the editor")
    else:
        finding = _unread_undo(row, steps, run, profile)
    finding["href"] = f'{run["replay"]}#step-{finding["step"]}'
    return finding


def _public_path(folder, pair, width=375, anchor="comparison"):
    path = {key: pair[key] for key in ("profile", "search", "difference_in_looks_to_first_undo")}
    for layout in LAYOUTS:
        row, steps = pair[layout]
        if row["layout"] != layout or not all(row[k] for k in ("fixture_qualified", "fixture_intact", "policy_valid")):
            raise ValueError("Each reported placement requires its own intact, qualified fixture and valid episode")
        if steps[0]["view"]["viewport_css_px"] != {"width": width, "height": 852}:
            raise ValueError("Replay viewport differs from the reported width")
        replay = f'replay/w{width}-enlarged-{path["profile"]}-{path["search"]}-{layout}.html'
        run = _episode(row, steps, replay)
        for key in ("count_citations", "label_evidence", "looks_remaining_at_stop"):
            run[key] = row[key]
        if not run["recovered"]:
            run["miss_evidence"] = _miss_evidence(row, steps, run, pair["profile"])
        _replay(folder, row, steps, run, f'{width} px · {_name(path)} · {LAYOUT_NAMES[layout]}', anchor)
        path[layout] = run
    raised, heading = (path[k]["first_read_looks"] for k in ("native-plus-raised", "native-plus-heading"))
    path["heading_minus_raised_looks"] = heading - raised if None not in (raised, heading) else None
    return path


def _route_name(layout, route):
    return "native" if route == "native" else {"native-plus-raised": "raised", "native-plus-heading": "heading"}[layout]


def _recovery(run, layout):
    lines = []
    if run["assessed"]:
        for route, record in run["routes"].items():
            name = _route_name(layout, route).capitalize()
            n = record["first_read_step"]
            lines.append(f"{name} unread" if n is None else _link(
                run, n, f'{name} read at step {n} ({record["first_read_looks"]} paid looks)'))
    if run["recovered"]:
        route = _route_name(layout, run["actual_route"])
        step = run["decisive_step"]
        lines.append(_link(run, step, f"Clicked {route} Undo at step {step} and restored the editor"))
    else:
        miss = run["miss_evidence"]
        lines.append(_link(run, miss["step"], f'{miss["description"]} at step {miss["step"]}'))
        step = run["end_step"]
        lines.append(_link(run, step, f'{run["outcome"]} · stopped at step {step} with {run["looks_remaining_at_stop"]} looks left'))
    return "<br>".join(lines)


def _search_table(paths):
    rows = []
    for path in paths:
        baseline = path["native"]
        count = ", ".join(_reading_link(baseline, c) for c in baseline["count_citations"]) or "Count unverified"
        apply = (_link(baseline, baseline["apply_steps"][0],
                       f'Applied with {baseline["looks_left_at_apply"]} looks left')
                 if baseline["apply_steps"] else "Stopped before Apply")
        cells = []
        for layout in LAYOUTS:
            details = _recovery(path[layout], layout)
            if layout != "native":
                delta = path["difference_in_looks_to_first_undo"][layout]
                cost = f"{delta:+d} looks vs native alone" if delta is not None else "Difference vs native alone unset"
                details += f"<small>{cost}</small>"
            cells.append(f'<td data-layout="{LAYOUT_NAMES[layout]}">{details}</td>')
        rows.append(f'<tr><th scope="row">{_name(path)}<br><small>{count}<br>{apply}</small></th>{"".join(cells)}</tr>')
    headers = "".join(f'<th scope="col">{LAYOUT_NAMES[layout]}</th>' for layout in LAYOUTS)
    return (f'<div class="scroll"><table><thead><tr><th scope="col">Search and matched preview</th>{headers}</tr>'
            f'</thead><tbody>{"".join(rows)}</tbody></table></div>')


def _reading_costs(paths):
    findings = []
    for path in paths:
        if path["profile"] == "full":
            continue
        delta = path["heading_minus_raised_looks"]
        if delta is None or delta == 0:
            continue
        links = []
        for layout in ("native-plus-raised", "native-plus-heading"):
            run = path[layout]
            step = min(r["first_read_step"] for r in run["routes"].values() if r["first_read_step"] is not None)
            links.append(_link(run, step, f'{LAYOUT_NAMES[layout]} at {run["first_read_looks"]}'))
        faster = "heading" if delta < 0 else "raised"
        findings.append(f'<li>{_name(path)} · the {faster} layout saved {abs(delta)} paid looks to first read '
                        f'Undo ({", ".join(links)}).</li>')
    return "<ul>" + "".join(findings) + "</ul>" if findings else ""


def _decisive_paths(paths):
    findings = []
    for path in paths:
        raised, heading = (path[layout] for layout in ("native-plus-raised", "native-plus-heading"))
        if path["profile"] == "full" or raised["recovered"] == heading["recovered"]:
            continue
        results = []
        for layout, run in (("native-plus-raised", raised), ("native-plus-heading", heading)):
            step = run["decisive_step"]
            result = f'{LAYOUT_NAMES[layout]} · {run["outcome"]} at step {step}'
            results.append(_link(run, step, result))
            near = run["unread_secondary_fixation"]
            if near is not None:
                name = _route_name(layout, "secondary")
                results.append(_link(run, near, f'Fixation inside the unread {name} button at step {near}'))
        findings.append(f'<li>{_name(path)} · {" · ".join(results)}.</li>')
    return "<ul>" + "".join(findings) + "</ul>" if findings else ""


def _box(box):
    return f'({box["x"]:.2f}, {box["y"]:.2f}), {box["width"]:.2f} × {box["height"]:.2f}'


def _measurements(geometry):
    rows = []
    for layout in LAYOUTS:
        boxes = geometry[layout]["boxes"]
        values = [f'Native Undo {_box(boxes["native"])}']
        if "secondary" in boxes:
            name = _route_name(layout, "secondary").capitalize()
            values.append(f'{name} Undo {_box(boxes["secondary"])}')
        rows.append(f'<li>{LAYOUT_NAMES[layout]} · {" · ".join(values)}</li>')
    return "<ul>" + "".join(rows) + "</ul>"


def _condition(folder, width, pairs):
    pairs = _paired_paths(pairs)
    anchor = f"width-{width}"
    paths = [_public_path(folder, pair, width, anchor) for pair in pairs]
    runs = [p[layout] for p in paths for layout in LAYOUTS]
    totals = {}
    for layout in LAYOUTS:
        totals[layout] = dict(
            constrained=sum(p[layout]["recovered"] for p in paths if p["profile"] != "full"),
            full=sum(p[layout]["recovered"] and p[layout]["policy_passed"] for p in paths if p["profile"] == "full"))
    geometry = pairs[0]["geometry"]
    native = pairs[0]["native"][0]
    return dict(width=width, anchor=anchor, pairs=paths, geometry=geometry, recovery_totals=totals,
                runtime=dict(browser=native["browser_version"], playwright=native["playwright_version"]),
                fixtures=len(runs), policy_passes=sum(r["policy_passed"] for r in runs), **decision(paths))


def _section(condition):
    width, paths = condition["width"], condition["pairs"]
    totals = [f'<li>{LAYOUT_NAMES[layout]} · {total["constrained"]}/4 required paths and '
              f'{total["full"]}/2 full structured controls restored the editor.</li>'
              for layout, total in condition["recovery_totals"].items()]
    return (f'<section id="{condition["anchor"]}"><h2>{width} × 852 CSS px</h2>'
            f'<p><strong>{escape(condition["recommendation"])}</strong></p><ul>{"".join(totals)}</ul>'
            f'{_decisive_paths(paths)}{_reading_costs(paths)}'
            '<h3>From the count to the recovery click</h3>'
            '<p>The three layouts matched from the first look through Apply or the final stop in the preview. '
            'The count citations open that search on native alone. Each placement links to its own recovery or missed step.</p>'
            f'{_search_table(paths)}<details><summary>Measured Undo controls and fixture checks</summary>'
            f'<p>Top-left point and width × height after Apply, in viewport CSS pixels.</p>{_measurements(condition["geometry"])}'
            f'<p>All {condition["fixtures"]} fixtures qualified and completed cleanup. Independent policy verdicts passed '
            f'in {condition["policy_passes"]} episodes. The fixture separately exercised each installed Undo '
            'and checked the original editor contents.</p></details></section>')


def _write(output, by_width):
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the Undo placement brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".count-undo-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        conditions = [_condition(folder, width, pairs) for width, pairs in by_width.items()]
        result = dict(application_revision=PIN, height=852, text_scale=1.25, dpr=2, max_looks=40,
                      reader="word-following", apply_label="short", count_placement="beside-actions", priority=PRIORITY)
        if len(conditions) == 1:
            result.update(version=1, **conditions[0])
            heading = "Which Undo placement preserves all four recovery paths?"
            summary = ""
        else:
            eligible = [layout for layout in LAYOUTS if all(layout in c["eligible_layouts"] for c in conditions)]
            issues = [f'{c["width"]} px · {issue}' for c in conditions for issue in c["issues"]]
            if conditions[0]["runtime"] != conditions[1]["runtime"]:
                issues.append("The browser or Playwright version differs between widths.")
            result.update(version=2, widths=list(by_width), conditions=conditions, **_choice(eligible, issues))
            heading = "Which Undo placement preserves recovery at both widths?"
            summary = f'<p><strong>{escape(result["recommendation"])}</strong></p>'
            for issue in issues:
                summary += f'<p>{escape(issue)}</p>'
            nav = "".join(f'<li><a href="#{c["anchor"]}">{c["width"]} px</a> · {escape(c["recommendation"])}</li>'
                          for c in conditions)
            summary += f'<ul>{nav}</ul>'
        html = (f'<section id="comparison"><h2>{heading}</h2>{summary}<p>{PRIORITY}</p>'
                '<p>Each search started at the viewport centre with the count above the short Apply button, '
                '125% text, the word-following reader and 40 paid looks. A difference in looks to first '
                'reading requires both layouts to have revealed Undo.</p>'
                f'<p>DeckLab revision <code>{PIN}</code>.</p></section>'
                + "".join(_section(c) for c in conditions))
        save(folder / "decision.json", result)
        (folder / "index.html").write_text(_page("Undo with the enlarged count above Apply", html), encoding="utf-8")
        folder.rename(output)
    return result


def write_brief(output, pairs):
    """Write the original single-width report at 375 px."""
    return _write(output, {375: pairs})


def write_width_brief(output, by_width):
    """Choose among layouts that meet the six recovery requirements at each measured width."""
    if set(by_width) != {375, 393}:
        raise ValueError("The combined decision requires the 375 and 393 px comparisons")
    return _write(output, {width: by_width[width] for width in (375, 393)})
