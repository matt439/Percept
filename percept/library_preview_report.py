"""Export the verified first Preview clicks and the projected steps that preceded them."""
from html import escape
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark_report import _render_step
from .decklab_review import read_json, write_json
from .undo_placement_brief import _page


LAYOUTS = {"original": "Repeated Preview", "named": "Preview with deck name"}
SEARCHES = {"label": "Label search", "row": "Title and row search"}
PROFILES = {"full": "Full structured", "reference": "Reference", "narrow": "Narrow"}
SCALES = (100, 125)
PRIORITY = ("Choose a layout that opens the requested deck on the first click at both text sizes "
            "for every profile. Check each search separately and report a shared choice only when "
            "both searches support it.")


def decide(rows):
    keys = [(r["layout"], r["search"], r["profile"], r["text_scale"]) for r in rows]
    required = set(product(LAYOUTS, SEARCHES, PROFILES, SCALES))
    if len(keys) != len(required) or set(keys) != required or any(r["fixtures_qualified"] is not True for r in rows):
        raise ValueError("The Library choice requires 24 qualified episodes with distinct declared conditions")
    totals, eligible = {}, {}
    for search in SEARCHES:
        totals[search] = {}
        for layout in LAYOUTS:
            cases = [r for r in rows if (r["search"], r["layout"]) == (search, layout)]
            totals[search][layout] = {
                "correct_first": sum(r["first_correct"] is True for r in cases),
                "wrong_first": sum(r["first_correct"] is False for r in cases),
                "no_click": sum(r["first_click"] is None for r in cases),
                "eventual_success": sum(r["eventual_success"] for r in cases),
            }
        eligible[search] = [layout for layout, counts in totals[search].items() if counts["correct_first"] == 6]
    shared = [layout for layout in LAYOUTS if all(layout in choices for choices in eligible.values())]
    if len(shared) == 1:
        advice = f"Use the {LAYOUTS[shared[0]].lower()} layout. It opened the requested deck first on all twelve paths."
    elif shared:
        advice = "Either layout opened the requested deck first on every measured path."
    else:
        advice = "Neither layout opened the requested deck first on every path across both searches."
        for search, choices in eligible.items():
            if len(choices) == 1:
                advice += (f" With the {SEARCHES[search].lower()}, use the {LAYOUTS[choices[0]].lower()} layout. "
                           "It opened the correct deck first on all six paths.")
    return dict(priority=PRIORITY, recommendation=advice, eligible_by_search=eligible, totals=totals)


def _link(row, number, label):
    return f'<a href="{row["replay"]}#step-{number}">{escape(label)}</a>'


def _cell(row):
    click = row["first_click"]
    if click:
        first = "Correct first click" if row["first_correct"] else "Wrong first click"
        lines = [_link(row, click["step"], first),
                 f'Clicked · {escape(click["recipient_title"] or click["label"] or "other control")}',
                 f'Detail pane · {escape(click["detail_title"])}']
    else:
        lines = [_link(row, row["actions"], "Stopped without a click"),
                 f'Detail pane at stop · {escape(row["final_title"])}']
    if row["title_evidence"]:
        title = "Title" if row["title_complete"] else "Partial title"
        origin = f"{title} used" if row["title_basis"] == "policy" else f"{title} visible"
        citations = [_link(row, e["step"], f'“{e["observed_text"]}” at {e["step"]}') for e in row["title_evidence"]]
        lines.append(f'{origin} · {", ".join(citations)}')
    else:
        lines.append("No verified title reading before the first click or stop")
    if row["eventual_success"] and row["first_correct"] is not True:
        lines.append(_link(row, row["success_step"], "Later opened the requested deck"))
    lines.append(f'{row["looks"]} paid looks in the episode')
    return "<br>".join(lines)


def _section(search, index, choice):
    rows = []
    for scale, profile in product(SCALES, PROFILES):
        cells = "".join(f'<td data-layout="{label}">{_cell(index[layout, search, profile, scale])}</td>'
                        for layout, label in LAYOUTS.items())
        rows.append(f'<tr><th scope="row">{PROFILES[profile]} · {scale}%</th>{cells}</tr>')
    totals = choice["totals"][search]
    summary = "".join(f'<li>{label} · {totals[layout]["correct_first"]}/6 correct first clicks, '
                      f'{totals[layout]["wrong_first"]} wrong first clicks, {totals[layout]["no_click"]} '
                      f'without a click.</li>' for layout, label in LAYOUTS.items())
    headings = "".join(f'<th scope="col">{label}</th>' for label in LAYOUTS.values())
    return (f'<section id="{search}"><h2>{SEARCHES[search]}</h2><ul>{summary}</ul><div class="scroll"><table>'
            f'<thead><tr><th scope="col">Path</th>{headings}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')


def write_report(output, rows, study_root):
    """Build a portable report from verified rows and their saved projected traces."""
    output, root = Path(output).resolve(), Path(study_root).resolve()
    choice = decide(rows)
    if output.exists():
        raise ValueError("Choose a fresh directory for the Library Preview report")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".library-preview-", dir=output.parent) as temp:
        report = Path(temp) / "report"
        (report / "replay").mkdir(parents=True)
        episodes, index = [], {}
        for source in rows:
            trace = (root / source["trace"]).resolve()
            if not trace.is_relative_to(root):
                raise ValueError("A Library replay trace must be inside the study")
            steps = read_json(trace)["trace"]
            layout, search, profile, scale = (source[k] for k in ("layout", "search", "profile", "text_scale"))
            row = {k: v for k, v in source.items() if k != "trace"}
            row["replay"] = f"replay/{layout}-{search}-{profile}-{scale}.html"
            title = f"{LAYOUTS[layout]} · {SEARCHES[search]} · {PROFILES[profile]} at {scale}%"
            header = (f'<section id="run"><h2>Projected search</h2><p>{len(steps)} steps · {row["looks"]} paid looks</p>'
                      f'<a href="#step-1">First step</a> · <a href="../index.html#{search}">Return to comparison</a></section>')
            timeline = "".join(_render_step("step", escape(title), i, steps, "run") for i in range(len(steps)))
            (report / row["replay"]).write_text(_page(title, header + timeline), encoding="utf-8")
            index[layout, search, profile, scale] = row
            episodes.append(row)
        title = "DeckLab Library Preview"
        opening = (f'<section><h2>Which layout opens the requested deck first?</h2><p><strong>'
                   f'{escape(choice["recommendation"])}</strong></p><p>Start with Woodland Council selected. '
                   'Preview Synthetic home woodland deck without leaving the Library. Each trial uses a '
                   '1280 × 852 CSS px viewport. The fixture records the first click recipient and the detail '
                   'pane it opens, including clicks that leave the existing selection in place.</p>'
                   '<p>The label search uses the visible action wording. The title and row search can also '
                   'use projected title readings to locate the corresponding Preview button. Each layout '
                   'has its own independent browser check of the intended control and pane.</p></section>')
        (report / "index.html").write_text(_page(title, opening + "".join(
            _section(search, index, choice) for search in SEARCHES)), encoding="utf-8")
        result = dict(version=1, **choice, episodes=episodes)
        write_json(report / "decision.json", result)
        report.rename(output)
    return result
