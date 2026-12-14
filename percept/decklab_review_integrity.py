"""Verify saved workflow projections and the policy's reading/action citations."""

import json

from .core import Box
from .decklab_review_policy import PROFILES, ReviewStep
from .demo import load_persona
from .replay import _valid_steps


def _verify_citation(event, lookup, expected_mode, target, *, action_required=False):
    row, looks = lookup[event["view_id"]]
    if event["look"] != looks or event["mode"] != expected_mode or event["step"] != 1:
        raise ValueError("The milestone does not match its recorded condition or paid look count")
    region = next(region for region in row["view"]["observed_regions"] if region["ref"] == event["ref"])
    label = event["observed_text"]
    if label not in (region["observed_text_chunks"] or ()) or not target.match(label):
        raise ValueError("The claimed label does not match a text chunk in the cited projection")
    if expected_mode == "click" and region["pointer_permission"] != "click_and_hover":
        raise ValueError("The claimed control was not actionable in the cited view")
    if action_required:
        action = row["action"]
        if (action["type"] != "pointer" or action["operation"] != "click" or action["perceived_ref"] != event["ref"]
                or action["action_id"] != event["action_id"] or row["receipt"]["status"] != "applied"
                or not Box(**region["bounds_css_px"]).contains(**action["point_css_px"])):
            raise ValueError("The claimed click does not match an admitted point and receipt")


def validate_trial(path, trial, scene):
    evidence = json.loads(path.read_text(encoding="utf-8"))
    steps = evidence["trace"]
    persona_name, full = PROFILES[trial["condition"]]
    profile = load_persona(persona_name)
    budget = profile["run_budget"]
    if (not steps or not _valid_steps(steps) or evidence["profile"] != persona_name
            or evidence["full_view"] is not full or evidence["seed"] != 0
            or len(steps) > budget["max_actions"]):
        raise ValueError("The trace does not match the projected episode protocol and profile")
    if not full and any(region["observed_text_chunks"] for region in steps[0]["view"]["observed_regions"]):
        raise ValueError("The constrained initial view contained uncharged text")
    looks = 0
    lookup = {}
    for row in steps:
        view = row["view"]
        if view["viewport_css_px"]["width"] != trial["viewport_width"]:
            raise ValueError("The trial viewport does not match the frozen observation width")
        if view["budgets"]["looks_remaining"] != budget["max_looks"] - looks:
            raise ValueError("The recorded look budget and receipts disagree")
        lookup[view["view_id"]] = row, looks
        looks += row["action"]["type"] == "look" and row["receipt"]["status"] == "applied"
    if evidence["metrics"]["looks"] != looks or evidence["metrics"]["actions"] != len(steps):
        raise ValueError("The trace does not substantiate the reported action and look counts")
    label = scene["target"]
    labels = [label] if isinstance(label, str) else label
    mode = scene.get("mode") or ("click" if scene.get("effect") else "read")
    target = ReviewStep.from_public({"mode": mode, "label": labels[0], "aliases": labels[1:]})
    if trial.get("library_policy") == "row":
        # The row policy identifies the title separately. Its click cue can be
        # the visible "Preview" prefix of the named button in the current view.
        prefixes = tuple(phrase[:length] for phrase in target.phrases if phrase[0] == "preview"
                         for length in range(1, len(phrase) + 1))
        target = ReviewStep(mode, labels[0], prefixes)
    policy = evidence["policy"]
    for event in policy["sightings"]:
        _verify_citation(event, lookup, mode, target)
    for event in policy["milestones"]:
        _verify_citation(event, lookup, mode, target, action_required=mode == "click")
    if trial["policy_outcome"] == "pass" and (not policy["completed"] or len(policy["milestones"]) != 1):
        raise ValueError("A passing trial lacks a projected policy milestone")
