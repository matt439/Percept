"""Explain the qualified gallery Restore placements at fixed widths and text sizes."""
from html import escape


_TEXT = {"default": "default text", "enlarged": "125% text"}


def _extent(box):
    return f'{box["width"]:g} × {box["height"]:g}'


def rendering_measurements(observation):
    placed = observation["placed"]
    box = placed["control_box"]
    rows = []
    for key, label in (("action", "Restore"), ("prompt", "Image prompt")):
        measured = placed["labels"][key]
        lines = measured["lines"]
        clip = "clipped" if measured["clipped"] else "unclipped"
        rows.append(f'<li>{label} · {lines} line{"s" if lines != 1 else ""}, {clip}.</li>')
    hit = "Restore" if placed["center_hit"] else "outside Restore"
    return (f'<p>Measured viewport {_extent(observation["viewport"])} CSS px. '
            f'Restore text {observation["font_css_px"]:g} CSS px. '
            f'Lightbox layout {escape(observation["layout_direction"])}.</p>'
            f'<p>Profile aperture {_extent(observation["aperture_css_px"])} CSS px, '
            f'reading area {_extent(observation["reading_area_css_px"])} CSS px.</p>'
            f'<p>Restore starts at ({box["x"]:.1f}, {box["y"]:.1f}) and measures {_extent(box)} CSS px. '
            f'Center hit test · {hit}.</p><ul>{"".join(rows)}</ul>')


def _preference(pair):
    if not pair["comparable"]:
        return "Unqualified"
    if pair["outcome"] == "gained":
        return "Only upper-left restored the image"
    if pair["outcome"] == "lost":
        return "Only native restored the image"
    if not pair["baseline"]["verified_success"]:
        return "Neither restored the image"
    delta = pair["observed_look_delta"]
    if delta is None:
        return "Both restored the image"
    if delta == 0:
        return "Equal looks to first reading"
    placement = "Native" if delta > 0 else "Upper-left"
    return f'{placement} saved {abs(delta)} look{"s" if abs(delta) != 1 else ""}'


def _reading_cell(number, side, run):
    verdict = {True: "Restored", False: "Missed", None: "Unavailable"}[run["verified_success"]]
    step = run["first_read_step"]
    if step is None:
        return f'{verdict} · no verified reading'
    looks = run["first_read_looks"]
    return f'{verdict} · <a href="#pair-{number}-{side}-{step}">{looks} look{"s" if looks != 1 else ""}</a>'


def _fixed_comparison(condition, left, right):
    if not left or not right:
        return ""
    first, second = left[1], right[1]
    if not (first["comparable"] and second["comparable"]):
        result = "At least one pair did not qualify."
    elif all(p["outcome"] == "unchanged" and p["baseline"]["verified_success"] for p in (first, second)):
        before, after = (p["observed_look_delta"] for p in (first, second))
        result = f'Upper-left minus native changed from {before:+d} to {after:+d} looks.'
        if before == after:
            result = f'Upper-left minus native stayed at {before:+d} looks.'
        elif before * after < 0:
            result += " The placement needing fewer looks reversed."
    else:
        result = f'{_preference(first)} → {_preference(second)}.'
    return f'<li>{condition} · {result}</li>'


def _recommendation(pairs):
    qualified = [p for p in pairs if p["comparable"]]
    outcomes = {p["outcome"] for p in qualified}
    if not qualified:
        return "The selected renderings leave Restore placement open."
    if {"gained", "lost"} <= outcomes:
        return "Each placement preserves a recovery the other loses. Choose by rendering."
    if "lost" in outcomes:
        return "Keep native Restore to preserve recovery in the qualified renderings."
    if "gained" in outcomes:
        return "Use upper-left Restore to preserve recovery in the qualified renderings."
    recovered = [p["observed_look_delta"] for p in qualified if p["baseline"]["verified_success"]]
    if not recovered:
        return "Neither placement recovered the image in the qualified renderings."
    if min(recovered) < 0 < max(recovered):
        return "Both placements preserve the same recoveries. Which takes fewer looks depends on the rendering."
    if max(recovered) > 0:
        return "Keep native Restore. It preserves the same recoveries and takes fewer looks in at least one rendering."
    if min(recovered) < 0:
        return "Use upper-left Restore. It preserves the same recoveries and takes fewer looks in at least one rendering."
    return "Both placements recovered under the same conditions with equal looks to first reading."


def viewport_decisions(indexed_pairs):
    cells = {(w, p["rendering"]): (n, p) for w, n, p in indexed_pairs}
    if len(cells) != len(indexed_pairs):
        raise ValueError("A viewport comparison contains a duplicate rendering")
    rows = []
    for width, number, pair in indexed_pairs:
        link = f'<a href="#pair-{number}">{width} px · {_TEXT[pair["rendering"]]}</a>'
        native = _reading_cell(number, "baseline", pair["baseline"])
        moved = _reading_cell(number, "candidate", pair["candidate_run"])
        rows.append(f'<tr><th scope="row">{link}</th><td>{native}</td><td>{moved}</td>'
                    f'<td>{_preference(pair)}</td></tr>')
    cross = []
    widths = sorted({width for width, _, _ in indexed_pairs}, reverse=True)
    for width in widths:
        cross.append(_fixed_comparison(f'At {width} px, default to 125% text',
                                       cells.get((width, "default")), cells.get((width, "enlarged"))))
    if len(widths) == 2:
        wide, narrow = widths
        for text, label in _TEXT.items():
            cross.append(_fixed_comparison(f'At {label}, {wide} to {narrow} px',
                                           cells.get((wide, text)), cells.get((narrow, text))))
    comparisons = f'<ul>{"".join(cross)}</ul>' if any(cross) else ''
    advice = _recommendation([pair for _, _, pair in indexed_pairs])
    if any(not p["comparable"] for _, _, p in indexed_pairs):
        advice += " Unqualified renderings leave the choice open."
    return (f'<article><h3>Where to put Restore as width and text size change</h3><p><strong>{advice}</strong></p>'
            '<p>First preserve verified recovery, then compare paid looks to first reading under the same '
            'reference search. Each rendering uses a 720 CSS px viewport height.</p>'
            '<table><thead><tr><th scope="col">Rendering</th><th scope="col">Native</th>'
            '<th scope="col">Upper-left</th><th scope="col">Placement result</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>{comparisons}</article>')
