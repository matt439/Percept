"""Publish the two default-text previews with the count, Apply and actual Undo evidence."""
from html import escape
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from .apply_label_brief import _reading_link
from .benchmark import save
from .count_undo_brief import _miss_evidence, _name, _recovery
from .decklab import PIN
from .preview_height_brief import _paired_paths
from .undo_placement_brief import _episode, _link, _page, _replay


WIDTHS = (375, 393)
ARMS = {"ordinary": "Ordinary preview", "revised": "Count above Apply"}
PRIORITY = ("Use the enlarged design at default text if it preserves the supported count, Apply click and "
            "verified Undo recovery for all four constrained paths and both full structured controls at each width. "
            "Otherwise retain the ordinary default preview if it meets all those requirements.")


def _met(run, profile):
    return bool(run["count_citations"] and run["label_evidence"]["draft_changed"] and run["label_evidence"]["click"]
                and run["recovered"] and run["actual_route"] in ("native", "secondary")
                and (profile != "full" or run["policy_passed"]))


def decision(by_width):
    """Select a preview only if all its required paths and full controls at both widths succeed."""
    if set(by_width) != set(WIDTHS):
        raise ValueError("The default preview decision requires both 375 and 393 px")
    missed = {arm: [] for arm in ARMS}
    for width in WIDTHS:
        for pair in _paired_paths(by_width[width]):
            for arm in ARMS:
                if not _met(pair[arm], pair["profile"]):
                    missed[arm].append(f'{width} px · {_name(pair)}')
    if not missed["revised"]:
        status = "use-revised"
        advice = ("Use the count above the short Apply button with native and raised Undo at both text sizes. "
                  "At default text this preview preserved every required recovery at both phone widths.")
    elif not missed["ordinary"]:
        status = "keep-ordinary"
        advice = ("Keep the ordinary preview at default text and the count above Apply at 125%. "
                  "Only the ordinary default preview preserved every required recovery across both widths.")
    else:
        status = "inconclusive"
        advice = ("Retain the ordinary default preview and its previously qualified split-count reader. "
                  "With the word-following reader, neither preview met the recovery requirements at both widths. "
                  "Keep the count above Apply with raised Undo at 125%.")
    return dict(status=status, recommendation=advice, missed_paths=missed)


def _public_pair(folder, width, pair):
    path = {key: pair[key] for key in ("profile", "search", "difference_in_looks_to_supported_count",
                                       "difference_in_looks_to_first_undo")}
    for arm, label in ARMS.items():
        row, steps = pair[arm]
        if (row["layout"] != "native-plus-raised" or not all(row[k] for k in (
                "fixture_qualified", "fixture_intact", "policy_valid"))
                or steps[0]["view"]["viewport_css_px"] != {"width": width, "height": 852}):
            raise ValueError("Each replay requires an intact, qualified raised Undo fixture at its reported width")
        replay = f'replay/w{width}-default-{pair["profile"]}-{pair["search"]}-{arm}.html'
        run = _episode(row, steps, replay)
        for key in ("count_citations", "partial_readings", "looks_to_supported_count", "looks_remaining_at_stop",
                    "label_evidence"):
            run[key] = row[key]
        if not run["recovered"]:
            run["miss_evidence"] = _miss_evidence(row, steps, run, pair["profile"])
        title = f"{width} px · {_name(pair)} · {label}"
        _replay(folder, row, steps, run, title, f"width-{width}")
        path[arm] = run
    return path


def _cell(run):
    count = "Verified 98 open slots" if run["count_citations"] else "Count unverified"
    readings = run["count_citations"] or run["partial_readings"]
    if readings:
        count += " · " + ", ".join(_reading_link(run, c) for c in readings)
    click = run["label_evidence"]["click"]
    if click:
        step = click["step"]
        applied = _link(run, step, f'Clicked “{click["label"]}” at step {step} with {run["looks_left_at_apply"]} looks left')
    else:
        applied = "Draft unchanged"
    return "<br>".join((count, applied, _recovery(run, "native-plus-raised")))


def _condition(folder, width, pairs):
    pairs = _paired_paths(pairs)
    paths = [_public_pair(folder, width, p) for p in pairs]
    totals = {arm: dict(
        constrained=sum(_met(p[arm], p["profile"]) for p in paths if p["profile"] != "full"),
        full=sum(_met(p[arm], "full") for p in paths if p["profile"] == "full"))
        for arm in ARMS}
    row = pairs[0]["ordinary"][0]
    return dict(width=width, pairs=paths, geometry=pairs[0]["geometry"], recovery_totals=totals,
                fixtures=len(paths) * len(ARMS), policy_passes=sum(p[a]["policy_passed"] for p in paths for a in ARMS),
                runtime=dict(browser=row["browser_version"], playwright=row["playwright_version"]))


def _section(condition):
    width = condition["width"]
    totals, headers, rows = [], [], []
    for arm, label in ARMS.items():
        total = condition["recovery_totals"][arm]
        missed = [p for p in condition["pairs"] if not _met(p[arm], p["profile"])]
        misses = ", ".join(_link(p[arm], p[arm]["decisive_step"], _name(p)) for p in missed)
        detail = " Missed " + misses + "." if misses else ""
        words = condition["geometry"][arm]["count_words"]
        lines = [f'“{escape(" ".join(word["text"] for word in group))}” at y = {y:.2f}'
                 for y, group in groupby(words, key=lambda word: word["y"])]
        totals.append(f'<li>{label} · {total["constrained"]}/4 constrained paths and '
                      f'{total["full"]}/2 full structured controls met the recovery requirement.{detail} '
                      f'The count rendered as {" and ".join(lines)} CSS px.</li>')
        headers.append(f'<th scope="col">{label}</th>')
    for pair in condition["pairs"]:
        costs = []
        for key, name in (("difference_in_looks_to_supported_count", "Count"), ("difference_in_looks_to_first_undo", "Undo")):
            delta = pair[key]
            costs.append(f'{name} {delta:+d}' if delta is not None else f'{name} difference unset')
        cost_line = f'<small>Paid looks compared with ordinary · {" · ".join(costs)}</small>'
        rows.append(f'<tr><th scope="row">{_name(pair)}</th>'
                    f'<td data-layout="{ARMS["ordinary"]}">{_cell(pair["ordinary"])}</td>'
                    f'<td data-layout="{ARMS["revised"]}">{_cell(pair["revised"])}{cost_line}</td></tr>')
    return (f'<section id="width-{width}"><h2>{width} × 852 CSS px at default text</h2><ul>{"".join(totals)}</ul>'
            f'<div class="scroll"><table><thead><tr><th scope="col">Search</th>{"".join(headers)}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p>All {condition["fixtures"]} fixtures qualified and completed cleanup. Independent policy verdicts '
            f'passed in {condition["policy_passes"]} episodes. Each fixture also exercised both installed Undo '
            'buttons from a fresh Apply and checked the restored editor.</p></section>')


def write_brief(output, by_width):
    """Build the combined decision and its projected replays in a fresh directory."""
    if set(by_width) != set(WIDTHS):
        raise ValueError("The default preview brief requires both 375 and 393 px")
    output = Path(output).absolute()
    if output.exists():
        raise ValueError("Choose a fresh output directory for the default preview brief")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".default-preview-") as tmp:
        folder = Path(tmp) / "brief"
        (folder / "replay").mkdir(parents=True)
        conditions = [_condition(folder, width, by_width[width]) for width in WIDTHS]
        if conditions[0]["runtime"] != conditions[1]["runtime"]:
            raise ValueError("The default preview widths used different browser or Playwright versions")
        result = dict(version=1, application_revision=PIN, widths=list(WIDTHS), height=852, text_scale=1, dpr=2,
                      reader="word-following", fixation="viewport centre", max_looks=40, undo="native-plus-raised",
                      priority=PRIORITY, conditions=conditions, **decision({c["width"]: c["pairs"] for c in conditions}))
        outcomes = []
        for condition in conditions:
            width = condition["width"]
            counts = [sum(condition["recovery_totals"][arm].values()) for arm in ARMS]
            outcome = (f"Ordinary restored {counts[0]}/6 paths and count above Apply restored {counts[1]}/6."
                       if any(counts) else "Neither preview restored any of the six paths.")
            if all(not p[arm]["count_citations"] for p in condition["pairs"] for arm in ARMS):
                outcome += " Both full controls and all four constrained searches stopped before verifying the count."
            outcomes.append(f'<li><a href="#width-{width}">{width} px</a> · {outcome}</li>')
        html = (f'<section><h2>Which preview should DeckLab use at default text?</h2>'
                f'<p><strong>{escape(result["recommendation"])}</strong></p>'
                f'<ul>{"".join(outcomes)}</ul>'
                '<p>The earlier two-width enlarged Undo placement study restored all six paths per width with the '
                'count above Apply and a second Undo 300 CSS px above native. The separate split-count placement '
                'study restored all six on the ordinary default preview with a reader that can join a bare number '
                'to “open slots” on the following line. These default-text runs compare the revised '
                'preview with the body count and “Use this draft” button. Each paired search uses the '
                'word-following reader, a centre start, 40 paid looks and both Undo buttons. Its word-following '
                'rule joins neighbouring words on one line. The reader also recognizes “98 open” followed by '
                '“slots” on the next line.</p></section>' + "".join(_section(c) for c in conditions))
        save(folder / "decision.json", result)
        (folder / "index.html").write_text(_page("DeckLab draft preview at default text", html), encoding="utf-8")
        folder.rename(output)
    return result
