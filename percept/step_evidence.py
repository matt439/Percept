"""Check citations against admitted projected actions and observations."""
import re


def _accepted(step, kind):
    view, action, receipt = (step[key] for key in ("view", "action", "receipt"))
    return (isinstance(action, dict) and action.get("type") == kind and receipt.get("status") == "applied"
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


def _one(step):
    return [] if step is None else [step]
