"""Export the source-checked count readings and native Apply results for both readers."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .decklab import PIN
from .preview_height_brief import _applied, _cell, _paired_paths, _path_name
from .undo_placement_brief import _condition, _episode, _link, _page, _replay, _section


CURRENT = "follow-line"
PROPOSED = "word-following"
READERS = {CURRENT: "Current line reader", PROPOSED: "Individual-word reader"}


def placement_eligible(pairs):
    pairs = _paired_paths(pairs)
    return (all(_applied(pair, PROPOSED) for pair in pairs)
            and all(_applied(pair, CURRENT) for pair in pairs if pair["profile"] != "narrow"))


def _reader_decision(pairs):
    if placement_eligible(pairs):
        return ("ready", "The individual-word reader verified the count and reached Apply on both narrow "
                "searches. Reference and full structured searches also kept their verified Apply.")
    controls = [p for p in pairs if p["profile"] != "narrow" and not _applied(p, CURRENT)]
    if controls:
        names = ", ".join(_path_name(p) for p in controls)
        return "inconclusive", f"The current reader missed a required control on {names}. Recheck those paths."
    missing = [p for p in pairs if not _applied(p, PROPOSED)]
    outcomes = []
    for pair in missing:
        row = pair[PROPOSED][0]
        if row["count_citations"]:
            outcome = "verified the count but stopped before Apply"
        elif row["apply_step"] is not None:
            outcome = "applied the draft without a verified count"
        else:
            outcome = "ended before a verified count and Apply"
        outcomes.append(f"{_path_name(pair)} {outcome}.")
    return "prerequisite", "Keep Undo fixed while the individual-word reader misses a required path. " + " ".join(outcomes)


def _reader_run(folder, pair, reader, shared):
    row, steps = pair[reader]
    if (row["layout"] != "native" or row["wrap"] != "native"
            or row["preview_lines"]["actual_lines"] != ["98 open slots"]
            or not all(row[key] for key in ("fixture_qualified", "fixture_intact", "policy_valid"))):
        raise ValueError("Expected a qualified ordinary preview and native Undo under both readers")
    suffix = "native" if reader == PROPOSED else reader
    replay = f'replay/w375-enlarged-{pair["profile"]}-{pair["search"]}-{suffix}.html'
    run = _episode(row, steps, replay)
    if shared is None:
        title = f'{_path_name(pair)} · {READERS[reader]}'
        _replay(folder, row, steps, run, title, "preview")
    elif any(shared[key] != value for key, value in run.items()):
        raise ValueError("The measured native placement differs from its reader comparison")
    for key in ("count_citations", "partial_readings", "apply_step", "looks_remaining_at_apply",
                "looks_remaining_at_stop", "initial_fixation", "rejected_claims"):
        run[key] = row[key]
    return run


def _reader_cell(run):
    parts = [_cell(run)]
    for claim in run["rejected_claims"]:
        stop = _link(run, run["end_step"], f'Rejected answer {claim["value"]}')
        citations = [_link(run, c["step"], f'“{" · ".join(c["chunks"])}” (step {c["step"]})')
                     for c in claim["citations"]]
        parts.append(f'{stop}. {escape(claim["reason"])}' + (" " + ", ".join(citations) if citations else ""))
    if run["assessed"]:
        parts.append(_link(run, run["decisive_step"], run["outcome"]))
    return "<br>".join(parts)


def write_brief(output, pairs, placement=None):
    """Publish one portable replay per measured fixture, sharing native placement episodes."""
    pairs = _paired_paths(pairs)
    eligible = placement_eligible(pairs)
    if eligible != (placement is not None):
        raise ValueError("The placement comparison must agree with the six supported Apply paths and controls")
    if placement and (placement["width"], placement["rendering"]) != (375, "enlarged"):
        raise ValueError("Expected the enlarged 375 px placement comparison")
    status, advice = _reader_decision(pairs)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the reader brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".word-following-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        condition = _condition(folder, placement, expected_reader=PROPOSED) if eligible else None
        shared = {(p["profile"], p["search"]): p["layouts"]["native"] for p in condition["paths"]} if condition else {}
        public, rows = [], []
        for pair in pairs:
            fixed = pair[CURRENT][0]["fixed_sha256"]
            if not fixed or pair[PROPOSED][0]["fixed_sha256"] != fixed or pair["geometry"] != pairs[0]["geometry"]:
                raise ValueError("Reader comparison requires matched fixture settings and geometry")
            native = shared.get((pair["profile"], pair["search"]))
            if eligible:
                row, steps = pair[PROPOSED]
                if native is None or placement["traces"][row["directory"]] != steps:
                    raise ValueError("The placement baseline must use the same native episode as the reader comparison")
            runs = {CURRENT: _reader_run(folder, pair, CURRENT, None),
                    PROPOSED: _reader_run(folder, pair, PROPOSED, native)}
            public.append(dict(profile=pair["profile"], search=pair["search"], fixed_sha256=fixed, **runs))
            cells = "".join(f'<td data-layout="{label}">{_reader_cell(runs[key])}</td>' for key, label in READERS.items())
            rows.append(f'<tr><th scope="row">{_path_name(pair)}</th>{cells}</tr>')
        decision = dict(version=1, application_revision=PIN, width=375, height=852, dpr=2,
                        rendering="enlarged", geometry=pairs[0]["geometry"], status=status,
                        recommendation=advice, compare_recovery=eligible, pairs=public, placement=condition)
        rejected = sum(len(p[key]["rejected_claims"]) for p in public for key in READERS)
        headers = "".join(f'<th scope="col">{label}</th>' for label in READERS.values())
        rejected_text = f'{rejected} rejected count claim{"s" if rejected != 1 else ""}'
        html = (f'<section id="preview"><h2>Can separate readings of the count lead to Apply?</h2>'
                f'<p><strong>{escape(advice)}</strong></p>'
                '<p>The 375 px preview displays “98 open slots” on one line at 125% text. Both readers start '
                'in the centre with 40 looks. The current reader looks for overlapping phrases. The opt-in '
                'reader can cite individual words across looks. The evaluator checks their original source '
                'and independently checks that Apply installed the temporary draft.</p>'
                f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{headers}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
                f'<p>All {len(pairs) * len(READERS)} native fixtures qualified and completed cleanup. '
                f'The evaluator recorded {rejected_text} in these fixtures.</p></section>')
        if condition:
            html += _section(condition)
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("Reading the enlarged DeckLab count at 375 px", html),
                                           encoding="utf-8")
        folder.rename(output)
    return decision
