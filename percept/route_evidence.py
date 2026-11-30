"""Attribute policy readings and a verified recovery to the measured on-screen controls."""

from .core import Box, visual_fields
from .demo import BASELINE, NARROW, load_persona
from .matrix import measured_box
from .step_evidence import _accepted, _looks_before, _milestone, _one, _result
from .suite_evidence import _answer, _button_click
from .undo_evidence import _click


APPLY_READINGS = {"Use this draft": ("Use this draft", "Use this", "this draft"), "Apply": ("Apply",)}


def _route_readings(view, boxes, labels, aperture, full_view):
    """A simultaneous reading of distinct controls can support both routes."""
    viewport = Box(0, 0, **view["viewport_css_px"])
    fixation = view["fixation_css_px"]
    _, fovea = visual_fields(viewport, (fixation["x"], fixation["y"]), aperture, full_view)
    grid = view["geometry_grid_css_px"]
    expected = {name: Box(**box.rounded(grid, viewport)).intersection(fovea) for name, box in boxes.items()}
    reads = {}
    for region in view["observed_regions"]:
        if (region["perceived_affordance"] != "button_like" or region["pointer_permission"] != "click_and_hover"
                or not any(chunk.casefold() in labels for chunk in region["observed_text_chunks"] or ())):
            continue
        ref = region["ref"]
        projected = measured_box(region["bounds_css_px"])
        matches = [name for name, box in expected.items() if projected == box]
        if len(matches) > 1 or (matches and matches[0] in reads):
            raise ValueError("Projected control cannot be attributed to a unique recovery route")
        if matches:
            reads[matches[0]] = ref
    return reads


def recovery_route_steps(trace, proof, *, labels, after, restored):
    """Cite measured recovery controls in a saved suite policy trace.

    Supply the trace with its original profile, full_view flag and projected steps
    so each control's expected rounded and clipped shape can be reconstructed.
    Supply the control's possible projected label chunks in `labels` (matched
    case-insensitively). Set `after` to the 1-based step that made recovery
    available, zero for an actionable start, or None for an unreached prerequisite.
    `restored` is the independently verified state change during the policy run.
    The policy can restore state before reporting an incomplete task.

    The trusted proof names a native button and optionally a secondary button in
    `boxes`, each with x, y, width and height in viewport CSS pixels. Its
    `activation` is None or a witness with the actual recipient's route name,
    delivered x and y, and 1-based pointer_index counting dispatched clicks.
    The adapter's fixture checks verify the geometry and exercise both controls.

    Return (routes, first_read_step, activation_step). Each measured route has
    first_read_step, first_read_looks and activation_step. Missing observations
    are None. Multiple routes can be read in a single step. Raise ValueError if
    the supplied recovery witness contradicts the state or the projected input.
    """
    steps = trace["trace"]
    if trace["profile"] not in (BASELINE, NARROW) or type(trace["full_view"]) is not bool:
        raise ValueError("Expected a supported suite profile and full-view setting")
    aperture = load_persona(trace["profile"])["enforced_sensor"]["field"]["aperture"]
    if after is not None and (type(after) is not int or not 0 <= after <= len(steps)):
        raise ValueError("The recovery prerequisite must identify a step in this episode")
    if isinstance(labels, str):
        raise ValueError("Supply a collection of possible recovery label chunks")
    labels = {label.casefold() for label in labels}
    if not labels or "" in labels:
        raise ValueError("Supply at least one nonempty recovery label")
    boxes = {name: measured_box(raw) for name, raw in proof["boxes"].items()}
    if set(boxes) not in ({"native"}, {"native", "secondary"}) or not all(boxes.values()):
        raise ValueError("Expected a measured box for every available recovery route")
    if "secondary" in boxes and boxes["native"].overlaps(boxes["secondary"]):
        raise ValueError("Recovery controls must occupy distinct locations")
    witness = proof["activation"]
    if type(restored) is not bool or (witness is not None) != restored:
        raise ValueError("Recovery state disagrees with the policy input witness")
    if witness is not None and (witness["route"] not in boxes or type(witness["pointer_index"]) is not int
                                or witness["pointer_index"] < 1):
        raise ValueError("Invalid recovery input recipient or pointer ordinal")

    routes = {name: dict(first_read_step=None, first_read_looks=None, activation_step=None) for name in boxes}
    first = activation = None
    pointers = 0
    for index, step in enumerate(steps, 1):
        action = step["action"] or {}
        dispatched = (action.get("type") == "pointer" and action.get("operation") == "click"
                      and step["receipt"]["status"] in ("applied", "no_effect"))
        if dispatched:
            pointers += 1
        if after is None or index <= after:
            continue
        reads = _route_readings(step["view"], boxes, labels, aperture, trace["full_view"])
        for name in reads:
            if routes[name]["first_read_step"] is None:
                routes[name].update(first_read_step=index, first_read_looks=_looks_before(steps, index))
                if first is None:
                    first = index
        if witness and dispatched and pointers == witness["pointer_index"]:
            name = witness["route"]
            if (not _accepted(step, "pointer") or name not in reads or reads[name] != action["perceived_ref"]
                    or action["point_css_px"] != {"x": witness["x"], "y": witness["y"]}
                    or not _click(step, boxes[name], step["view"], step["receipt"])):
                raise ValueError("Recovery input disagrees with the projected route, point or receipt")
            routes[name]["activation_step"] = activation = index
            break  # The recovery controls no longer belong to the same pending change.
    if restored and activation is None:
        raise ValueError("No projected click supports the witnessed recovery")
    return routes, first, activation


def decklab_route_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    applied, restored = evaluation["applied"], evaluation["restored"]
    label = summary["apply_label"]["actual"] if "apply_label" in summary else "Use this draft"
    if label not in APPLY_READINGS:
        raise ValueError("Unknown draft button label in the recovery fixture")
    apply_step = _button_click(steps, APPLY_READINGS[label]) if applied else None
    if applied and apply_step is None:
        raise ValueError("No projected Apply click supports the recovery opportunity")
    routes, first, activation = recovery_route_steps(trace, summary["recovery_routes"], labels={"Undo"},
                                                     after=apply_step, restored=restored)
    answer = _answer(steps, "Open-slot count supported by observed words",
                     evaluation["answer_correct"] and evaluation["observed_answer_supported"],
                     "slots", 98, ("98", "open", "slots"))
    milestones = [answer, _milestone("Temporary draft applied", applied, _one(apply_step)),
                  _milestone("Undo read after Apply", first is not None, _one(first)),
                  _milestone("Original editor restored", restored, _one(activation))]
    return dict(**_result(steps, milestones, first, applied), routes=routes)


def gallery_route_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    reached = summary["milestones"]["isolated_start_verified"]
    restored = evaluation["image_restored"]
    routes, first, activation = recovery_route_steps(trace, summary["recovery_routes"], labels={"Restore", "↶ Restore"},
                                                     after=0 if reached else None, restored=restored)
    milestones = [_milestone("Restore read on the binned image", first is not None, _one(first)),
                  _milestone("The binned image returned to the gallery", restored, _one(activation))]
    return dict(**_result(steps, milestones, first, reached), routes=routes)
