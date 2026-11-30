"""AuraDream task definitions and links between projected steps and fixture evidence."""
from dataclasses import replace

from .core import Box
from .step_evidence import _accepted, _looks_before, _milestone, _one, _result, _word_steps
from .suite_types import Scenario, TaskDefinition


def _restore_label(label):
    return label.casefold() in ("restore", "↶ restore")


def _target_read(trace, word):
    steps, metrics = trace["trace"], trace["metrics"]
    evidence = metrics.get("target_read_evidence")
    looks = metrics["looks_before_target_read"]
    if evidence is None and looks is None:
        return None
    found = _word_steps(steps, evidence, (word,), None, label_words=(word,))
    if len(found) != 1 or type(looks) is not int or looks != _looks_before(steps, found[0]):
        raise ValueError("Target reading is missing its original projected word or charged look count")
    return found[0]


def _state_change(key, label, matches, trace, evaluation, summary):
    """Tie a measured transition to the applied coordinate click on its visible cue."""
    witness = summary["input_witnesses"].get(key)
    verified = evaluation[key]
    if not verified and witness is None:
        return _milestone(label, False, [])
    if verified is not True or not isinstance(witness, dict):
        raise ValueError(f"Contradictory input witness for {key}")
    ordinal = 0
    for index, step in enumerate(trace["trace"], 1):
        action = step["action"]
        if action["type"] != "pointer" or action["operation"] != "click":
            continue
        if step["receipt"]["status"] not in ("applied", "no_effect"):
            continue
        ordinal += 1
        if ordinal != witness["pointer_index"]:
            continue
        point = action["point_css_px"]
        if not _accepted(step, "pointer") or point != {"x": witness["x"], "y": witness["y"]}:
            break
        for region in step["view"]["observed_regions"]:
            if (region["ref"] == action["perceived_ref"] and region["perceived_affordance"] == "button_like"
                    and region["pointer_permission"] == "click_and_hover"
                    and Box(**region["bounds_css_px"]).contains(point["x"], point["y"])
                    and any(matches(chunk) for chunk in region["observed_text_chunks"] or ())):
                return _milestone(label, True, [index])
        break
    raise ValueError(f"No matching projected input for {key}")


def gallery_evidence(trace, evaluation, summary):
    first = _target_read(trace, "restore")
    restored = _state_change("image_restored", "The binned image returned to the gallery",
                             _restore_label, trace, evaluation, summary)
    if restored["verified"] and (first is None or first > restored["steps"][0]):
        raise ValueError("Restore input precedes reading the measured control")
    milestones = [_milestone("Restore read on the binned image", first is not None, _one(first)), restored]
    return _result(trace["trace"], milestones, first, summary["milestones"]["isolated_start_verified"])


def setup_evidence(trace, evaluation, summary):
    loaded = _state_change("setup_loaded", "The saved setup replaced the original composer settings",
                           _restore_label, trace, evaluation, summary)
    first = _target_read(trace, "undo")
    restored = _state_change("composer_restored", "Undo restored the original composer settings",
                             lambda label: label.casefold() == "undo", trace, evaluation, summary)
    if first is not None and (not loaded["verified"] or first <= loaded["steps"][0]):
        raise ValueError("Undo reading precedes loading the saved setup")
    if restored["verified"] and (first is None or first > restored["steps"][0]):
        raise ValueError("Undo input precedes reading the measured control")
    milestones = [loaded, _milestone("Undo read after loading the setup", first is not None, _one(first)),
                  restored, _milestone("The generation queue stayed empty", evaluation["queue_untouched"])]
    return _result(trace["trace"], milestones, first, loaded["verified"])


GALLERY = TaskDefinition(
    id="gallery-restore", title="Restore a binned image",
    question="Where should Restore appear when inspecting a binned image?",
    priority="Return the selected image to the gallery without changing any other image.",
    start="The lightbox shows a synthetic image from the recycle bin.",
    goal="Restore the open image from the recycle bin to the gallery.",
    layouts={"native": "Native Restore placement", "restore-first": "Restore near the upper left of the lightbox"},
    strategies=("coverage",), actions=("look", "pointer", "stop"),
    target_label="Restore read on the binned image", start_scope="lightbox",
    fixture_checks={"isolated_start_verified": True}, completion_checks=("image_restored",),
    evidence=gallery_evidence, profiles=("full", "reference"), renderings=("default",), treatment_at_start=True,
)

SETUP = TaskDefinition(
    id="setup-recovery", title="Recover the composer after loading a saved setup",
    question="Where should Undo appear after restoring a saved setup?",
    priority="Try a saved setup and recover the original composer settings without queuing generation.",
    start="A synthetic saved setup is selected in the open setups dialog over a different composer draft.",
    goal="Restore the selected saved setup, then use Undo to return the composer to its original settings.",
    layouts={"native": "Native Undo placement", "undo-first": "Undo near the upper left of the composer",
             "undo-beside-prompt": "Undo beside the changed prompt field"},
    strategies=("coverage",), actions=("look", "pointer", "stop"),
    target_label="Undo read after loading the setup", start_scope="saved setup dialog",
    fixture_checks={"isolated_start_verified": True},
    completion_checks=("setup_loaded", "composer_restored", "queue_untouched"),
    evidence=setup_evidence, profiles=("full", "reference"), renderings=("default",),
)

TASKS = {task.id: task for task in (GALLERY, SETUP)}
# This comparison requires a usable native baseline as well as a usable candidate.
# A revision-history run can still measure a native button that has moved offscreen.
PROMPT_RECOVERY = replace(SETUP, fixture_checks={**SETUP.fixture_checks, "ordinary_undo_verified": True})
GALLERY_RENDERING = replace(GALLERY, renderings=("default", "enlarged"), profiles=("reference",))
SCENARIOS = {s.id: s for s in (
    Scenario(GALLERY.id, "Restore in the image lightbox", GALLERY, "restore-first"),
    Scenario(SETUP.id, "Undo after loading a setup", SETUP, "undo-first"),
    Scenario("setup-prompt-undo", "Undo beside the changed prompt", PROMPT_RECOVERY, "undo-beside-prompt"),
    *(Scenario(f"gallery-restore-{width}", f"Restore at {width} CSS pixels wide", GALLERY_RENDERING,
               "restore-first", viewport_width=width) for width in (960, 640)),
)}
PRIMARY_SCENARIOS = (GALLERY.id, SETUP.id)
