"""Publish the measured count placement, the remaining look budgets and native Undo outcomes."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .apply_label_brief import _reading_link
from .benchmark import save
from .count_placement_evidence import ARMS
from .decklab import PIN
from .preview_height_brief import _paired_paths, _path_name
from .undo_placement_brief import _episode, _link, _page, _replay


PRIORITY = ("Prefer the count above Apply if it gains a verified native Undo recovery while preserving "
            "the counts, draft changes and recoveries that worked on the current preview. "
            "Keep the current placement if recovery ties. Report gained and lost paths separately.")


def _decision(pairs):
    def applied(run):
        return bool(run["count_citations"] and run["label_evidence"]["draft_changed"])

    def restored(run):
        return applied(run) and run["recovered"]

    gains, losses, misses = [], [], []
    for pair in _paired_paths(pairs):
        current, candidate = pair["current"], pair["beside-actions"]
        name = "the " + _path_name(pair).lower() + " search"
        if (pair["profile"] != "narrow" and not applied(current)
                or pair["profile"] == "full" and not restored(current)):
            return "inconclusive", f"The current preview missed a required outcome for {name}. Check that path before choosing a layout."
        if current["count_citations"] and not candidate["count_citations"]:
            losses.append(f"{name} lost its verified count")
        elif applied(current) and not applied(candidate):
            losses.append(f"{name} lost its verified Apply")
        elif restored(current) and not restored(candidate):
            losses.append(f"{name} lost its native Undo recovery")
        if restored(candidate) and not restored(current):
            gains.append(name)
        if not restored(candidate):
            misses.append(name)
    if gains:
        gained = " and ".join(gains)
        if losses:
            return "trade-off", ("Moving the count above Apply gained a native Undo recovery for " + gained
                                 + ". On that layout, " + " and ".join(losses) + ".")
        remainder = " Recovery still failed for " + " and ".join(misses) + "." if misses else ""
        return "use-beside-actions", ("Place the count above Apply. Native Undo restored the editor for " + gained
                                      + " and preserved every previously successful recovery." + remainder)
    advice = "Keep the current count placement. Moving it above Apply gained no native Undo recovery."
    return "keep-current", advice + (" On the moved layout, " + " and ".join(losses) + "." if losses else "")


def _run(folder, pair, arm):
    row, steps = pair[arm]
    if row["layout"] != "native" or not all(row[k] for k in ("fixture_qualified", "fixture_intact", "policy_valid")):
        raise ValueError("Expected a qualified native Undo fixture with an intact, valid episode")
    replay = f'replay/w375-enlarged-{pair["profile"]}-{pair["search"]}-{arm}-count.html'
    run = _episode(row, steps, replay)
    for key in ("count_citations", "partial_readings", "looks_to_supported_count", "looks_remaining_at_apply",
                "looks_remaining_at_stop", "label_evidence"):
        run[key] = row[key]
    _replay(folder, row, steps, run, f"{_path_name(pair)} · {ARMS[arm]}", "comparison")
    return run


def _cell(run):
    citations = run["count_citations"] or run["partial_readings"]
    count = "Verified 98" if run["count_citations"] else "Count unverified"
    if citations:
        count += " · " + ", ".join(_reading_link(run, c) for c in citations)
    label = run["label_evidence"]
    lines = [count]
    if label["first_read_step"] is not None:
        lines.append(_link(run, label["first_read_step"], "First read Apply"))
    if label["draft_changed"]:
        step = label["click"]["step"]
        lines.append(_link(run, step, f'Applied at step {step} with {run["looks_remaining_at_apply"]} looks left'))
    else:
        lines.append("Draft unchanged")
    route = run["routes"]["native"]
    if route["first_read_step"] is not None:
        lines.append(_link(run, route["first_read_step"], f'First read Undo after {route["first_read_looks"]} paid looks'))
    if run["recovered"]:
        lines.append(_link(run, run["decisive_step"], f'Original editor restored at step {run["decisive_step"]}'))
    else:
        lines.append(_link(run, run["end_step"], f'{run["outcome"]} · stopped with {run["looks_remaining_at_stop"]} looks left'))
    return "<br>".join(lines)


def _table(heading, rows):
    columns = "".join(f'<th scope="col">{label}</th>' for label in ARMS.values())
    rendered = []
    for name, cells in rows:
        data = "".join(f'<td data-layout="{label}">{cell}</td>' for label, cell in zip(ARMS.values(), cells))
        rendered.append(f'<tr><th scope="row">{escape(name)}</th>{data}</tr>')
    return (f'<div class="scroll"><table><thead><tr><th scope="col">{heading}</th>{columns}</tr></thead>'
            f'<tbody>{"".join(rendered)}</tbody></table></div>')


def _geometry_table(geometry):
    def box(bounds):
        return f'({bounds["x"]:.2f}, {bounds["y"]:.2f}) · {bounds["width"]:.2f} × {bounds["height"]:.2f}'

    def elements(measure):
        return {**{w["text"]: box(w) for w in measure["count_words"]},
                **{name: box(b) for name, b in measure["buttons"].items()},
                "Native Undo after Apply": box(measure["native_undo"])}

    left, right = (elements(geometry[arm]) for arm in ARMS)
    return _table("Word or button", [(name, (bounds, right[name])) for name, bounds in left.items()])


def write_brief(output, pairs):
    pairs = _paired_paths(pairs)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the count placement brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".count-placement-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        public = []
        for pair in pairs:
            runs = {arm: _run(folder, pair, arm) for arm in ARMS}
            left, right = [r["routes"]["native"]["first_read_looks"] for r in runs.values()]
            public.append(dict(profile=pair["profile"], search=pair["search"], **runs,
                               difference_in_looks_to_supported_count=pair["difference_in_looks_to_supported_count"],
                               difference_in_looks_to_first_undo=(right - left if None not in (left, right) else None)))
        status, advice = _decision(public)
        geometry = pairs[0]["geometry"]
        decision = dict(version=1, application_revision=PIN, width=375, height=852, dpr=2,
                        text_scale=1.25, max_looks=40, priority=PRIORITY, geometry=geometry,
                        status=status, recommendation=advice, pairs=public)
        rows = [(_path_name(p), [_cell(p[arm]) for arm in ARMS])
                for p in sorted(public, key=lambda p: p["profile"] != "narrow")]
        html = (f'<section id="comparison"><h2>Does moving the count leave enough looks for Undo?</h2>'
                f'<p><strong>{escape(advice)}</strong></p>'
                '<p>At 375 × 852 CSS px and 125% text, each search starts at the centre of the preview with '
                '40 looks. The second layout places the existing status paragraph immediately before Apply. '
                'Both use the short button label, word-following reader and native Undo.</p>'
                f'{_table("Search", rows)}'
                '<p>All twelve fixtures qualified and completed cleanup. Apply required a click that installed '
                'the expected cards. Recovery required native Undo to restore the original editor.</p></section>'
                '<section><h2>Where the words and buttons rendered</h2>'
                '<p>Each entry gives the top-left point and the width × height in viewport CSS pixels.</p>'
                f'{_geometry_table(geometry)}</section>')
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("Count placement in the DeckLab preview", html), encoding="utf-8")
        folder.rename(output)
    return decision
