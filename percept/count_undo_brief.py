"""Publish the three Undo placements on the enlarged count-above-Apply preview."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .apply_label_brief import _reading_link
from .benchmark import save
from .count_undo_evidence import LAYOUTS, decision
from .decklab import PIN
from .preview_height_brief import _paired_paths
from .undo_placement_brief import LAYOUT_NAMES, _episode, _link, _page, _replay


PRIORITY = ("Restore the original editor on both outward searches and both searches from the top, "
            "with both full structured controls recovering. Prefer native alone when it qualifies, "
            "then the existing raised placement. Compare reading costs separately.")


def _name(path):
    profile = "Full structured" if path["profile"] == "full" else path["profile"].capitalize()
    search = "outward from Apply" if path["search"] == "coverage" else "from the top"
    return f"{profile}, {search}"


def _public_path(folder, pair):
    path = {key: pair[key] for key in ("profile", "search", "difference_in_looks_to_first_undo")}
    for layout in LAYOUTS:
        row, steps = pair[layout]
        if row["layout"] != layout or not all(row[k] for k in ("fixture_qualified", "fixture_intact", "policy_valid")):
            raise ValueError("Each reported placement requires its own intact, qualified fixture and valid episode")
        replay = f'replay/w375-enlarged-{path["profile"]}-{path["search"]}-{layout}.html'
        run = _episode(row, steps, replay)
        for key in ("count_citations", "label_evidence", "looks_remaining_at_stop"):
            run[key] = row[key]
        _replay(folder, row, steps, run, f'{_name(path)} · {LAYOUT_NAMES[layout]}', "comparison")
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


def write_brief(output, pairs):
    """Write one public replay per qualified fixture and a linked decision for the six paths."""
    pairs = _paired_paths(pairs)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the Undo placement brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".count-undo-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        paths = [_public_path(folder, pair) for pair in pairs]
        geometry = pairs[0]["geometry"]
        result = dict(version=1, application_revision=PIN, width=375, height=852, text_scale=1.25, dpr=2,
                      max_looks=40, reader="word-following", apply_label="short", count_placement="beside-actions",
                      priority=PRIORITY, pairs=paths, geometry=geometry, **decision(paths))
        totals = []
        for layout in LAYOUTS:
            outcomes = [p[layout]["recovered"] for p in paths if p["profile"] != "full"]
            controls = [p[layout]["recovered"] for p in paths if p["profile"] == "full"]
            totals.append(f"<li>{LAYOUT_NAMES[layout]} · {sum(outcomes)}/4 required paths and "
                          f"{sum(controls)}/2 full structured controls restored the editor.</li>")
        runs = [p[layout] for p in paths for layout in LAYOUTS]
        html = (f'<section id="comparison"><h2>Which Undo placement preserves all four recovery paths?</h2>'
                f'<p><strong>{escape(result["recommendation"])}</strong></p><ul>{"".join(totals)}</ul>'
                f'<p>{PRIORITY}</p>{_decisive_paths(paths)}{_reading_costs(paths)}</section>'
                '<section><h2>From the count to the recovery click</h2>'
                '<p>Each path used the same count above Apply, short button label, word-following reader and '
                '40-look budget at 375 × 852 CSS px and 125% text. The preview citations open the shared '
                'search on native alone. Each placement links to its own recovery click or final stop.</p>'
                f'{_search_table(paths)}<p>Paid looks count from the start of the preview to the first reading '
                'of either Undo. A difference requires a reading on both layouts.</p></section>'
                '<section><h2>Measured Undo controls</h2><p>Top-left point and width × height in viewport CSS pixels '
                f'after Apply.</p>{_measurements(geometry)}'
                f'<p>All {len(runs)} fixtures qualified and completed cleanup. Independent policy verdicts passed '
                f'in {sum(r["policy_passed"] for r in runs)} of {len(runs)} episodes. The fixture separately '
                'exercised each installed Undo and checked the original editor contents.</p>'
                f'<p>DeckLab revision <code>{PIN}</code>.</p></section>')
        save(folder / "decision.json", result)
        (folder / "index.html").write_text(_page("Undo with the enlarged count above Apply", html), encoding="utf-8")
        folder.rename(output)
    return result
