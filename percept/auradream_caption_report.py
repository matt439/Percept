"""Report the caption decision across both target positions in the gallery bin."""

ORDERS = {"gallery-captions": "Lighthouse first", "gallery-captions-reversed": "Harbour first"}


def caption_decision(indexed_pairs):
    required = {(order, profile) for order in ORDERS for profile in ("reference", "full")}
    present = {(p["scenario"], p["profile"]) for _, p in indexed_pairs}
    if len(present) != len(indexed_pairs):
        raise ValueError("Duplicate gallery caption comparison")
    pairs = [pair for _, pair in indexed_pairs]
    outcomes = {p["outcome"] for p in pairs}
    if present != required or "inconclusive" in outcomes:
        advice = "The caption decision needs qualified reference and full-control comparisons in both image orders."
    elif {"gained", "lost"} <= outcomes:
        advice = "Each caption layout loses a restoration the other preserves. The choice depends on the required path."
    elif outcomes.intersection(("gained", "lost")):
        improved = "gained" if "gained" in outcomes else "lost"
        side = "candidate_run" if improved == "gained" else "baseline"
        profiles = {p["profile"] for p in pairs if p["outcome"] == improved}
        if all(p[side]["verified_success"] for p in pairs if p["profile"] in profiles):
            advice = ("Put the captions below their thumbnails." if improved == "gained" else "Keep the overlaid captions.")
            advice += " This layout gains a restoration and restores Lighthouse in both orders under the search that improved."
        else:
            advice = "The choice remains open. The layout that gained a restoration still missed the other required order."
    else:
        advice = "Moving the captions below the thumbnails gained no verified restoration in either order. The comparison gives no reason to change placement."
    rows = []
    for number, pair in indexed_pairs:
        cells = []
        for side in ("baseline", "candidate"):
            run = pair["baseline" if side == "baseline" else "candidate_run"]
            verified = run["verified_success"]
            result = {True: "Restored", False: "Missed", None: "Unavailable"}[verified]
            reading = run["first_read_step"]
            if reading is not None:
                result += f' · <a href="#pair-{number}-{side}-{reading}">caption read</a>'
            cells.append(f'<td>{result}</td>')
        label = f'{ORDERS[pair["scenario"]]} · {pair["profile"]}'
        rows.append(f'<tr><th scope="row"><a href="#pair-{number}">{label}</a></th>{"".join(cells)}</tr>')
    return ('<article><h3>Where to put captions in the gallery bin</h3>'
            f'<p><strong>{advice}</strong></p><p>Starting in the gallery, open Lighthouse and restore only that image. '
            'Keep Harbour in the bin.</p><table><thead><tr><th scope="col">Starting order and profile</th>'
            '<th scope="col">Overlaid</th><th scope="col">Below thumbnail</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></article>')
