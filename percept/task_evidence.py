"""Public, trusted-side citations for an external task's projected reading and click.

The application measures a control's viewport bounds and actual input recipient,
and decides whether its own state changed. Only the returned step numbers and
projected references belong in the replay.
"""
from dataclasses import dataclass
from math import isfinite

from .core import Box
from .step_evidence import _accepted as admitted, _looks_before, _milestone as milestone, _result as task_result


@dataclass(frozen=True)
class ProjectedReading:
    step: int
    view_id: str
    ref: str
    looks: int


@dataclass(frozen=True)
class ControlPath:
    reading: ProjectedReading | None
    action_step: int | None


def paid_looks_before(steps, step):
    """Count applied looks strictly before a one-based step, including the end marker."""
    if type(step) is not int or not 1 <= step <= len(steps) + 1:
        raise ValueError("Look counts require a one-based trace step or its end marker")
    return _looks_before(steps, step)


def _bounds_at(bounds, index):
    measured = bounds(index) if callable(bounds) else bounds
    if measured is None and callable(bounds):
        return None
    if (not isinstance(measured, Box) or measured.width <= 0 or measured.height <= 0
            or not all(isfinite(v) for v in (measured.x, measured.y, measured.width, measured.height))):
        raise ValueError("A reading requires measured control bounds")
    return measured


def _control_regions(view, bounds, affordance):
    viewport = view["viewport_css_px"]
    rounded = Box(**bounds.rounded(view["geometry_grid_css_px"], Box(0, 0, **viewport)))
    for region in view["observed_regions"]:
        if region["perceived_affordance"] != affordance:
            continue
        if affordance == "button_like" and region["pointer_permission"] != "click_and_hover":
            continue
        projected = Box(**region["bounds_css_px"])
        if projected.width > 0 and projected.height > 0 and rounded.fits(projected):
            yield region


def projected_reading(steps, *, bounds, label, after=0, affordance="button_like"):
    """Find the first exact projected label within measured bounds after a given step.

    A constrained view can clip the control. Its remaining projected shape must
    fit the measured bounds rounded to that view's grid. Supply a Box for a
    stationary control, or a function of the one-based step for a moving control
    (None when the control is absent). Refs are local to a view.
    """
    if type(after) is not int or not 0 <= after <= len(steps):
        raise ValueError("Reading must start at a known step boundary")
    for index, step in enumerate(steps[after:], after + 1):
        measured = _bounds_at(bounds, index)
        if measured is None:
            continue
        view = step["view"]
        matches = [r for r in _control_regions(view, measured, affordance)
                   if label in (r["observed_text_chunks"] or ())]
        if len(matches) > 1:
            raise ValueError("The projected reading matches multiple regions inside the measured bounds")
        if matches:
            return ProjectedReading(index, view["view_id"], matches[0]["ref"], paid_looks_before(steps, index))
    return None


def control_path(steps, *, bounds, label, recipient, changed, witness, after=0, affordance="button_like"):
    """Connect a projected reading, applied click and independently witnessed change.

    Supply the app's measured boolean and its corresponding click witness, or
    False and None for a miss. pointer_index counts dispatched clicks from the
    start of the trace, including no-effect clicks. x and y are the dispatched
    CSS-pixel point. recipient identifies the control that actually received it.
    """
    reading = projected_reading(steps, bounds=bounds, label=label, after=after, affordance=affordance)
    if changed is False and witness is None:
        return ControlPath(reading, None)
    if (changed is not True or not isinstance(witness, dict) or reading is None
            or not isinstance(recipient, str) or not recipient or witness.get("recipient") != recipient
            or type(witness.get("pointer_index")) is not int or witness["pointer_index"] < 1):
        raise ValueError("State change lacks its projected reading or a matching app recipient and click witness")
    point = {key: witness.get(key) for key in ("x", "y")}
    if any(type(v) not in (int, float) or not isfinite(v) for v in point.values()):
        raise ValueError("Expected a measured click point in CSS pixels")

    ordinal = 0
    for index, step in enumerate(steps, 1):
        action = step["action"] or {}
        if (action.get("type") != "pointer" or action.get("operation") != "click"
                or step["receipt"]["status"] not in ("applied", "no_effect")):
            continue
        ordinal += 1
        if ordinal != witness["pointer_index"]:
            continue
        measured = _bounds_at(bounds, index)
        if (index >= reading.step and admitted(step, "pointer") and action.get("point_css_px") == point
                and measured is not None and measured.contains(**point)):
            regions = [r for r in _control_regions(step["view"], measured, affordance)
                       if r["ref"] == action.get("perceived_ref") and r["pointer_permission"] == "click_and_hover"
                       and Box(**r["bounds_css_px"]).contains(**point)]
            if len(regions) == 1 and (index != reading.step or regions[0]["ref"] == reading.ref):
                return ControlPath(reading, index)
        break
    raise ValueError("State change has no matching admitted click on the measured, projected control")
