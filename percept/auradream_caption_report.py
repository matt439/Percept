"""Report the caption decision across both target positions in the gallery bin."""
from html import escape


ORDERS = {"gallery-captions": "Lighthouse first", "gallery-captions-reversed": "Harbour first"}
ACTION_ORDERS = {"gallery-caption-action": "Lighthouse first", "gallery-caption-action-reversed": "Harbour first"}
ROW_PLACEMENT_ORDERS = {"gallery-caption-row-placement": "Lighthouse first",
                        "gallery-caption-row-placement-reversed": "Harbour first"}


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


def _action_advice(indexed_pairs):
    paths = {(pair["scenario"], pair["profile"]) for _, pair in indexed_pairs}
    required = {(order, profile) for order in ACTION_ORDERS for profile in ("reference", "full")}
    if len(paths) != len(indexed_pairs):
        raise ValueError("Duplicate caption activation comparison")
    if paths != required or any(not pair["comparable"] for _, pair in indexed_pairs):
        return "The decision needs qualified comparisons in both image orders for both profiles."
    pairs = [pair for _, pair in indexed_pairs]
    gains = [pair for pair in pairs if pair["outcome"] == "gained"]
    losses = [pair for pair in pairs if pair["outcome"] == "lost"]
    if gains and losses:
        return "Each layout gains a selective restoration on a path that the other layout loses."
    if gains or losses:
        changed = gains or losses
        side = "candidate_run" if gains else "baseline"
        profiles = {p["profile"] for p in changed}
        complete = all(p[side]["verified_success"] for p in pairs if p["profile"] in profiles)
        if complete:
            choice = "Make the image names clickable." if gains else "Keep the plain image names."
            return choice + " The gaining layout restored only Lighthouse in both orders for the search that improved."
        return "One layout gained a selective restoration, but the improved search still missed the other order."
    if not any(p[side]["treatment_reached"] for p in pairs for side in ("baseline", "candidate_run")):
        return "No policy entered Bin. The searches did not reach the image names."
    return "Making the image names clickable produced the same selective restoration outcomes in both orders."


def _action_cell(number, side, run):
    def cite(step, label):
        return f'<a href="#pair-{number}-{side}-{step}">{escape(label)}</a>'

    if run.get("verified_success") is None:
        return "Unassessed"
    final = run["final_images"]
    inventory = ("Gallery · " + escape(", ".join(final["gallery"]) or "empty")
                 + ". Bin · " + escape(", ".join(final["bin"]) or "empty") + ".")
    if run["bin_entry_step"] is None:
        return cite(run["terminal_step"], "Stopped before entering Bin") + "<br>" + inventory
    parts = [cite(run["bin_entry_step"], "Entered Bin")]
    reading = run["first_read_step"]
    parts.append(cite(reading, f'Read Lighthouse after {run["first_read_looks"]} looks')
                 if reading is not None else "Lighthouse unread")
    selected = run["first_selection"]
    if selected:
        parts.append(cite(selected["step"], f'First opened {selected["image"]} via {selected["route"]}'))
    else:
        parts.append(cite(run["terminal_step"], "No image opened"))
    if run["restore_step"] is not None:
        parts.append(cite(run["restore_step"], "Restored only Lighthouse"))
    parts.append(inventory)
    return "<br>".join(parts)


def caption_action_decision(indexed_pairs):
    rows = []
    for number, pair in indexed_pairs:
        cells = [_action_cell(number, side, pair[key]) for side, key in (
            ("baseline", "baseline"), ("candidate", "candidate_run"))]
        profile = {"reference": "Reference", "full": "Full structured"}[pair["profile"]]
        rows.append(f'<tr><th scope="row"><a href="#pair-{number}">{ACTION_ORDERS[pair["scenario"]]} · '
                    f'{profile}</a></th><td>{cells[0]}</td><td>{cells[1]}</td></tr>')
    return ('<article><h3>Should the name below an image open it?</h3>'
            f'<p><strong>{_action_advice(indexed_pairs)}</strong></p>'
            '<p>Start in the gallery, open Bin and restore Lighthouse while leaving Harbour binned. '
            'Each first selection links to its actual browser input.</p><table><thead><tr>'
            '<th scope="col">Order and profile</th><th scope="col">Plain name</th>'
            '<th scope="col">Clickable name</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></article>')


def _matched_placement(pair):
    if (not pair["comparable"] or pair["profile"] != "reference" or pair["scan_strategy"] != "caption-row"
            or pair["rendering"] != "default"):
        return False
    native, below = pair["baseline"], pair["candidate_run"]
    if native["layout"] != "native" or below["layout"] != "caption-below":
        return False
    if not all(native.get(k) is not None and native[k] == below.get(k)
               for k in ("start_sha256", "seed", "original_box", "history_inputs", "budgets")):
        return False
    measured = native["history_inputs"]["rendering"]
    viewport = measured["viewport"]
    return (native["budgets"]["looks_remaining"] == 40 and measured["name"] == "default" and measured["scale"] == 1
            and (viewport["width"], viewport["height"]) == (960, 720))


def _row_placement_advice(indexed_pairs):
    orders = {pair["scenario"] for _, pair in indexed_pairs}
    if len(orders) != len(indexed_pairs):
        raise ValueError("Duplicate caption-row placement comparison")
    if orders != ROW_PLACEMENT_ORDERS.keys() or not all(_matched_placement(pair) for _, pair in indexed_pairs):
        return ("The placement decision needs qualified, matched 40-look caption-row searches in both image orders "
                "at 960 × 720 and default text.")
    restored = {}
    for side in ("baseline", "candidate_run"):
        restored[side] = {pair["scenario"] for _, pair in indexed_pairs if pair[side]["verified_success"]}
    native, below = restored["baseline"], restored["candidate_run"]
    if native == below:
        return "The two placements produced the same selective restoration outcomes in both image orders."
    if native and below and not native.intersection(below):
        return "Each placement restores Lighthouse in an order the other placement misses."
    if len(below) == 2:
        return "Put the captions below their thumbnails. Only this placement restored Lighthouse in both bin orders."
    if len(native) == 2:
        return "Keep the overlaid captions. Only this placement restored Lighthouse in both bin orders."
    return "One placement gains a selective restoration, but the same placement still misses the other required order."


def caption_row_placement_decision(indexed_pairs):
    advice = _row_placement_advice(indexed_pairs)
    rows = []
    for number, pair in indexed_pairs:
        cells = []
        for side, field in (("baseline", "baseline"), ("candidate", "candidate_run")):
            run = pair[field]
            cell = _action_cell(number, side, run)
            if run.get("looks") is not None and run.get("terminal_step") is not None:
                cell += f'<br><a href="#pair-{number}-{side}-{run["terminal_step"]}">{run["looks"]} looks in total</a>'
            cells.append(f"<td>{cell}</td>")
        order = ROW_PLACEMENT_ORDERS[pair["scenario"]]
        rows.append(f'<tr><th scope="row"><a href="#pair-{number}">{order}</a></th>{"".join(cells)}</tr>')
    return ('<article><h3>Where should captions sit with the caption-row search?</h3>'
            f'<p><strong>{advice}</strong></p><table><thead><tr><th scope="col">Bin order</th>'
            '<th scope="col">Overlaid caption</th><th scope="col">Plain name below the thumbnail</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></article>')
