"""Publish the measured Apply label comparison and its projected browser episodes."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .apply_label_evidence import ARMS
from .benchmark import save
from .decklab import PIN
from .preview_height_brief import _paired_paths, _path_name
from .undo_placement_brief import _episode, _link, _page, _replay


PRIORITY = ("Prefer Apply if it gains both narrow paths to a verified draft change "
            "and preserves the verified count and draft change on both reference and full structured searches.")


def _decision(pairs):
    def applied(pair, arm):
        run = pair[arm]
        return bool(run["count_citations"] and run["label_evidence"]["draft_changed"])

    controls = [p for p in pairs if p["profile"] != "narrow"]
    for arm in ARMS:
        missing = [_path_name(p) for p in controls if not applied(p, arm)]
        if missing:
            return ("inconclusive", f'“{ARMS[arm]}” missed a verified count or draft change for '
                    + " and ".join(missing) + ". Check those controls before choosing a label.")
    narrow = [p for p in pairs if p["profile"] == "narrow"]
    gains = [_path_name(p) for p in narrow if applied(p, "short") and not applied(p, "ordinary")]
    if len(gains) == 2:
        return ("use-short", "Use “Apply” in this enlarged preview. Both narrow searches gained a verified "
                "draft change after reading the count. Reference and full structured searches kept theirs.")
    if gains:
        return ("partial-gain", f'“Apply” gained a verified draft change for {gains[0]}. '
                "The requirement calls for gains on both narrow searches.")
    return ("keep-ordinary", "Keep “Use this draft”. Shortening the label gained no narrow path "
            "to a verified draft change.")


def _run(folder, pair, arm):
    row, steps = pair[arm]
    if not all(row[key] for key in ("fixture_qualified", "fixture_intact", "policy_valid")):
        raise ValueError("Expected a qualified, intact fixture with a valid policy episode")
    name = f'w375-enlarged-{pair["profile"]}-{pair["search"]}-{arm}-label.html'
    run = _episode(row, steps, f"replay/{name}")
    for key in ("count_citations", "partial_readings", "looks_remaining_at_apply",
                "looks_remaining_at_stop", "label_evidence"):
        run[key] = row[key]
    _replay(folder, row, steps, run, f'{_path_name(pair)} · {ARMS[arm]}', "comparison")
    return run


def _reading_link(run, citation):
    words = " · ".join(citation["chunks"])
    return _link(run, citation["step"], f'“{words}” (step {citation["step"]})')


def _cell(run):
    citations = run["count_citations"] or run["partial_readings"]
    count = "Count 98 verified" if run["count_citations"] else "Count unverified"
    if citations:
        count += " from " + ", ".join(_reading_link(run, c) for c in citations)
    label = run["label_evidence"]
    observations = label["observations"]
    if observations:
        first = label["first_read_step"]
        observed = observations[-1]
        reading = "Button read as " + _reading_link(run, observed)
        if first is not None and first != observed["step"]:
            reading += ". " + _link(run, first, f"First recognized at step {first}")
    else:
        reading = "No button text read"
    click = label["click"]
    if click:
        recipient = _link(run, click["step"], f'Click reached the draft button (step {click["step"]})')
    else:
        recipient = "No Apply click"
    if label["draft_changed"]:
        change = f'Draft change verified · {run["looks_remaining_at_apply"]} looks left at Apply'
    else:
        stop = _link(run, run["end_step"], f'Stopped with {run["looks_remaining_at_stop"]} looks left')
        change = f"Draft unchanged · {stop}"
    lines = [count, reading, recipient, change]
    if run["assessed"]:
        lines.append(_link(run, run["decisive_step"], run["outcome"]))
    return "<br>".join(lines)


def write_brief(output, pairs):
    """Write one replay per qualified fixture and the cited outcomes for all six pairs."""
    pairs = _paired_paths(pairs)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the Apply label brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".apply-label-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        public = []
        for pair in pairs:
            runs = {arm: _run(folder, pair, arm) for arm in ARMS}
            public.append(dict(profile=pair["profile"], search=pair["search"], **runs,
                               difference_in_looks_to_actionable_label=pair["difference_in_looks_to_actionable_label"]))
        status, advice = _decision(public)
        geometry = pairs[0]["geometry"]
        decision = dict(version=1, application_revision=PIN, width=375, height=852, dpr=2,
                        text_scale=1.25, max_looks=40, geometry=geometry, priority=PRIORITY,
                        status=status, recommendation=advice, pairs=public)
        headings = "".join(f'<th scope="col">{label}</th>' for label in ARMS.values())
        rows = []
        for pair in sorted(public, key=lambda p: p["profile"] != "narrow"):
            cells = "".join(f'<td data-layout="{label}">{_cell(pair[arm])}</td>' for arm, label in ARMS.items())
            rows.append(f'<tr><th scope="row">{_path_name(pair)}</th>{cells}</tr>')
        button = geometry["apply_button"]
        html = (f'<section id="comparison"><h2>Can the last narrow look lead to Apply?</h2>'
                f'<p><strong>{escape(advice)}</strong></p>'
                '<p>At 375 × 852 CSS px and 125% text, the word-following reader starts at the centre with '
                '40 looks. Both labels use the same recognition rule. The count stays on one line and native '
                f'Undo stays in place. The button measures {button["width"]:g} × {button["height"]:g} CSS px '
                f'at ({button["x"]:g}, {button["y"]:g}) in both previews.</p>'
                '<p>The words below link to the projected readings. A verified draft change requires the '
                'click to reach the preview button and the editor to contain the expected cards.</p>'
                f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{headings}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
                f'<p>All {len(public) * len(ARMS)} fixtures qualified and completed cleanup.</p></section>')
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("Apply in the enlarged DeckLab preview", html), encoding="utf-8")
        folder.rename(output)
    return decision
