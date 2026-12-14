"""Publish the footer wrapping decision and the measured path through count, Apply and Undo."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import save
from .count_undo_brief import _miss_evidence, _name
from .decklab import PIN
from .default_preview_brief import WIDTHS, _cell, _met
from .preview_height_brief import _paired_paths
from .undo_placement_brief import _episode, _link, _page, _replay


RENDERINGS = ("default", "enlarged")
CONDITIONS = tuple((width, rendering) for rendering in RENDERINGS for width in WIDTHS)
TEXT_SIZE = {"default": "default text", "enlarged": "125% text"}
LABEL = {"current": "Current footer", "together": "Keep the count together"}
PRIORITY = ("Choose one footer across both widths and text sizes only if all four constrained searches "
            "and both full structured controls cite the count, apply the draft and restore the editor. "
            "Keep the current footer if both meet this requirement.")


def decision(by_condition):
    """Test each complete path at both widths before choosing a footer for a rendering."""
    if set(by_condition) != set(CONDITIONS):
        raise ValueError("The footer comparison requires both phone widths at both text sizes")
    eligible = {size: dict.fromkeys(LABEL, True) for size in RENDERINGS}
    for (_, size), pairs in by_condition.items():
        for pair in _paired_paths(pairs):
            for arm in LABEL:
                if not _met(pair[arm], pair["profile"]):
                    eligible[size][arm] = False
    choices = {size: next((arm for arm in LABEL if passed[arm]), None) for size, passed in eligible.items()}
    if all(passed["current"] for passed in eligible.values()):
        status = "keep-current"
        advice = "Keep the current footer at both text sizes. It restored every required path at both widths."
    elif all(passed["together"] for passed in eligible.values()):
        status = "use-together"
        choices = dict.fromkeys(RENDERINGS, "together")
        advice = ("Keep 98 open slots together in the footer at both text sizes. Only this footer restored "
                  "every required path at both widths.")
    else:
        status = "by-text-size"
        advice = {
            "current": "Use the current footer at default text.",
            "together": "Keep 98 open slots together in the footer at default text.",
            None: ("Retain the previously qualified ordinary preview and split-count reader at default text. "
                   "Each footer missed at least one required default-text path with the word-following reader.")
        }[choices["default"]] + " " + {
            "current": "Keep the current footer at 125% text.",
            "together": "Keep 98 open slots together in the footer at 125% text.",
            None: "At 125% text, neither footer recovered every required path at both widths."
        }[choices["enlarged"]]
    return dict(status=status, recommendation=advice, rendering_choices=choices)


def _condition(folder, width, rendering, pairs):
    anchor = f"w{width}-{rendering}"
    paths, versions = [], set()
    changes = dict(gained=[], lost=[], still_missed=[])
    totals = {arm: dict(constrained=0, full=0) for arm in LABEL}
    passes = 0
    for pair in _paired_paths(pairs):
        path = {key: pair[key] for key in ("profile", "search", "difference_in_looks_to_supported_count",
                                            "difference_in_looks_to_first_undo")}
        profile = pair["profile"]
        met = {}
        for arm, label in LABEL.items():
            row, steps = pair[arm]
            if (row["layout"] != "native-plus-raised" or not all(row[k] for k in (
                    "fixture_qualified", "fixture_intact", "policy_valid"))
                    or steps[0]["view"]["viewport_css_px"] != {"width": width, "height": 852}):
                raise ValueError("A footer replay requires a qualified fixture at the declared width")
            versions.add((row["browser_version"], row["playwright_version"]))
            replay = f'replay/{anchor}-{profile}-{path["search"]}-{arm}.html'
            run = _episode(row, steps, replay)
            for key in ("count_citations", "partial_readings", "looks_to_supported_count",
                        "looks_remaining_at_stop", "label_evidence"):
                run[key] = row[key]
            if not run["recovered"]:
                run["miss_evidence"] = _miss_evidence(row, steps, run, profile)
            title = f"{width} px · {TEXT_SIZE[rendering]} · {_name(path)} · {label}"
            _replay(folder, row, steps, run, title, anchor)
            path[arm] = run
            met[arm] = _met(run, profile)
            totals[arm]["full" if profile == "full" else "constrained"] += met[arm]
            passes += run["policy_passed"]
        if met["current"] != met["together"]:
            changes["gained" if met["together"] else "lost"].append(_name(path))
        elif not met["together"]:
            changes["still_missed"].append(_name(path))
        paths.append(path)
    if len(versions) != 1:
        raise ValueError("Footer episodes used different browser or Playwright versions")
    browser, playwright = versions.pop()
    return dict(width=width, rendering=rendering, anchor=anchor, geometry=pairs[0]["geometry"], pairs=paths,
                recovery_totals=totals, changes=changes, fixtures=len(paths) * len(LABEL), policy_passes=passes,
                runtime=dict(browser=browser, playwright=playwright))


def _section(condition):
    width, size = condition["width"], TEXT_SIZE[condition["rendering"]]
    facts = []
    for arm, label in LABEL.items():
        geo = condition["geometry"][arm]
        lines = " / ".join("“" + escape(line) + "”" for line in geo["count_lines"])
        clipping = "clipped" if geo["count_clipped"] else "fully inside the visible bounds"
        totals = condition["recovery_totals"][arm]
        facts.append(f"<li><b>{label}.</b> {lines}, {clipping}. Restored {totals['constrained']}/4 constrained "
                     f"paths and {totals['full']}/2 full structured controls.</li>")
    for key, label in (("gained", "Gained"), ("lost", "Lost"), ("still_missed", "Missed on both footers")):
        names = condition["changes"][key]
        if names:
            cited = [_link(p["together"], p["together"]["decisive_step"], _name(p)) for p in condition["pairs"]
                     if _name(p) in names]
            facts.append(f"<li>{label} · {', '.join(cited)}.</li>")
    rows = []
    for path in condition["pairs"]:
        costs = []
        for key, name in (("difference_in_looks_to_supported_count", "count"),
                          ("difference_in_looks_to_first_undo", "Undo")):
            delta = path[key]
            costs.append(f"{name} {delta:+d}" if delta is not None else f"{name} difference unset")
        cost = f'<small>Change in paid looks · {" · ".join(costs)}</small>'
        rows.append(f'<tr><th scope="row">{_name(path)}</th>'
                    f'<td data-layout="{LABEL["current"]}">{_cell(path["current"])}</td>'
                    f'<td data-layout="{LABEL["together"]}">{_cell(path["together"])}{cost}</td></tr>')
    headers = "".join(f'<th scope="col">{label}</th>' for label in LABEL.values())
    return (f'<section id="{condition["anchor"]}"><h2>{width} × 852 CSS px at {size}</h2><ul>{"".join(facts)}</ul>'
            f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{headers}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p>All {condition["fixtures"]} fixtures qualified and completed cleanup. The independent policy '
            f'verdict passed in {condition["policy_passes"]} episodes.</p></section>')


def write_brief(output, by_condition):
    """Export all four matched conditions with relative step links in a fresh directory."""
    if set(by_condition) != set(CONDITIONS):
        raise ValueError("The footer comparison requires both phone widths at both text sizes")
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the footer brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".footer-count-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        conditions = [_condition(folder, w, r, by_condition[w, r]) for w, r in CONDITIONS]
        if any(c["runtime"] != conditions[0]["runtime"] for c in conditions[1:]):
            raise ValueError("The four footer conditions used different browser or Playwright versions")
        choice = decision({(c["width"], c["rendering"]): c["pairs"] for c in conditions})
        result = dict(version=1, application_revision=PIN, widths=list(WIDTHS), height=852, dpr=2,
                      text_scales=[1, 1.25], reader="word-following", max_looks=40, fixation="viewport centre",
                      undo="native-plus-raised", priority=PRIORITY, conditions=conditions, **choice)
        summaries = []
        for c in conditions:
            totals = c["recovery_totals"]
            summaries.append(f'<li><a href="#{c["anchor"]}">{c["width"]} px, {TEXT_SIZE[c["rendering"]]}</a> · '
                             f'{sum(totals["current"].values())}/6 paths restored with the current footer, '
                             f'{sum(totals["together"].values())}/6 with the count kept together.</li>')
        html = (f'<section><h2>Can DeckLab use one footer at both text sizes?</h2>'
                f'<p><strong>{escape(choice["recommendation"])}</strong></p><ul>{"".join(summaries)}</ul>'
                '<p>Each search starts at the viewport centre with 40 paid looks. The wording, source order, '
                'short Apply label, word-following reader and native and raised Undo buttons stay fixed. '
                'Each fixture also checks both Undo controls against the original editor independently '
                'of the policy search.</p></section>' + "".join(_section(c) for c in conditions))
        save(folder / "decision.json", result)
        (folder / "index.html").write_text(_page("DeckLab footer count", html), encoding="utf-8")
        folder.rename(output)
    return result
