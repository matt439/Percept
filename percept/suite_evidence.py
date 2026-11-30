"""Link task evaluator milestones to the projected steps that show them."""

import re

from .matrix import measured_box
from .undo_evidence import _click, _region


def _accepted(step, kind):
    view, action, receipt = (step[key] for key in ("view", "action", "receipt"))
    return (action.get("type") == kind and receipt.get("status") == "applied"
            and action.get("action_id") is not None and action["action_id"] == receipt.get("action_id")
            and view["view_id"] == action.get("view_id") == receipt.get("view_id"))


def _milestone(label, verified, steps=None):
    return {"label": label, "verified": verified is True, "citation_required": steps is not None,
            "steps": sorted(set(steps or ())) if verified is True else []}


def _looks_before(steps, index):
    return sum(_accepted(step, "look") for step in steps[:index - 1])


def _result(steps, milestones, first, treatment_reached):
    looks = None if first is None else _looks_before(steps, first)
    return dict(milestones=milestones, first_read_step=first, first_read_looks=looks,
                treatment_reached=treatment_reached if type(treatment_reached) is bool else None)


def _word_steps(steps, refs, words, affordance, *, label_words=()):
    if not isinstance(refs, list) or not refs or not all(
            isinstance(ref, dict) and isinstance(ref.get("view_id"), str) and isinstance(ref.get("ref"), str)
            for ref in refs):
        return []
    wanted = {(ref["view_id"], ref["ref"]) for ref in refs}
    needed = set(words)
    found, tokens, evidence = set(), set(), []
    for index, step in enumerate(steps, 1):
        view = step["view"]
        for region in view["observed_regions"]:
            ref = view["view_id"], region["ref"]
            if ref not in wanted or ref in found or (affordance and region["perceived_affordance"] != affordance):
                continue
            if affordance == "button_like" and region["pointer_permission"] != "click_and_hover":
                continue
            matched = set()
            for chunk in region["observed_text_chunks"] or ():
                observed = tuple(re.findall(r"[a-z0-9]+", chunk.casefold()))
                if label_words and not any(label_words[i:i + len(observed)] == observed for i in range(len(label_words))):
                    continue
                matched.update(needed.intersection(observed))
            if matched:
                found.add(ref)
                tokens.update(matched)
                evidence.append(index)
    return sorted(set(evidence)) if found == wanted and needed <= tokens else []


def _answer(steps, label, verified, key, value, words, affordance="text_block"):
    """Look up only the answer refs a policy submitted and the evaluator accepted."""
    evidence = []
    if verified and steps and _accepted(steps[-1], "stop"):
        answers = [item for item in steps[-1]["action"]["answer_items"]
                   if item["question_key"] == key and type(item["value"]) is type(value)
                   and item["value"] == value]
        if len(answers) == 1:
            evidence = _word_steps(steps, answers[0]["evidence"], words, affordance)
    return _milestone(label, verified, evidence)


def _button_click(steps, labels, *, after=0, prefix=None):
    """Return a 1-based accepted click on its own visible label fragment."""
    for index, step in enumerate(steps[after:], after + 1):
        if not _accepted(step, "pointer") or step["action"].get("operation") != "click":
            continue
        action = step["action"]
        for region in step["view"]["observed_regions"]:
            if (region["ref"] != action.get("perceived_ref") or region["perceived_affordance"] != "button_like"
                    or region["pointer_permission"] != "click_and_hover"):
                continue
            box = measured_box(region["bounds_css_px"])
            point = action["point_css_px"]
            if box and box.contains(point["x"], point["y"]) and any(
                    chunk in labels or (prefix and chunk.startswith(prefix))
                    for chunk in region["observed_text_chunks"] or ()):
                return index
    return None


def _one(step):
    return [] if step is None else [step]


def _draft(steps, evaluation, summary):
    answer = _answer(steps, "Open-slot count supported by observed words",
                     evaluation.get("answer_correct") is True and evaluation.get("observed_answer_supported") is True,
                     "slots", 98, ("98", "open", "slots"))
    applied, restored = evaluation.get("applied"), evaluation.get("restored")
    apply_step = _button_click(steps, ("Use this draft", "Use this", "this draft")) if applied is True else None
    first = undo_step = None
    undo = measured_box(summary.get("undo_treatment", {}).get("after"))
    if apply_step and undo:
        for index, step in enumerate(steps[apply_step:], apply_step + 1):
            view = step["view"]
            matches = [region for region in view["observed_regions"]
                       if region["observed_text_chunks"] == ["Undo"]
                       and _region(view, undo, ref=region["ref"]) is not None]
            if len(matches) == 1:
                if first is None:
                    first = index
                if (restored is True and _accepted(step, "pointer")
                        and step["action"].get("perceived_ref") == matches[0]["ref"]
                        and _click(step, undo, view, step["receipt"])):
                    undo_step = index
                    break
    return [answer, _milestone("Temporary draft applied", applied, _one(apply_step)),
            _milestone("Undo read after Apply", first is not None, _one(first)),
            _milestone("Original editor restored", restored, _one(undo_step))], first


def undo_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    milestones, first = _draft(steps, evaluation, summary)
    return _result(steps, milestones, first, evaluation.get("applied"))


def csv_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    metrics = trace.get("metrics", {})
    # The source-identified label can be readable even when the button is partially
    # offscreen and its words are projected as plain text without pointer permission.
    acquired = _word_steps(steps, metrics.get("target_read_evidence"), ("blank", "collection"),
                           None, label_words=("download", "blank", "collection", "csv"))
    # The broker records the original button's source and token positions while
    # projecting. Check the cited observations and their charged look count.
    looks = metrics.get("looks_before_target_read")
    if acquired and (type(looks) is not int or looks != _looks_before(steps, acquired[-1])):
        acquired = []
    template = _answer(steps, "Blank template identified from cited words",
                       evaluation.get("template_observation_supported"), "blank_template", True,
                       ("blank", "collection"), "button_like")
    milestones = [
        _milestone("Blank template label acquired", bool(acquired), acquired),
        _answer(steps, "Set code supported by observed words", evaluation.get("set_code_supported"),
                "set_code", "set code", ("set", "code")),
        _answer(steps, "Collector number supported by observed words", evaluation.get("collector_number_supported"),
                "collector_number", "collector number", ("collector", "number")),
        template,
        _milestone("Template visible when evaluated", evaluation.get("template_visible")),
        _milestone("Import guidance verified", evaluation.get("guidance_verified")),
    ]
    first = max(acquired, default=None)
    return _result(steps, milestones, first, evaluation.get("guidance_opportunity"))


def _search_field(region):
    if region["perceived_affordance"] != "text_field_like" or not region["can_type_if_focused"]:
        return False
    return any("commander" in chunk.casefold().split()
               and chunk.casefold() in "find a commander by name"
               for chunk in region["observed_text_chunks"] or ())


def commander_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    first = query = None
    for index, step in enumerate(steps, 1):
        view = step["view"]
        if first is None and any(_search_field(region) for region in view["observed_regions"]):
            first = index
        if _accepted(step, "type_text"):
            focused = any(region["ref"] == view["focus_ref"] and region["can_type_if_focused"]
                          and region["perceived_affordance"] == "text_field_like"
                          and "focus_ring" in region["visible_cues"] for region in view["observed_regions"])
            if focused and step["action"].get("text", "").strip().casefold() == "marwyn":
                query = index
            break
    selected = _button_click(steps, ("Marwyn, the Nurturer",), prefix="Marwyn,", after=query) if query else None
    request = _button_click(steps, ("Build from cards free tonight", "Build from cards", "from cards free",
                                    "free tonight"), after=selected) if selected else None
    draft, _ = _draft(steps, evaluation, summary)
    milestones = [
        _milestone("Search field identified from its placeholder", first is not None, _one(first)),
        _milestone("Focused search returned the intended commander", evaluation.get("submitted_matching_search"),
                   _one(query)),
        _milestone("Marwyn selected", evaluation.get("selected_commander"), _one(selected)),
        _milestone("Draft requested for the selected commander", evaluation.get("requested_draft_for_selection"),
                   _one(request)),
        *draft,
    ]
    return _result(steps, milestones, first, evaluation.get("search_opportunity"))
