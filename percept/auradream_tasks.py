"""AuraDream task definitions and links between projected steps and fixture evidence."""
from dataclasses import replace

from .core import Box
from .auradream_caption_evidence import (
    caption_action_evidence, caption_action_fixture_evidence, caption_action_treatment,
    caption_evidence, caption_fixture_evidence, caption_row_placement_evidence,
)
from .auradream_caption_search_evidence import caption_search_evidence
from .auradream_selection_evidence import selection_evidence
from .auradream_selection_fixture import selection_fixture_evidence
from .route_evidence import gallery_route_evidence
from .route_fixture import route_fixture_evidence
from .step_evidence import _accepted, _looks_before, _milestone, _one, _result, _word_steps
from .suite_types import Scenario, TaskDefinition


def _restore_label(label):
    return label.casefold() in ("restore", "↶ restore")


def _target_read(trace, word, *, label_words=None):
    steps, metrics = trace["trace"], trace["metrics"]
    evidence = metrics.get("target_read_evidence")
    looks = metrics["looks_before_target_read"]
    if evidence is None and looks is None:
        return None
    found = _word_steps(steps, evidence, (word,), None, label_words=label_words or (word,))
    if len(found) != 1 or type(looks) is not int or looks != _looks_before(steps, found[0]):
        raise ValueError("Target reading is missing its original projected word or charged look count")
    return found[0]


def _witnessed_click(trace, witness, matches=None):
    """Find the accepted click at the witnessed coordinates on its own visible label."""
    ordinal = 0
    for index, step in enumerate(trace["trace"], 1):
        action = step["action"]
        if not action or action.get("type") != "pointer" or action.get("operation") != "click":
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
                    and (matches is None or any(matches(chunk) for chunk in region["observed_text_chunks"] or ()))):
                return index
        break
    return None


def _state_change(key, label, matches, trace, evaluation, summary):
    """Tie a measured transition to the applied coordinate click on its visible cue."""
    witness = summary["input_witnesses"].get(key)
    verified = evaluation[key]
    if not verified and witness is None:
        return _milestone(label, False, [])
    if verified is not True or not isinstance(witness, dict):
        raise ValueError(f"Contradictory input witness for {key}")
    index = _witnessed_click(trace, witness, matches)
    if index is not None:
        return _milestone(label, True, [index])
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

GALLERY_ROUTES = replace(
    GALLERY, id="gallery-routes", title="Two ways to restore a binned image",
    question="Does adding an upper-left Restore preserve recovery and improve discovery in the lightbox?",
    priority="Preserve verified restoration in both profiles and compare reference looks to first reading.",
    layouts={"native": "Native Restore", "dual-restore": "Native Restore and an upper-left Restore"},
    fixture_checks={**GALLERY.fixture_checks, "route_probes_verified": True},
    evidence=gallery_route_evidence, fixture_evidence=route_fixture_evidence,
)
GALLERY_ROUTES_640 = replace(
    GALLERY_ROUTES, renderings=("default", "enlarged"),
    question="Does adding an upper-left Restore improve discovery at 640 × 720, at default or 125% text?",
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

SELECTION = TaskDefinition(
    id="gallery-selection", title="Restore the requested image from the gallery",
    question="Does moving Bin beside the Gallery heading help recover the requested image?",
    priority="Restore Lighthouse and leave Harbour in the bin. Move Bin if the new placement gains a "
             "verified recovery and loses none across the required searches.",
    start="The gallery is open, with Lighthouse and Harbour in the bin and no active images.",
    goal="Open Bin and restore the Lighthouse drawing to the gallery. Leave Harbour in the bin.",
    layouts={"native": "Native Bin entry", "bin-beside-heading": "Bin beside the Gallery heading"},
    strategies=("coverage",), actions=("look", "pointer", "stop"),
    target_label="Bin entry read in the gallery", start_scope="main",
    fixture_checks={"isolated_start_verified": True, "wrong_image_rejected": True, "fixed_native_restore": True},
    completion_checks=("bin_opened", "requested_opened", "requested_restored", "other_stayed_binned",
                       "queue_untouched"),
    evidence=selection_evidence, fixture_evidence=selection_fixture_evidence,
    profiles=("full", "reference"), renderings=("default",), treatment_at_start=True,
)

# Run a separate route diagnostic with the same starting conditions and budget.
THUMBNAIL_SWEEP = replace(
    SELECTION, strategies=("top-to-bottom",), profiles=("reference",),
    diagnostic_scope="A separate reference search sweeps the thumbnails from top to bottom after entering Bin. "
                     "Only the original coverage pairs drive the entry-placement decision.",
)
ROUTE_CONTROL = replace(
    THUMBNAIL_SWEEP, strategies=("guided-restore",),
    diagnostic_scope="Positive route control. After the thumbnail sweep, a prescribed look at 85% width and "
                     "89% height inspects the native Restore location from the lightbox diagnostic. "
                     "The policy still needs the visible label and an ordinary click to restore the requested image.",
)
SELECTION_TASK = replace(SELECTION, strategies=SELECTION.strategies + THUMBNAIL_SWEEP.strategies + ROUTE_CONTROL.strategies)
CAPTION_PLACEMENT_TASKS = tuple(replace(
    SELECTION, id=task_id, title=f"Find Lighthouse with {first} first",
    question="Should the identifying caption sit on or below each bin thumbnail?",
    priority="Prefer a layout that gains a verified requested-image restoration and preserves the other image order.",
    start=f"The gallery is open with no active images. {first} appears first in the two-image bin.",
    layouts={"native": "Overlaid captions", "caption-below": "Captions below the thumbnails"},
    target_label="Lighthouse caption read in the bin", treatment_at_start=False, profiles=("reference", "full"),
    strategies=("coverage", "caption-row"),
    evidence=caption_evidence, fixture_evidence=caption_fixture_evidence,
) for task_id, first in (("gallery-captions", "Lighthouse"), ("gallery-captions-reversed", "Harbour")))
CAPTION_ORDERS = tuple(replace(task, strategies=("coverage",)) for task in CAPTION_PLACEMENT_TASKS)
CAPTION_ROW_PLACEMENTS = tuple(replace(
    task, profiles=("reference",), strategies=("caption-row",),
    question="Should names sit on or below the thumbnails when the search follows a caption row?",
    evidence=caption_row_placement_evidence,
) for task in CAPTION_PLACEMENT_TASKS)
CAPTION_ACTION_TASKS = tuple(replace(
    placement, id=task_id,
    question="Should the visible name below each bin thumbnail open its image?",
    priority="Prefer a layout that gains a verified Lighthouse restoration and preserves recovery in the other order.",
    baseline="caption-below", layouts={"caption-below": "Plain image name", "caption-action": "Clickable image name"},
    evidence=caption_action_evidence, fixture_evidence=caption_action_fixture_evidence,
    treatment_check=caption_action_treatment,
) for placement, task_id in zip(CAPTION_PLACEMENT_TASKS, ("gallery-caption-action", "gallery-caption-action-reversed")))
# Reuse the same fixture IDs and layouts for the search comparison. Keep the
# original caption activation scenarios on their measured coverage strategy.
CAPTION_ACTION_ORDERS = tuple(replace(task, strategies=("coverage",)) for task in CAPTION_ACTION_TASKS)
CAPTION_SEARCH_ORDERS = tuple(replace(
    task, profiles=("reference",),
    question="Does looking along the caption row help recover Lighthouse when it comes second?",
    priority="Gain a selective restoration with Harbour first and preserve it with Lighthouse first on the same layout.",
    evidence=caption_search_evidence,
) for task in CAPTION_ACTION_TASKS)
CAPTION_SEARCH_CONTROL = replace(CAPTION_SEARCH_ORDERS[1], strategies=("caption-row", "coverage"))
TASKS = {task.id: task for task in (GALLERY, GALLERY_ROUTES, SETUP, SELECTION_TASK, *CAPTION_PLACEMENT_TASKS,
                                    *CAPTION_ACTION_TASKS)}
# This comparison requires a usable native baseline as well as a usable candidate.
# A revision-history run can still measure a native button that has moved offscreen.
PROMPT_RECOVERY = replace(SETUP, fixture_checks={**SETUP.fixture_checks, "ordinary_undo_verified": True})
GALLERY_RENDERING = replace(GALLERY, renderings=("default", "enlarged"), profiles=("reference",))
SCENARIOS = {s.id: s for s in (
    Scenario(GALLERY.id, "Restore in the image lightbox", GALLERY, "restore-first"),
    Scenario("gallery-routes", "Keep native Restore and add upper-left Restore", GALLERY_ROUTES, "dual-restore",
             route_priority="recovery-then-looks"),
    Scenario("gallery-routes-unchanged", "Repeat native Restore", GALLERY_ROUTES, "native", "unchanged",
             control_for="gallery-routes"),
    Scenario("gallery-routes-broken", "Omit the second Restore", GALLERY_ROUTES, "dual-restore", "broken",
             control_for="gallery-routes"),
    Scenario("gallery-routes-640", "Add an upper-left Restore at 640 CSS pixels wide", GALLERY_ROUTES_640,
             "dual-restore", viewport_width=640, route_priority="recovery-then-looks"),
    Scenario("gallery-routes-640-unchanged", "Repeat native Restore at 640 CSS pixels wide", GALLERY_ROUTES_640,
             "native", "unchanged", viewport_width=640, control_for="gallery-routes-640"),
    Scenario("gallery-routes-640-broken", "Omit the second Restore at 640 CSS pixels wide", GALLERY_ROUTES_640,
             "dual-restore", "broken", viewport_width=640, control_for="gallery-routes-640"),
    Scenario(SELECTION.id, "Bin beside the Gallery heading", SELECTION, "bin-beside-heading"),
    *(Scenario(task.id, task.title, task, "caption-below") for task in CAPTION_ORDERS),
    Scenario("gallery-captions-unchanged", "Repeat overlaid captions", CAPTION_ORDERS[0], "native", "unchanged",
             control_for="gallery-captions"),
    Scenario("gallery-captions-broken", "Omit the requested caption move", CAPTION_ORDERS[0], "caption-below", "broken",
             control_for="gallery-captions"),
    *(Scenario(scenario_id, task.title, task, "caption-below") for scenario_id, task in zip(
        ("gallery-caption-row-placement", "gallery-caption-row-placement-reversed"), CAPTION_ROW_PLACEMENTS)),
    Scenario("gallery-caption-row-placement-unchanged", "Repeat overlaid captions with Harbour first",
             CAPTION_ROW_PLACEMENTS[1], "native", "unchanged", control_for="gallery-caption-row-placement-reversed"),
    Scenario("gallery-caption-row-placement-broken", "Omit the caption move with Harbour first",
             CAPTION_ROW_PLACEMENTS[1], "caption-below", "broken", control_for="gallery-caption-row-placement-reversed"),
    *(Scenario(task.id, task.title, task, "caption-action") for task in CAPTION_ACTION_ORDERS),
    Scenario("gallery-caption-action-unchanged", "Repeat the plain image name", CAPTION_ACTION_ORDERS[0],
             "caption-below", "unchanged", control_for="gallery-caption-action"),
    Scenario("gallery-caption-action-broken", "Omit activation of the image name", CAPTION_ACTION_ORDERS[0],
             "caption-action", "broken", control_for="gallery-caption-action"),
    *(Scenario(scenario_id, task.title, task, "caption-action") for scenario_id, task in zip(
        ("gallery-caption-search", "gallery-caption-search-reversed"), CAPTION_SEARCH_ORDERS)),
    Scenario("gallery-caption-search-unchanged", "Repeat the plain name with Harbour first",
             CAPTION_SEARCH_CONTROL, "caption-below", "unchanged", control_for="gallery-caption-search-reversed"),
    Scenario("gallery-caption-search-broken", "Omit name activation with Harbour first",
             CAPTION_SEARCH_CONTROL, "caption-action", "broken", control_for="gallery-caption-search-reversed"),
    Scenario("gallery-thumbnail-sweep", "Find the requested thumbnail with a top-to-bottom sweep",
             THUMBNAIL_SWEEP, "bin-beside-heading"),
    Scenario("gallery-route-control", "Projected route with a prescribed native Restore look",
             ROUTE_CONTROL, "bin-beside-heading"),
    Scenario(SETUP.id, "Undo after loading a setup", SETUP, "undo-first"),
    Scenario("setup-prompt-undo", "Undo beside the changed prompt", PROMPT_RECOVERY, "undo-beside-prompt"),
    *(Scenario(f"gallery-restore-{width}", f"Restore at {width} CSS pixels wide", GALLERY_RENDERING,
               "restore-first", viewport_width=width) for width in (960, 640)),
)}
PRIMARY_SCENARIOS = (GALLERY.id, SETUP.id)
