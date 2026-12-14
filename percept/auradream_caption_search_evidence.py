"""Compare caption searches on the same measured image order and layout."""

from .auradream_caption_evidence import caption_action_evidence
from .auradream_caption_report import _action_cell
from .matrix import measured_box
from .step_evidence import _accepted


SEARCH_ORDERS = {"gallery-caption-search": "Lighthouse first", "gallery-caption-search-reversed": "Harbour first"}
_LAYOUTS = (("baseline", "baseline", "caption-below", "Plain name"),
            ("candidate", "candidate_run", "caption-action", "Clickable name"))


def _row_steps(steps, entry, first_read, samples):
    """Locate a projected cue and a paid look into it before the target was identified."""
    cue = None
    if entry is None:
        return None, None
    words = {sample["caption"]: measured_box(sample["word"]) for sample in samples}
    for number in range(entry + 1, first_read or len(steps) + 1):
        step = steps[number - 1]
        view = step["view"]
        regions = view["observed_regions"]
        names = [r for r in regions if r["observed_text_chunks"] == ["Harbour"]
                 and measured_box(r["bounds_css_px"]).fits(words["Harbour"])]
        if len(names) != 1:
            continue
        name = names[0]
        box = measured_box(name["bounds_css_px"])
        for region in regions:
            if (region["observed_text_chunks"] or region["reading_availability"] != "look_again"
                    or region["perceived_affordance"] != name["perceived_affordance"]
                    or region["geometry_quality"] == "uncertain"):
                continue
            other = measured_box(region["bounds_css_px"])
            if (not other.overlaps(words["Lighthouse"])
                    or (other.x < box.x + box.width and box.x < other.x + other.width)
                    or abs(box.centre()[1] - other.centre()[1]) > view["geometry_grid_css_px"]):
                continue
            cue = cue or number
            if not _accepted(step, "look") or not other.contains(**step["action"]["point_css_px"]):
                continue
            following = steps[number]["view"] if number < len(steps) else None
            if (not following or following["view_id"] != step["receipt"]["new_view_id"]
                    or following["fixation_css_px"] != step["action"]["point_css_px"]
                    or following["budgets"]["looks_remaining"] != view["budgets"]["looks_remaining"] - 1):
                raise ValueError("A look at the unread neighbour needs its charged, refixated next view")
            return cue, number
    return cue, None


def caption_search_evidence(trace, evaluation, summary):
    evidence = caption_action_evidence(trace, evaluation, summary)
    cue, followed = _row_steps(trace["trace"], evidence["bin_entry_step"], evidence["first_read_step"],
                               summary["selection_probe"].get("policy_bin_captions", ()))
    return dict(evidence, row_cue_step=cue, row_look_step=followed)


def _matched(left, right, layout):
    # The strategy name lives on the pair. The full history inputs remain comparable,
    # including the policy implementation hash, measured rendering and fixture data.
    fields = ("start_sha256", "history_inputs", "seed", "budgets", "original_box", "displacement_css_px")
    if not all(left.get(k) is not None and left[k] == right.get(k) for k in fields):
        return False
    rendering = left["history_inputs"]["rendering"]
    viewport = rendering["viewport"]
    return (left["layout"] == right["layout"] == layout and left["budgets"]["looks_remaining"] == 40
            and rendering["name"] == "default" and rendering["scale"] == 1
            and (viewport["width"], viewport["height"]) == (960, 720))


def _advice(paths):
    if len(paths) != 4:
        return "The search decision needs matched, qualified 40-look comparisons in both image orders on both layouts."
    gained = []
    for _, _, layout, label in _LAYOUTS:
        first_old, first_new = paths["gallery-caption-search", layout]
        second_old, second_new = paths["gallery-caption-search-reversed", layout]
        restored = (first_old, first_new, second_new)
        if (all(run["verified_success"] and run["first_selection"]["image"] == "Lighthouse" for run in restored)
                and not second_old["verified_success"] and second_new["row_look_step"] is not None
                and second_new["first_read_step"] == second_new["row_look_step"] + 1):
            gained.append(label.lower())
    if len(gained) == 2:
        return ("Use the caption-row search for this task on both layouts. Looking at the unread neighbour revealed "
                "Lighthouse in the second position and enabled selective restoration. Both first-image paths still worked.")
    if gained:
        return (f"The {gained[0]} layout gained second-image restoration after the row look and preserved "
                "first-image restoration. Only that layout met both conditions.")
    return ("The comparison did not demonstrate both a new second-image restoration from the row look "
            "and preservation of first-image restoration on either layout.")


def _search_cell(number, side, run):
    parts = []
    cue, followed = run.get("row_cue_step"), run.get("row_look_step")
    if cue is not None:
        parts.append(f'<a href="#pair-{number}-{side}-{cue}">Read Harbour beside an unread region</a>')
        if followed is not None:
            parts.append(f'<a href="#pair-{number}-{side}-{followed}">Looked at the unread neighbour</a>')
        else:
            parts.append("No look at the unread neighbour while Harbour was visible")
    parts.append(_action_cell(number, side, run))
    return "<br>".join(parts)


def caption_search_decision(indexed_pairs):
    by_condition = {}
    for number, pair in indexed_pairs:
        key = pair["scenario"], pair["scan_strategy"]
        if key in by_condition:
            raise ValueError("Duplicate caption search condition")
        by_condition[key] = number, pair
    rows, matched_paths = [], {}
    for scenario, order in SEARCH_ORDERS.items():
        for side, field, layout, label in _LAYOUTS:
            runs, cells = [], []
            for strategy in ("coverage", "caption-row"):
                measured = by_condition.get((scenario, strategy))
                if measured is None:
                    cells.append("Unmeasured")
                    continue
                number, pair = measured
                run = pair[field]
                cells.append(_search_cell(number, side, run))
                if pair["comparable"] and pair["profile"] == "reference":
                    runs.append(run)
            if len(runs) == 2 and _matched(*runs, layout):
                matched_paths[scenario, layout] = runs
            rows.append(f'<tr><th scope="row">{order} · {label}</th>'
                        f'<td>{cells[0]}</td><td>{cells[1]}</td></tr>')
    return ('<article><h3>Can looking along the caption row recover the second image?</h3>'
            f'<p><strong>{_advice(matched_paths)}</strong></p>'
            '<table><thead><tr><th scope="col">Image order and layout</th><th scope="col">Coverage search</th>'
            f'<th scope="col">Caption-row search</th></tr></thead><tbody>{"".join(rows)}</tbody></table></article>')
