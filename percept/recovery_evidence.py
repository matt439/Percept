"""Corroborate the trusted recovery checkpoint against the policy's projected steps."""
from hashlib import sha256
import json
from math import floor, isclose

from .core import Box
from .matrix import measured_box
from .step_evidence import _accepted
from .suite_evidence import _button_click


def _pending_step(task, trace, summary):
    if task == "gallery-restore" and summary["milestones"]["isolated_start_verified"] is True:
        return 1, 0
    if task == "marwyn":
        applied = trace["evaluation"]["applied"]
        click = _button_click(trace["trace"], ("Use this draft", "Use this", "this draft"))
        if applied is (click is not None):
            return click, len(trace["trace"]) if click is None else click
    raise ValueError("The checkpoint has no matching workflow evidence")


def _chunks(step):
    return [chunk for region in step["view"]["observed_regions"]
            for chunk in region["observed_text_chunks"] or ()]


def _charged_budget(steps):
    for old, new in zip(steps, steps[1:]):
        before, after = old["view"]["budgets"], new["view"]["budgets"]
        if (after["looks_remaining"] != before["looks_remaining"] - int(_accepted(old, "look"))
                or after["actions_remaining"] != before["actions_remaining"] - 1):
            raise ValueError("Recovery changed the policy's remaining action or look allowance")


def _requires_look(steps, start):
    """On a fresh scene, a constrained policy must look before seeing any text."""
    for step in steps[start:]:
        if _chunks(step):
            raise ValueError("New text reached a constrained policy before a charged look")
        if _accepted(step, "look"):
            return


def _modal_step(step, bounds, click):
    """Check the sole visible control and match its successful click to the browser witness."""
    view = step["view"]
    regions = view["observed_regions"]
    viewport = Box(0, 0, **view["viewport_css_px"])
    rounded = Box(**bounds.rounded(view["geometry_grid_css_px"], viewport))
    if (len(regions) > 1 or any(region["perceived_affordance"] != "button_like"
            or region["pointer_permission"] != "click_and_hover"
            or not rounded.fits(Box(**region["bounds_css_px"])) for region in regions)
            or _chunks(step) not in ([], ["Resume"])):
        raise ValueError("The projected interruption disagrees with the measured Resume button")
    if not _accepted(step, "pointer") or step["action"].get("operation") != "click":
        return False
    action = step["action"]
    point = action["point_css_px"]
    if (not regions or regions[0]["ref"] != action["perceived_ref"] or _chunks(step) != ["Resume"]
            or not Box(**regions[0]["bounds_css_px"]).contains(**point) or not bounds.contains(**point)
            or click != {key: floor(value) for key, value in point.items()}):
        raise ValueError("The projected dismissal disagrees with the browser click")
    return True


def resume_phases(trace, recovery):
    """Attribute charged looks to the Marwyn task, blocking notice and resumed editor."""
    steps = trace["trace"]
    apply_end = recovery["checkpoint_step"] or len(steps)
    notice_end = (recovery["dismiss_step"] or len(steps)) if recovery["modal_step"] else apply_end
    notice = steps[apply_end:notice_end]
    first = next((index for index, step in enumerate(notice, apply_end + 1)
                  if "Resume" in _chunks(step)), None)
    phases = {name: sum(_accepted(step, "look") for step in section) for name, section in (
        ("through_apply", steps[:apply_end]), ("on_notice", notice), ("after_dismiss", steps[notice_end:]))}
    if sum(phases.values()) != trace["metrics"]["looks"]:
        raise ValueError("The phase look counts disagree with the episode look total")
    return dict(first_resume_step=first, phase_looks=phases)


def recovery_evidence(condition, task_id, trace, summary):
    """Return one-based public citations, including a measured failure to dismiss."""
    proof = summary["recovery_condition"]
    if (condition not in ("uninterrupted", "interrupted", "apply-point") or proof["name"] != condition
            or (condition == "apply-point" and task_id != "marwyn")):
        raise ValueError("The requested and recorded recovery conditions differ")
    steps = trace["trace"]
    if not steps or type(trace["full_view"]) is not bool:
        raise ValueError("Recovery requires a projected policy trace")
    _charged_budget(steps)
    checkpoint, prefix = _pending_step(task_id, trace, summary)
    reached = checkpoint is not None
    shown = reached and condition != "uninterrupted"
    if (proof["checkpoint_reached"] is not reached or proof["checkpoint_state_verified"] is not reached
            or proof["modal_shown"] is not shown or proof["viewport_blocked"] is not shown):
        raise ValueError("The recorded workflow state or blocking modal disagrees with the checkpoint")
    digest = sha256(json.dumps(steps[:prefix], sort_keys=True, allow_nan=False).encode()).hexdigest()
    result = dict(name=condition, checkpoint_step=checkpoint, modal_step=None, dismiss_step=None,
                  resume_step=None, prefix_sha256=digest)
    raw_bounds, click = proof["resume_button_bounds"], proof["dismiss_click"]
    dismissed, verified = proof["modal_dismissed"], proof["resumed_state_verified"]
    if task_id == "marwyn" and ("apply_click" in proof or condition == "apply-point"):
        point = steps[checkpoint - 1]["action"]["point_css_px"] if reached else None
        expected_click = {axis: floor(point[axis]) for axis in ("x", "y")} if reached else None
        if proof.get("apply_click") != expected_click:
            raise ValueError("The browser Apply click disagrees with the admitted Apply point")
    if not shown:
        if (raw_bounds is not None or click is not None or dismissed is not False or verified is not None
                or any("Resume" in _chunks(step) for step in steps)):
            raise ValueError("An absent interruption cannot have modal evidence")
        if reached and prefix < len(steps):
            result["resume_step"] = prefix + 1
            if not trace["full_view"]:
                _requires_look(steps, prefix)
        return result
    bounds = measured_box(raw_bounds)
    if not bounds or prefix >= len(steps):
        raise ValueError("Missing the observed interruption or its measured button")
    viewport = Box(0, 0, **steps[prefix]["view"]["viewport_css_px"])
    expected_center = viewport.centre()
    if condition == "apply-point":
        expected_center = (point["x"], point["y"])
        if all(isclose(a, b, abs_tol=.05) for a, b in zip(bounds.centre(), viewport.centre())):
            raise ValueError("The requested Apply-point treatment left Resume at the viewport center")
    if (not viewport.fits(bounds) or (bounds.width, bounds.height) != (112, 44)
            or not all(isclose(actual, expected, abs_tol=.05)
                       for actual, expected in zip(bounds.centre(), expected_center))):
        raise ValueError("The measured Resume button disagrees with the declared 112 by 44 CSS-pixel placement")
    result["modal_step"] = prefix + 1
    if trace["full_view"]:
        if _chunks(steps[prefix]) != ["Resume"]:
            raise ValueError("The full structured control did not observe the Resume button")
    else:
        _requires_look(steps, prefix)
    for index in range(prefix, len(steps)):
        if _modal_step(steps[index], bounds, click):
            result["dismiss_step"] = index + 1
            if index + 1 < len(steps):
                result["resume_step"] = index + 2
                if not trace["full_view"]:
                    _requires_look(steps, index + 1)
                if any("Resume" in _chunks(step) for step in steps[index + 1:]):
                    raise ValueError("The Resume scene persisted after the verified dismissal")
            break
    if result["dismiss_step"] is None:
        if click is not None or dismissed is not False or verified is not None:
            raise ValueError("The browser dismissal has no matching projected click")
    elif dismissed is not True or verified is not True:
        raise ValueError("The browser did not verify dismissal and the pending task state")
    return result
