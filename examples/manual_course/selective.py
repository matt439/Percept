"""A selective edit on the same seeded checklist as the Clear comparison."""
import json
from math import isfinite

from percept.matrix import measured_box
from percept.suite_types import Scenario, TaskDefinition
from percept.task_evidence import admitted, control_path, milestone, task_result

from .button_size import classify_treatment, verify_typography
from .choices import LAYOUTS
from .launcher import EVIDENCE_DIR
from .selective_policy import RADIO_LABEL


READ = f"Read {RADIO_LABEL} on the checklist"
OUTCOME = f"Unticked {RADIO_LABEL} and preserved the shoes tick"
CHECKS = ("item_unticked", "storage_preserved", "count_one", "reload_preserved")


def _state(*ids):
    return dict(checked=list(ids), stored=list(ids), total=13, count=f"{len(ids)} OF 13 TICKED")


def _checks(after, reloaded, addressed_radio):
    expected = _state("shoes")
    return dict(item_unticked=addressed_radio and after["total"] == 13 and after["checked"] == expected["checked"],
                storage_preserved=after["stored"] == expected["stored"],
                count_one=after["total"] == 13 and after["count"] == expected["count"],
                reload_preserved=reloaded == expected)


def _probe(record, target, remaining):
    click = record["click"]
    box = measured_box(click["bounds"])
    after = _state(remaining)
    checks = _checks(after, after, target == "radio")
    return (record["before"] == _state("shoes", "radio") and record["after"] == record["reloaded"] == after
            and click["recipient"] == target and box and box.contains(click["x"], click["y"])
            and record["evaluation"] == dict(**checks, verified_success=all(checks.values())))


def selective_fixture(summary, directory):
    directory = directory.resolve()
    folder = directory / EVIDENCE_DIR
    captures = []
    for name in ("suite-start.json", "suite-treated.json"):
        path = (folder / name).resolve(strict=True)
        if path.parent != folder:
            return False
        captures.append(json.loads(path.read_bytes()))
    if not verify_typography(summary, *captures):
        return False
    checklist, item = summary["checklist"], summary["selective"]
    clear = checklist["probe_click"]
    button = measured_box(summary["treatment"]["after"])
    if (checklist["before"] != checklist["restored"] or checklist["before"] != _state("shoes", "radio")
            or checklist["probe_after"] != _state() or clear["recipient"] != "clearChecks"
            or not button.contains(clear["x"], clear["y"])
            or not _probe(item["right"], "radio", "shoes") or not _probe(item["wrong"], "shoes", "radio")):
        return False
    witness = summary["input_witnesses"]["item_unticked"]
    if witness is not None:
        box = measured_box(witness["bounds"])
        if not (witness["recipient"] == "radio" and box and box.contains(witness["x"], witness["y"])
                and type(witness["pointer_index"]) is int and witness["pointer_index"] > 0):
            return False
    if checklist["after"] != item["reloaded"]:
        return False
    checks = _checks(item["after"], item["reloaded"], witness is not None)
    return all(summary["policy"]["evaluation"][key] is value for key, value in checks.items())


def _bounds_at_steps(steps, positions):
    """A scroll changes the CSS-pixel bounds used by the following decision."""
    viewport = steps[0]["view"]["viewport_css_px"]
    boxes = []
    for index, position in enumerate(positions):
        if (type(position["scroll_index"]) is not int or position["scroll_index"] != index
                or type(position["scroll_y"]) not in (float, int)
                or not isfinite(position["scroll_y"]) or position["scroll_y"] < 0):
            raise ValueError("Missing a measured checklist scroll position")
        raw = position["bounds"]
        box = measured_box(raw)
        if raw is not None and (box is None or box.x < 0 or box.y < 0
                                or box.x + box.width > viewport["width"] or box.y + box.height > viewport["height"]):
            raise ValueError("Invalid visible checklist label bounds")
        boxes.append(box)
    scrolls = 0
    by_step = {}
    for index, step in enumerate(steps, 1):
        if scrolls >= len(boxes):
            raise ValueError("A projected decision is missing its measured scroll position")
        by_step[index] = boxes[scrolls]
        if admitted(step, "scroll"):
            scrolls += 1
    if len(boxes) != scrolls + 1:
        raise ValueError("Scroll position evidence disagrees with admitted scrolls")
    return by_step


def selective_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    by_step = _bounds_at_steps(steps, summary["selective"]["positions"])
    witness = summary["input_witnesses"]["item_unticked"]
    path = control_path(steps, bounds=by_step.__getitem__, label=RADIO_LABEL, recipient="radio",
                        witness=witness, changed=evaluation["item_unticked"])
    first = path.reading
    metrics = trace["metrics"]
    if (metrics.get("target_read_evidence") != ([dict(view_id=first.view_id, ref=first.ref)] if first else None)
            or metrics["looks_before_target_read"] != (first.looks if first else None)):
        raise ValueError("Checklist reading disagrees with the task's source words or paid looks")
    if witness is not None and measured_box(witness["bounds"]) != by_step[path.action_step]:
        raise ValueError("The edited item's geometry differs from its measured label at the click")
    complete = admitted(steps[-1], "stop") and steps[-1]["action"].get("report_status") == "complete"
    verified = complete and all(evaluation[key] is True for key in CHECKS)
    if evaluation["verified_success"] is not verified:
        raise ValueError("The selective outcome disagrees with the final report and persisted checklist")
    milestones = [milestone(READ, first is not None, [first.step] if first else []),
                  milestone(OUTCOME, verified, [path.action_step] if verified else []),
                  milestone("The saved checklist retained only shoes after reload", evaluation["reload_preserved"])]
    return task_result(steps, milestones, first.step if first else None, summary["milestones"]["isolated_start_verified"])


def selective_scenarios():
    task = TaskDefinition(
        id="untick-design", title="Untick just the radio item",
        question="Which Clear designs preserve the path to edit a single named item?",
        priority="Untick Radio off, phone away and preserve the shoes tick in the page and its saved state.",
        start="Two practice items are ticked. The end of the checklist is in view.",
        goal=f"Untick {RADIO_LABEL}. Leave the shoes item ticked.",
        layouts=LAYOUTS,
        strategies=("coverage",), actions=("look", "scroll", "pointer", "stop"), target_label=READ,
        start_scope="main", fixture_checks=dict(isolated_start_verified=True, ordinary_clear_verified=True,
                                               ordinary_item_verified=True, wrong_item_rejected=True),
        completion_checks=CHECKS, evidence=selective_evidence, fixture_evidence=selective_fixture,
        profiles=("full", "reference"), renderings=("default",), treatment_at_start=True,
        treatment_check=classify_treatment,
    )
    return {s.id: s for s in (
        Scenario("untick-design-raised", "Untick one item with raised Clear", task, "raised"),
        Scenario("untick-design-larger", "Untick one item with larger Clear", task, "native-12"),
    )}
