"""Publish the count-height comparison at 375 px with projected evidence for each path."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .decklab import PIN
from .undo_placement_brief import PATHS, SEARCH_NAMES, _episode, _link, _page, _replay


def _paired_paths(pairs):
    indexed = {(p["profile"], p["search"]): p for p in pairs}
    if len(pairs) != len(PATHS) or set(indexed) != set(PATHS):
        raise ValueError("Expected both searches on all three profiles in the preview comparison")
    return [indexed[key] for key in PATHS]


def _applied(pair, arm):
    row, _ = pair[arm]
    return bool(row["count_citations"] and row["apply_step"] is not None)


def compare_recovery(pairs):
    """Open the placement comparison only after a qualified narrow gain and preserved paths."""
    pairs = _paired_paths(pairs)
    return (all(_applied(p, "higher") for p in pairs)
            and all(_applied(p, "baseline") for p in pairs if p["profile"] != "narrow")
            and any(not _applied(p, "baseline") for p in pairs if p["profile"] == "narrow"))


def _path_name(pair):
    return f'{pair["profile"].capitalize()} {SEARCH_NAMES[pair["search"]]}'


def _decision(pairs, gate):
    if gate:
        return "use-higher", ("Place the count below the heading. Both narrow searches reached Apply, "
                              "and both reference and full structured searches kept their verified Apply.")
    if all(_applied(p, "baseline") for p in pairs):
        return "keep-baseline", "Keep the measured preview. All six searches already verified the count and applied the draft."
    missed = [_path_name(p) for p in pairs if not _applied(p, "higher")]
    gained = [_path_name(p) for p in pairs if _applied(p, "higher") and not _applied(p, "baseline")]
    if missed and not gained:
        return "keep-baseline", ("Keep the measured preview. Raising the count gained no verified Apply. "
                                 + " and ".join(missed) + " missed the count or Apply on the higher layout.")
    if missed:
        return "prerequisite", ("The higher count gained a verified Apply for " + ", ".join(gained)
                                + ". The higher layout still missed the count or Apply for " + ", ".join(missed) + ".")
    return "baseline-unconfirmed", ("The higher count supported Apply on all six paths. The baseline did not reproduce "
                                    "the reference and full structured Apply results required for a placement comparison.")


def _preview_run(folder, pair, arm):
    row, steps = pair[arm]
    if (row["layout"] != "native" or not all(row[k] for k in ("fixture_qualified", "fixture_intact", "policy_valid"))
            or steps[0]["view"]["viewport_css_px"] != {"width": 375, "height": 852}):
        raise ValueError("Expected a qualified native preview fixture at 375 px")
    replay = f'replay/w375-enlarged-{pair["profile"]}-{pair["search"]}-{arm}.html'
    run = _episode(row, steps, replay)
    title = f'{_path_name(pair)} · {"Measured preview" if arm == "baseline" else "Higher count"}'
    _replay(folder, row, steps, run, title, "preview")
    for key in ("count_citations", "partial_readings", "apply_step", "looks_remaining_at_apply",
                "looks_remaining_at_stop", "initial_fixation"):
        run[key] = row[key]
    return run


def _cell(run):
    supported = bool(run["count_citations"])
    readings = run["count_citations"] if supported else run["partial_readings"]
    links = [_link(run, c["step"], f'“{" · ".join(c["chunks"])}” (step {c["step"]})') for c in readings]
    if supported:
        reading = "Count verified from " + ", ".join(links)
    elif links:
        reading = "Partial reading " + ", ".join(links)
    else:
        reading = "No count words acquired"
    apply = run["apply_step"]
    if apply is None:
        outcome = _link(run, run["end_step"], f'Stopped before Apply at step {run["end_step"]}')
        left = run["looks_remaining_at_stop"]
    else:
        outcome = _link(run, apply, f"Applied at step {apply}")
        left = run["looks_remaining_at_apply"]
    return f'{reading}<br>{outcome} · {left} looks left'


def _preview_section(pairs):
    rows = []
    for pair in pairs:
        rows.append(f'<tr><th scope="row">{_path_name(pair)}</th>'
                    f'<td data-layout="Measured preview">{_cell(pair["baseline"])}</td>'
                    f'<td data-layout="Higher count">{_cell(pair["higher"])}</td></tr>')
    geom = pairs[0]["geometry"]
    before, after = (geom[key][0]["y"] for key in ("baseline_words", "higher_words"))
    return (f'<section id="preview"><h2>Reading the count and applying the draft</h2>'
            f'<p>Putting the status below the heading raised the count {geom["upward_css_px"]:.2f} CSS px, '
            f'from y = {before:.2f} to {after:.2f}. Both previews wrapped after “98 open” with '
            '“slots” on the next line. The preview button positions matched.</p>'
            '<p>Each path used the same line-following reader and a 40-look budget. '
            'Apply required an ordinary click that installed the temporary draft. '
            'The full structured profile could read text on the first view.</p>'
            '<div class="scroll"><table><thead><tr><th scope="col">Search</th><th scope="col">Measured preview</th>'
            '<th scope="col">Higher count</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'
            f'<p>All {2 * len(pairs)} preview fixtures qualified and completed cleanup.</p></section>')


def write_brief(output, pairs):
    """Write a relocatable review of the two previews and their verified Apply results."""
    pairs = _paired_paths(pairs)
    gate = compare_recovery(pairs)
    status, recommendation = _decision(pairs, gate)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the preview height brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".count-height-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        public = []
        for p in pairs:
            fixed = p["baseline"][0]["fixed_sha256"]
            if not fixed or p["higher"][0]["fixed_sha256"] != fixed or p["geometry"] != pairs[0]["geometry"]:
                raise ValueError("Preview settings or measured geometry differ across matched paths")
            public.append(dict(profile=p["profile"], search=p["search"], geometry=p["geometry"], fixed_sha256=fixed,
                               baseline=_preview_run(folder, p, "baseline"), higher=_preview_run(folder, p, "higher")))
        decision = dict(version=1, application_revision=PIN, width=375, height=852, dpr=2, rendering="enlarged",
                        reader="follow-line", status=status, recommendation=recommendation, pairs=public,
                        compare_recovery=gate)
        next_step = ("The higher preview qualifies for a follow-up comparison of Undo placements." if gate else
                     "Keep Undo fixed while resolving the preview decision.")
        if status == "keep-baseline" and all(_applied(p, "baseline") for p in pairs):
            next_step = "The measured preview already provides the required paths into an Undo comparison."
        html = (f'<section><h2>Where should the enlarged preview show the count?</h2>'
                f'<p><strong>{escape(recommendation)}</strong></p><p>{next_step}</p></section>'
                + _preview_section(public))
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("DeckLab enlarged count at 375 px", html), encoding="utf-8")
        folder.rename(output)
    return decision
