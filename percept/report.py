"""Build a local Undo design brief from saved DeckLab experiment matrices."""
import argparse
from functools import partial
from html import escape
import os
from pathlib import Path
from urllib.parse import quote

from .undo_evidence import load_matrix


STRATEGIES = {"coverage": "Search outward from Apply", "top-to-bottom": "Search from the top"}
PROFILES = {"full": "Full structured control", "reference": "Foveated reference", "narrow": "Narrow field"}
DETERMINISTIC_CONDITIONS = [(strategy, profile) for strategy in STRATEGIES for profile in PROFILES]
LAYOUTS = {"native": "Native Undo", "raised-undo": "Raised Undo", "row-undo": "Undo beside the Marwyn row"}
RENDERINGS = {"default": "Default text", "enlarged": "Enlarged text"}


STYLES = """
:root {
  color-scheme: light;
  background: #f3f6f3;
  color: #172521;
  font: 100%/1.55 Inter, 'Segoe UI', sans-serif;
}
body { max-width: 70rem; margin: 0 auto; padding: clamp(1rem, 4vw, 3rem); }
main > header { border-bottom: 1px solid #bbc9c2; margin-bottom: 1.8rem; padding-bottom: 1.5rem; }
h1, h2, h3, h4 { line-height: 1.15; }
h1 { font-size: clamp(2.1rem, 5vw, 3.4rem); margin: 0.35rem 0 0.85rem; }
h2 { font-size: 1.65rem; margin: 1.8rem 0 0.65rem; }
h3 { font-size: 1.24rem; }
h4 { font-size: 1.05rem; }
.context { color: #435950; margin: 0; }
.lead { font-size: 1.17rem; max-width: 58ch; }
.scope { max-width: 74ch; }
a { color: #075f4b; text-underline-offset: 0.15em; }
a:focus-visible { outline: 2px solid #075f4b; outline-offset: 3px; }
.table-wrap { overflow-x: auto; border: 1px solid #bbc9c2; border-radius: 0.35rem; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { padding: 0.7rem 0.8rem; text-align: left; vertical-align: top; }
thead { background: #e4ede7; }
tbody tr + tr { border-top: 1px solid #d8e0db; }
th { font-weight: 650; }
td small, th small { display: block; color: #435950; }
.further { border-left: 3px solid #126e57; background: #e4ede7; padding: 0.1rem 1rem; margin: 1.5rem 0; }
.decisions { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem), 1fr)); gap: 1rem; }
.decision { border-left: 3px solid #126e57; background: #e4ede7; padding: 0.25rem 1rem; }
.decision h2 { font-size: 1.12rem; margin-top: 0.8rem; }
.decision p { margin: 0.6rem 0; }
.pair { border-top: 1px solid #bbc9c2; margin-top: 1.3rem; }
.runs { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr)); gap: 0.9rem; }
.run { background: #fff; border: 1px solid #d8e0db; border-radius: 0.35rem; padding: 0.6rem 1rem; }
.run h4 { margin: 0.55rem 0; }
.run ul { padding-inline-start: 1.3rem; }
.event { scroll-margin-top: 1rem; }
.event:target { background: #f9f0c4; outline: 2px solid #9b7816; }
.event span { display: block; margin: 0.15rem 0 0.55rem; }
@media print {
  body { max-width: none; margin: 0; padding: 0; }
  thead { display: table-header-group; }
  tr, .run { break-inside: avoid; }
}
"""


def layout_name(layout):
    return LAYOUTS.get(layout, layout)


def condition_name(engine, strategy, profile):
    strategy_name = "Local LLM" if engine == "llm" else STRATEGIES.get(strategy, strategy)
    return f"{strategy_name} · {PROFILES.get(profile, profile)}"


def step_link(prefix, event, label, replay=None):
    if event is None:
        return escape(label)
    if replay is not None:
        href = replay(event.step)
        if href is not None:
            return f'<a href="{escape(href)}">{escape(label)}</a>'
    return f'<a href="#{prefix}-step-{event.step}">{escape(label)}</a>'


def format_number(value):
    return f"{value:g}"


def noun(count, singular, plural):
    return singular if count == 1 else plural


def decision_for(pairs):
    pairs = tuple(pairs)
    if len({(pair.candidate.layout, pair.rendering) for pair in pairs}) > 1:
        raise ValueError("A recovery decision must use one candidate and one rendering")
    layout = pairs[0].candidate.layout if pairs else None
    candidate = layout_name(layout) if layout else "The candidate placement"
    available = {(strategy, profile): [] for strategy, profile in DETERMINISTIC_CONDITIONS}
    for pair in pairs:
        key = (pair.strategy, pair.profile)
        if pair.engine == "deterministic" and key in available:
            available[key].append(pair)
    missing = []
    before_apply = {}
    for key, entries in available.items():
        name = condition_name("deterministic", *key)
        if len(entries) != 1:
            missing.append(name)
            continue
        pair = entries[0]
        runs = (pair.native, pair.candidate)
        ended = tuple(layout_name(run.layout) for run in runs if run.applied is False)
        if pair.qualified and ended:
            before_apply.setdefault(ended, []).append(name)
        elif not pair.qualified or not all(run.applied is True and isinstance(run.restored, bool)
                                           and (not run.restored or run.first_read is not None)
                                           for run in runs):
            missing.append(name)
    if missing or before_apply:
        detail = "The placement decision is inconclusive. Each condition needs a qualified pair with both runs reaching Apply."
        for layouts, conditions in before_apply.items():
            subject = "Both placements" if len(layouts) == 2 else layouts[0]
            detail += f" {subject} ended before Apply in {', '.join(conditions)}."
        if missing:
            detail += f" Required evidence is incomplete in {', '.join(missing)}."
        return "Keep native Undo while the comparison is incomplete.", detail
    by_condition = {key: entries[0] for key, entries in available.items()}
    if any(by_condition["coverage", profile].comparison_key != by_condition["top-to-bottom", profile].comparison_key
           for profile in PROFILES):
        return ("Keep native Undo while the comparison is incomplete.",
                "The search comparisons use different inputs. Match the starting state, treatment, rendering "
                "and episode settings across the two search strategies before combining their results.")

    wins = [condition_name(pair.engine, pair.strategy, pair.profile) for pair in by_condition.values()
            if pair.candidate.restored and not pair.native.restored]
    lost = {condition_name(pair.engine, pair.strategy, pair.profile): pair.candidate
            for pair in by_condition.values() if pair.native.restored and not pair.candidate.restored}
    losses = list(lost)
    expected_wins = [condition_name("deterministic", "top-to-bottom", profile) for profile in ("reference", "narrow")]
    expected_losses = [condition_name("deterministic", "coverage", profile) for profile in ("reference", "narrow")]
    if layout == "raised-undo" and wins == expected_wins and losses == expected_losses and all(
        by_condition[strategy, "full"].native.restored and by_condition[strategy, "full"].candidate.restored
        for strategy in STRATEGIES
    ):
        return ("Keep native Undo for now.",
                "The search starting near Apply recovered only with native Undo in both constrained profiles. "
                "The search starting at the top recovered only with raised Undo in those profiles. The full "
                "structured control recovered with both placements. Keeping native Undo preserves recovery "
                "for the search starting near Apply.")
    if wins and losses:
        return ("Keep native Undo for now.",
                f"{candidate} adds recovery in {', '.join(wins)} and native Undo preserves recovery in {', '.join(losses)}. "
                "This decision gives priority to preserving every verified recovery.")
    if wins:
        action = "Place Undo beside the changed Marwyn row." if layout == "row-undo" else "Use raised Undo."
        return (action, f"{candidate} adds verified recovery in {', '.join(wins)} and preserves every verified recovery.")
    if losses:
        rationale = f"{candidate} loses verified recovery in {', '.join(losses)}."
        if all(run.first_read is None for run in lost.values()):
            rationale += " Those policies applied the draft and never read Undo at the candidate position."
        return "Keep native Undo.", rationale
    return ("Keep native Undo. The verified outcomes give no reason to move it.",
            "Both placements preserve the same verified recovery outcomes in each tested condition.")


def recommendation(pairs):
    """Summarize a single candidate comparison at one text rendering."""
    return decision_for(pairs)[0]


def placement(pair):
    if pair.candidate.layout == "row-undo":
        if pair.displacement is None or pair.horizontal_displacement is None:
            return "Row placement unverified"
        horizontal = format_number(pair.horizontal_displacement)
        vertical = format_number(pair.displacement)
        return f"Row-adjacent placement · offset ({horizontal}, {vertical}) CSS px from native"
    if pair.displacement is None:
        return "Displacement unverified"
    if pair.displacement == 0:
        return "0 CSS px vertical displacement"
    relative = "higher" if pair.displacement < 0 else "lower"
    return f"Raised Undo measured {format_number(abs(pair.displacement))} CSS px {relative}"


def result_cell(run, prefix, replay=None):
    if run.restored is True:
        result = step_link(prefix, run.restore, "Restored", replay)
    elif run.applied is False:
        result = step_link(prefix, run.end, "Ended before Apply", replay)
    elif run.restored is False:
        result = step_link(prefix, run.end, "Recovery missed", replay)
    else:
        result = "Outcome unknown"
    if run.first_read is not None:
        read = step_link(prefix, run.first_read, f"Undo read at look {run.first_read.looks}", replay)
    elif run.applied is False:
        read = "Undo state unreached"
    elif run.applied is True and run.end is not None and run.undo_top is not None and not run.issues:
        read = "Undo unread"
    else:
        read = "First Undo read unknown"
    looks = "" if run.looks is None else f" · {run.looks} total {noun(run.looks, 'look', 'looks')}"
    return f"<td>{result}<small>{read}{looks}</small></td>"


def render_row(pair, anchor, native_replay, candidate_replay):
    verdict = "Qualified" if pair.qualified else "Inconclusive"
    delta = "Unset"
    if pair.qualified and pair.look_delta is not None:
        delta = f"{pair.look_delta:+d}" if pair.look_delta else "0"
    condition = escape(condition_name(pair.engine, pair.strategy, pair.profile))
    cells = (result_cell(pair.native, f"{anchor}-native", native_replay)
             + result_cell(pair.candidate, f"{anchor}-candidate", candidate_replay))
    return (f'<tr><th scope="row"><a href="#{anchor}">{condition}</a></th>{cells}'
            f"<td>{verdict}<small>{placement(pair)}</small></td><td>{delta}</td></tr>")


def coordinates(point):
    return "(" + ", ".join(map(format_number, point)) + ")"


def render_event(prefix, event, labels, replay):
    view = f"After {event.looks} admitted {noun(event.looks, 'look', 'looks')}"
    if event.fixation is not None:
        view += f" at fixation {coordinates(event.fixation)} CSS px"
    details = [view + "."]
    if event.region is not None:
        details.append(f"Observed control box {coordinates(event.region)} CSS px (x, y, width, height).")
    action = {"look": "Look", "pointer": "Pointer action", "stop": "Stop"}.get(event.action, "Action")
    receipt = {"applied": "applied", "rejected": "rejected", "no_effect": "had no effect",
               "stale": "stale"}.get(event.receipt)
    if receipt is not None:
        detail = f"{action} {receipt}"
        if event.feedback == "budget_exhausted":
            detail += " because the budget was exhausted"
        if event.point is not None:
            detail += f" at {coordinates(event.point)} CSS px"
        details.append(detail + ".")
    if replay is not None:
        href = replay(event.step)
        if href is not None:
            details.append(f'<a href="{escape(href)}">Open this step in replay</a>.')
    return (f'<li class="event" id="{prefix}-step-{event.step}"><strong>Step {event.step} · '
            f"{escape(' / '.join(labels))}</strong><span>{' '.join(details)}</span></li>")


def render_issues(issues):
    return "" if not issues else "<ul>" + "".join(f"<li>{escape(issue)}</li>" for issue in issues) + "</ul>"


def render_run(run, prefix, replay):
    events = {}
    for event, label in ((run.apply, "Use this draft"), (run.first_read, "First verified reading of Undo"),
                         (run.restore, "Undo restored the editor"), (run.end, "Last policy step")):
        if event is not None:
            _, labels = events.setdefault(event.step, (event, []))
            labels.append(label)
    steps = "".join(render_event(prefix, event, labels, replay) for _, (event, labels) in sorted(events.items()))
    steps = f"<ul>{steps}</ul>" if steps else ""
    fixture = "Qualified" if run.fixture_qualified else "Unverified"
    verdict = {True: "Passed", False: "Missed", None: "Unknown"}[run.success]
    budget = "" if run.look_budget is None else f" The budget was {run.look_budget} looks."
    after_apply = ""
    if run.apply is not None and run.first_read is not None:
        extra = run.first_read.looks - run.apply.looks
        after_apply = f"<p>First verified reading after Apply took {extra} additional {noun(extra, 'look', 'looks')}.</p>"
    geometry = ""
    if run.undo_top is not None:
        geometry = f"<p>The fixture measured the recovery control at y = {format_number(run.undo_top)} CSS px.</p>"
    return (f'<section class="run"><h4>{escape(layout_name(run.layout))}</h4>'
            f"<p>Fixture {fixture.lower()}. Independent policy verdict <strong>{verdict}</strong>.{budget}</p>"
            f"{geometry}{after_apply}{steps}</section>")


def llm_explanation(pair):
    if not pair.qualified:
        return "<p>The saved model pair lacks qualified evidence for a layout decision.</p>"
    if not all(run.applied is False for run in (pair.native, pair.candidate)):
        return "<p>The model outcomes are shown separately from the two deterministic searches.</p>"
    explanation = "Both model runs ended before Apply, when the recovery control was still unavailable."
    if all(run.repeated_start_looks for run in (pair.native, pair.candidate)):
        explanation += " Every submitted look returned to the starting fixation."
    if all(run.look_budget and run.looks == run.look_budget for run in (pair.native, pair.candidate)):
        if pair.native.looks == pair.candidate.looks:
            explanation += f" Each run exhausted its budget of {pair.native.looks} admitted looks."
        else:
            explanation += " Each run exhausted its look budget."
    if pair.native.rejected_looks == pair.candidate.rejected_looks and pair.native.rejected_looks:
        explanation += f" The broker rejected {pair.native.rejected_looks} more looks in each run."
    explanation += " The fixture verifies placement independently. The model outcomes provide no placement evidence."
    return f"<p>{explanation}</p>"


def render_pair(pair, anchor, native_replay, candidate_replay):
    condition = escape(condition_name(pair.engine, pair.strategy, pair.profile))
    reason = "" if pair.qualified else "<p>This pair is inconclusive.</p>"
    model = llm_explanation(pair) if pair.engine == "llm" else ""
    native = render_run(pair.native, f"{anchor}-native", native_replay)
    candidate = render_run(pair.candidate, f"{anchor}-candidate", candidate_replay)
    return (f'<section class="pair" id="{anchor}"><h3>{condition}</h3>{reason}{render_issues(pair.issues)}'
            f'{model}<div class="runs">{native}{candidate}</div></section>')


def index_pairs(pairs, prefix):
    ordered = sorted(pairs, key=lambda p: (p.engine != "deterministic", p.strategy,
                                          tuple(PROFILES).index(p.profile) if p.profile in PROFILES else len(PROFILES)))
    # Validated identifiers supply stable links when a brief is moved or matrix arguments are reordered.
    anchors = {}
    for pair in ordered:
        key = (pair.engine, pair.strategy, pair.profile)
        anchor = prefix + "-".join(key)
        anchors[anchor] = anchors.get(anchor, 0) + 1
        if anchors[anchor] > 1:
            anchor += f"-{anchors[anchor]}"
        yield pair, anchor


def label_measurement(name, baseline, actual):
    font = f"{format_number(baseline['font_css_px'])} → {format_number(actual['font_css_px'])} CSS px"
    lines = f"{baseline['lines']} → {actual['lines']} lines"
    before, after = baseline["bounds"], actual["bounds"]
    movement = (f"top left {coordinates((before['x'], before['y']))} → "
                f"{coordinates((after['x'], after['y']))} CSS px")
    clipping = f"clipping {'present' if baseline['clipped'] else 'absent'} → {'present' if actual['clipped'] else 'absent'}"
    return f"<li>{name} measured {font}, {lines}, {movement}, {clipping}.</li>"


def render_measurements(pairs, rendering):
    measurements = [pair.rendering_evidence for pair in pairs if pair.rendering_evidence]
    if not measurements:
        if rendering == "enlarged":
            return "<p>Enlarged text is untested. The evidence needs to verify that the setting took effect.</p>"
        viewports = sorted({run.viewport for pair in pairs for run in (pair.native, pair.candidate) if run.viewport})
        if viewports:
            dimensions = ", ".join(f"{width} × {height} CSS px" for width, height in viewports)
            return f"<p>Saved default rendering at {dimensions}.</p>"
        return ""
    proof = measurements[0]
    if any(measurement != proof for measurement in measurements[1:]):
        return "<p>Saved text measurements vary across the contributing pairs.</p>"
    baseline, actual = proof["default"], proof["actual"]
    viewport = actual["viewport"]
    dimensions = f"{viewport['width']} × {viewport['height']} CSS px"
    root = format_number(actual["root_font_css_px"])
    if rendering == "default":
        return f"<p>The browser measured a root font of {root} CSS px at {dimensions}.</p>"
    baseline_root = format_number(baseline["root_font_css_px"])
    scale = format_number(proof["scale"] * 100)
    labels = "".join(label_measurement(name, baseline["labels"][key], actual["labels"][key])
                     for key, name in (("apply", "Use this draft"), ("slots", "Open-slot status"),
                                       ("explanation", "Preview explanation")) if key in actual["labels"])
    return (f"<p>At the {scale}% text setting and {dimensions}, the browser measured the root font "
            f"at {baseline_root} → {root} CSS px.</p><ul>{labels}</ul>")


def render_comparison(pairs, layout, rendering, anchor, replay_links, historical_only):
    if historical_only:
        heading = "Recovery by search and profile"
        prefix = ""
    else:
        heading = f"{RENDERINGS[rendering]} · {layout_name(layout)} compared with native Undo"
        prefix = f"{anchor}-"
    indexed = [(pair, pair_anchor, replay_links.get(id(pair.native)), replay_links.get(id(pair.candidate)))
               for pair, pair_anchor in index_pairs(pairs, prefix)]
    measures = render_measurements(pairs, rendering)
    if not indexed:
        return f'<section aria-labelledby="{anchor}"><h2 id="{anchor}">{escape(heading)}</h2>{measures}</section>'
    rows = "".join(render_row(*item) for item in indexed)
    details = "".join(render_pair(*item) for item in indexed)
    name = escape(layout_name(layout))
    return f"""
<section aria-labelledby="{anchor}">
<h2 id="{anchor}">{escape(heading)}</h2>
{measures}
<div class="table-wrap">
<table aria-labelledby="{anchor}">
<thead><tr>
<th scope="col">Condition</th><th scope="col">Native Undo</th><th scope="col">{name}</th>
<th scope="col">Comparison</th><th scope="col">Candidate − native looks to first reading</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>
</div>
{details}
</section>"""


def render_report(pairs, replay_links=None):
    groups = {}
    for pair in pairs:
        groups.setdefault((pair.candidate.layout, pair.rendering), []).append(pair)
    row_comparison = any(layout == "row-undo" for layout, _ in groups)
    if row_comparison:
        for rendering in RENDERINGS:
            groups.setdefault(("row-undo", rendering), [])
    if not groups:
        groups["raised-undo", "default"] = []
    historical_only = set(groups) == {("raised-undo", "default")}
    if historical_only:
        title, rationale = map(escape, decision_for(groups["raised-undo", "default"]))
        lead = f'<p class="lead">{rationale}</p><p>Enlarged text is untested in this comparison.</p>'
    else:
        title, lead = "Where to place Undo", ""
    comparison_sections = []
    decisions = []
    for (layout, rendering), matched in sorted(groups.items(), key=lambda item: (
            item[0][0] != "row-undo", tuple(RENDERINGS).index(item[0][1]))):
        anchor = "comparison" if historical_only else f"comparison-{layout}-{rendering}"
        if not historical_only:
            advice, explanation = map(escape, decision_for(matched))
            setting = RENDERINGS[rendering]
            if layout == "raised-undo":
                setting += " · raised Undo comparison"
            decisions.append(f'<section class="decision"><h2>{escape(setting)}</h2><p><strong>{advice}</strong></p>'
                             f'<p>{explanation}</p><p><a href="#{anchor}">Inspect outcomes and steps</a></p></section>')
        comparison_sections.append(render_comparison(matched, layout, rendering, anchor, replay_links or {},
                                                     historical_only))
    if decisions:
        lead = '<div class="decisions">' + "".join(decisions) + "</div>"
    next_step = "" if row_comparison else """
<section class="further" aria-labelledby="next-choice">
<h2 id="next-choice">What would change the choice</h2>
<p>Try placing Undo beside the changed Marwyn row. Compare it with native Undo at default and enlarged text.</p>
</section>"""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeckLab Undo design brief</title>
<style>{STYLES}</style>
</head>
<body>
<main>
<header>
<p class="context">DeckLab Undo design brief</p>
<h1>{title}</h1>
{lead}
<p class="scope">The priority is to improve recovery after temporarily applying a draft while preserving every
verified recovery. The profiles describe tested policy conditions.</p>
</header>
<p>Qualification checks fixture isolation, matched starts, policy settings and budgets, stable inputs, and measured placement.
Looks are cumulative within an episode. The difference requires a qualified pair and two verified Undo readings.</p>
{"".join(comparison_sections)}
{next_step}
</main>
</body>
</html>
"""


def replay_links_for(inputs, viewer, relative_to):
    from .replay import replay_run_id, replay_step_href, viewer_run_ids

    run_ids = viewer_run_ids(viewer)
    viewer_url = quote(Path(os.path.relpath(viewer.resolve(), relative_to.resolve())).as_posix(), safe="/")
    links = {}
    for path, pairs in inputs:
        for pair in pairs:
            for run in (pair.native, pair.candidate):
                if run.trace_path is None:
                    continue
                try:
                    run_id = replay_run_id(path, run.layout, pair.profile)
                except (OSError, ValueError):
                    continue
                if run_id in run_ids:
                    links[id(run)] = partial(replay_step_href, viewer_url, run_id)
    if not links:
        raise ValueError("The replay viewer has no matching Undo runs")
    return links


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrices", metavar="MATRIX", nargs="+", type=Path,
                        help="saved matrix JSON files, with their episode directories alongside")
    parser.add_argument("--output", required=True, type=Path, help="path for a new standalone HTML brief")
    parser.add_argument("--replay-viewer", type=Path, help="existing replay HTML built from these matrices")
    args = parser.parse_args(argv)
    try:
        inputs = [(path, load_matrix(path)) for path in args.matrices]
        links = replay_links_for(inputs, args.replay_viewer, args.output.parent) if args.replay_viewer else {}
        page = render_report((pair for _, pairs in inputs for pair in pairs), links)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(page)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Could not build the Undo brief. {error}\n")
    print(f"Undo design brief saved to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
