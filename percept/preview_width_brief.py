"""Export the paired reading and Apply evidence for ordinary and padded draft counts."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .core import Box, visual_fields
from .decklab import PIN
from .demo import NARROW, load_persona
from .preview_height_brief import _applied, _cell, _paired_paths, _path_name
from .undo_placement_brief import _episode, _page, _replay


ARMS = {"padded": "Three-em padding", "ordinary": "Ordinary preview"}


def _reference_budget(reference):
    budgets = {arm: [p[arm][0]["looks_remaining_at_apply"] for p in reference] for arm in ARMS}

    def describe(arm):
        outward, top = budgets[arm]
        if outward == top:
            return f"{outward} looks left on both searches"
        return f"{outward} looks left outward and {top} from the top"

    for arm, other in (("padded", "ordinary"), ("ordinary", "padded")):
        if all(a > b for a, b in zip(budgets[arm], budgets[other])):
            return (f"use-{arm}", f"Use the {arm} preview. Reference reached Apply with {describe(arm)}, "
                    f"compared with {describe(other)} on the {other} preview. Both narrow searches stopped "
                    "before Apply on both layouts. Keep Undo fixed.", False)
    return None


def _decision(pairs):
    """Choose a preview that admits both searches into recovery on each required profile."""
    pairs = _paired_paths(pairs)
    if not all(_applied(p, arm) for p in pairs if p["profile"] == "full" for arm in ARMS):
        return ("inconclusive", "A full structured control missed the verified count or Apply. "
                "Resolve the control result before comparing Undo placements.", False)
    if not all(_applied(p, "padded") for p in pairs if p["profile"] == "reference"):
        return ("inconclusive", "The padded preview failed to reproduce reference Apply on both searches. "
                "Recheck the reference comparison before assessing Undo placement.", False)

    required = [p for p in pairs if p["profile"] in ("narrow", "reference")]
    missed = {arm: [p for p in required if not _applied(p, arm)] for arm in ARMS}
    if not missed["ordinary"]:
        if not missed["padded"]:
            return ("either", "Both previews support a verified count and Apply on every required search. "
                    "Either preview can be used to compare Undo placements.", True)
        gained = " and ".join(_path_name(p) for p in missed["padded"])
        return ("use-ordinary", f"Use the ordinary preview. It adds verified Apply for {gained} "
                "and preserves every working Apply path. Use this preview to compare Undo placements.", True)
    if not missed["padded"]:
        lost = " and ".join(_path_name(p) for p in missed["ordinary"])
        return ("use-padded", f"Keep the padded preview for an Undo comparison. The ordinary preview "
                f"loses verified Apply for {lost}.", True)

    narrow = [p for p in required if p["profile"] == "narrow"]
    reference = [p for p in required if p["profile"] == "reference"]
    narrow_missed_both = all(not _applied(p, arm) for p in narrow for arm in ARMS)
    if narrow_missed_both:
        decision = "Neither preview brought either narrow search to verified Apply."
    else:
        lost = " and ".join(_path_name(p) for p in missed["ordinary"])
        decision = f"The ordinary preview missed verified Apply for {lost}."
    if all(_applied(p, arm) for p in reference for arm in ARMS):
        if narrow_missed_both and (preference := _reference_budget(reference)):
            return preference
        decision += " Both previews preserved both reference Apply paths."
    elif all(not _applied(p, "ordinary") for p in reference):
        decision += " Only the padded preview preserved reference Apply."
    return "prerequisite", decision + " Keep Undo fixed while resolving the missing Apply paths.", False


def _qualifier_note(geometry, viewport):
    _, first, last = geometry["ordinary_words"]
    span = last["x"] + last["width"] - first["x"]
    aperture = load_persona(NARROW)["enforced_sensor"]["field"]["aperture"]
    field = Box(x=0, y=0, **viewport)
    _, reading = visual_fields(field, field.centre(), aperture, False)
    if span <= reading.width:
        return ""
    return (f'<p>On the ordinary preview, “open slots” spans {span:.2f} CSS px. The narrow reading field is '
            f'{reading.width:g} CSS px wide. To verify the count on one line, this reader needs either the full '
            'phrase or overlapping readings of “98 open” and “open slots”. Both routes require a single '
            'reading wide enough for “open slots”.</p>')


def _run(folder, pair, arm):
    row, steps = pair[arm]
    wrap = "native" if arm == "ordinary" else "after-open"
    expected = ["98 open slots"] if arm == "ordinary" else ["98 open", "slots"]
    if (row["layout"] != "native" or row["wrap"] != wrap or row["preview_lines"]["actual_lines"] != expected
            or not all(row[k] for k in ("fixture_qualified", "fixture_intact", "policy_valid"))):
        raise ValueError(f"Expected a qualified {arm} preview with native Undo")
    name = f'w375-enlarged-{pair["profile"]}-{pair["search"]}-{arm}.html'
    run = _episode(row, steps, f"replay/{name}")
    _replay(folder, row, steps, run, f"{_path_name(pair)} · {ARMS[arm]}", "preview")
    for key in ("count_citations", "partial_readings", "apply_step", "looks_remaining_at_apply",
                "looks_remaining_at_stop", "initial_fixation"):
        run[key] = row[key]
    return run


def write_brief(output, pairs):
    """Write a portable brief and the projected steps behind each reported reading and click."""
    pairs = _paired_paths(pairs)
    status, advice, compare = _decision(pairs)
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the preview width brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".preview-width-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        public, rows = [], []
        for pair in pairs:
            fixed = pair["padded"][0]["fixed_sha256"]
            if not fixed or pair["ordinary"][0]["fixed_sha256"] != fixed or pair["geometry"] != pairs[0]["geometry"]:
                raise ValueError("Preview settings or geometry differ across matched paths")
            runs = {arm: _run(folder, pair, arm) for arm in ARMS}
            public.append(dict(profile=pair["profile"], search=pair["search"], fixed_sha256=fixed, **runs))
            cells = "".join(f'<td data-layout="{label}">{_cell(runs[arm])}</td>' for arm, label in ARMS.items())
            rows.append(f'<tr><th scope="row">{_path_name(pair)}</th>{cells}</tr>')
        decision = dict(version=1, application_revision=PIN, width=375, height=852, dpr=2, rendering="enlarged",
                        reader="follow-line", status=status, recommendation=advice, compare_recovery=compare,
                        geometry=pairs[0]["geometry"], pairs=public)
        headings = "".join(f'<th scope="col">{label}</th>' for label in ARMS.values())
        viewport = pairs[0]["ordinary"][1][0]["view"]["viewport_css_px"]
        qualifier = _qualifier_note(decision["geometry"], viewport)
        html = (f'<section id="preview"><h2>Does the ordinary count help the narrow reader reach Apply?</h2>'
                f'<p><strong>{escape(advice)}</strong></p>'
                '<p>At 375 CSS px and 125% text, the ordinary status displays “98 open slots” on one line. '
                'Three ems of padding on each side move “slots” onto the following line. The status stays in '
                'its original place. The four preview buttons and native Undo keep their bounds.</p>'
                f'{qualifier}'
                '<p>Every search starts at the centre of the viewport with the line-following reader and 40 looks. '
                'Each cell links the projected words to the step where the policy read them and gives the '
                'remaining looks at verified Apply or at the final stop before Apply.</p>'
                f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{headings}</tr></thead>'
                f'<tbody>{"".join(rows)}</tbody></table></div>'
                f'<p>All {len(public) * len(ARMS)} fixtures qualified and completed cleanup. '
                'Each replay also records whether the policy restored the original editor.</p></section>')
        save(folder / "decision.json", decision)
        (folder / "index.html").write_text(_page("DeckLab enlarged preview at 375 px", html), encoding="utf-8")
        folder.rename(output)
    return decision
