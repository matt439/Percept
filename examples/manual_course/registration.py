"""A reversible checklist task for the pinned Bite Point driving course."""
from dataclasses import replace
import json

from percept.core import Box
from percept.matrix import measured_box, shifted
from percept.suite_adapters import ApplicationAdapter
from percept.suite_types import Scenario, TaskDefinition
from percept.task_evidence import admitted, control_path, milestone, task_result

from .launcher import EVIDENCE_DIR, PIN
from .policy import LABEL
from .button_size import classify_treatment, verify_typography
from .choices import LAYOUTS, checklist_choices
from .selective import selective_scenarios


READ = "Read Clear the ticks on the checklist"
COMPLETION = ("checklist_cleared", "storage_cleared", "count_cleared")


def checklist_evidence(trace, evaluation, summary):
    steps = trace["trace"]
    complete = admitted(steps[-1], "stop") and steps[-1]["action"].get("report_status") == "complete"
    checks = (*COMPLETION, "reload_cleared") if summary["task"] == "clear-source" else COMPLETION
    if evaluation["verified_success"] is not (complete and all(evaluation[key] is True for key in checks)):
        raise ValueError("The independent checklist result disagrees with the stop and app state")
    path = control_path(steps, bounds=measured_box(summary["treatment"]["after"]), label=LABEL,
                        recipient="clearChecks", changed=evaluation["checklist_cleared"],
                        witness=summary["input_witnesses"]["checklist_cleared"])
    reading = path.reading
    citation = [{"view_id": reading.view_id, "ref": reading.ref}] if reading else None
    metrics = trace["metrics"]
    if (metrics.get("target_read_evidence") != citation or
            metrics["looks_before_target_read"] != (reading.looks if reading else None)):
        raise ValueError("The original button reading disagrees with its projected step")
    milestones = [milestone(READ, reading is not None, [reading.step] if reading else []),
                  milestone("Cleared the planted ticks with the checklist button", path.action_step is not None,
                            [path.action_step] if path.action_step else []),
                  milestone("The course saved an empty checklist", evaluation["storage_cleared"]),
                  milestone("The tally showed zero ticks", evaluation["count_cleared"])]
    if summary["task"] == "clear-source":
        milestones.append(milestone("The checklist remained empty after reload", evaluation["reload_cleared"]))
    return task_result(steps, milestones, reading.step if reading else None,
                       summary["milestones"]["isolated_start_verified"])


def _state(ids):
    return dict(checked=ids, stored=ids, total=13, count=f"{len(ids)} OF 13 TICKED")


def _matches_layout(summary, start):
    proof = summary["treatment"]
    before, after = (measured_box(proof[key]) for key in ("before", "after"))
    viewport = Box(0, 0, start["width"], start["height"])
    controls = [measured_box(control["bounds"]) for control in start["controls"] if control["disabled"] is False]
    words = [word for line in start["text"] if line["source_node"] in start["target_sources"]
             for word in line["words"]]
    if (not before or not after or proof["layout"] != summary["layout"] or start["scope"] != "main"
            or controls.count(before) != 1 or " ".join(word["text"] for word in words) != LABEL
            or any(not before.fits(Box(**word["box"])) for word in words)
            or proof["viewport"] != {"width": viewport.width, "height": viewport.height}
            or not viewport.fits(before) or not viewport.fits(after) or proof["center_receives_input"] is not True
            or abs(after.width - before.width) >= 1 or abs(after.height - before.height) >= 1):
        return False
    if proof["layout"] == "native":
        return proof["qualified"] is True and shifted(before, after, 0)
    if proof["layout"] != "raised":
        return False
    if shifted(before, after, 0):
        # The negative control should retain an otherwise intact fixture.
        return proof["qualified"] is False and proof["reason"] == "requested-placement-absent"
    return (proof["qualified"] is True and abs(after.x - 24) < 1
            and abs(after.centre()[1] - viewport.height / 2) < 1)


def fixture_evidence(summary, directory):
    """Check the saved browser measurements, including a separate native-handler probe."""
    try:
        directory = directory.resolve()
        start = (directory / EVIDENCE_DIR / "suite-start.json").resolve(strict=True)
        if start.parent.parent != directory or start.parent.name != EVIDENCE_DIR:
            return False
        initial = json.loads(start.read_bytes())
        if summary["task"] == "clear-checklist":
            layout_matches = _matches_layout(summary, initial)
        else:
            treated = (start.parent / "suite-treated.json").resolve(strict=True)
            layout_matches = (treated.parent == start.parent
                              and verify_typography(summary, initial, json.loads(treated.read_bytes())))
        if not layout_matches:
            return False
        records = summary["checklist"]
        seeded, empty = _state(["shoes", "radio"]), _state([])
        after = measured_box(summary["treatment"]["after"])
        probe = records["probe_click"]
        if (records["before"] != seeded or records["restored"] != seeded or records["probe_after"] != empty
                or probe["recipient"] != "clearChecks" or not after.contains(probe["x"], probe["y"])):
            return False
        witness = summary["input_witnesses"]["checklist_cleared"]
        evaluation = summary["policy"]["evaluation"]
        outcome = records["after"]
        if summary["task"] == "clear-source":
            if (records["reloaded"] != outcome or
                    evaluation["reload_cleared"] is not (records["reloaded"] == empty)):
                return False
            outcome = records["before_reload"]
        if witness is None:
            return outcome == seeded and all(evaluation[key] is False for key in COMPLETION)
        return (witness["recipient"] == "clearChecks" and after.contains(witness["x"], witness["y"])
                and type(witness["pointer_index"]) is int and witness["pointer_index"] > 0
                and outcome == empty and all(evaluation[key] is True for key in COMPLETION))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


TASK = TaskDefinition(
    id="clear-checklist", title="Clear a practice checklist",
    question="Does raising the clear button into the left margin help reset the checklist?",
    priority="Preserve a verified reset under both the full and reference searches.",
    start="Two practice items are ticked. The end of the checklist is in view.",
    goal="Clear the ticks from this practice checklist.",
    layouts={"native": "Clear beside the checklist tally", "raised": "Clear in the left margin"},
    strategies=("coverage",), actions=("look", "pointer", "stop"), target_label=READ, start_scope="main",
    fixture_checks={"isolated_start_verified": True, "ordinary_clear_verified": True},
    completion_checks=COMPLETION, profiles=("full", "reference"), renderings=("default",),
    treatment_at_start=True, evidence=checklist_evidence, fixture_evidence=fixture_evidence,
)

SCENARIOS = {scenario.id: scenario for scenario in (
    Scenario("clear-placement", "Placement of the checklist clear button", TASK, "raised"),
    Scenario("clear-unchanged", "Repeat the native checklist", TASK, "native", control="unchanged"),
    Scenario("clear-omitted", "Omit the requested clear-button move", TASK, "raised", control="broken"),
)}

SIZE = replace(TASK, id="clear-size", title="Read and use the checklist clear button",
               question="What is the smallest tested button font that supports both checklist searches?",
               priority="Keep the smallest tested size that restores reference completion and preserves full completion.",
               layouts={"native": "11 px beside the tally", "native-12": "12 px beside the tally",
                        "native-13": "13 px beside the tally", "restored-11": "Original 11 px after removing 13 px"},
               treatment_check=classify_treatment)
for size in (12, 13):
    native, raised = f"native-{size}", f"raised-{size}"
    design = Scenario(f"clear-size-{size}", f"Read Clear at {size} CSS pixels", SIZE, native)
    omitted = Scenario(f"clear-size-{size}-omitted", f"Omit the {size} px button style", SIZE, native,
                       control="broken", control_for=design.id)
    placement = replace(TASK, id=f"clear-placement-{size}", baseline=native,
                        layouts={native: f"{size} px beside the tally", raised: f"{size} px in the left margin"},
                        treatment_check=classify_treatment)
    move = Scenario(placement.id, f"Place Clear at {size} CSS pixels", placement, raised)
    unchanged = Scenario(f"{move.id}-unchanged", f"Repeat native Clear at {size} px", placement, native,
                         control="unchanged", control_for=move.id)
    unmoved = Scenario(f"{move.id}-omitted", f"Omit the move at {size} px", placement, raised,
                       control="broken", control_for=move.id)
    SCENARIOS.update({item.id: item for item in (design, omitted, move, unchanged, unmoved)})
reverted = Scenario("clear-size-reverted", "Return to the original 11 px style",
                    SIZE, "restored-11", control="unchanged", control_for="clear-size-12")
SCENARIOS[reverted.id] = reverted

DESIGN = replace(TASK, id="clear-design", layouts=LAYOUTS, treatment_check=classify_treatment,
                 question="Which of three Clear controls preserves a verified reset?")
for scenario in (Scenario("clear-design-raised", "Move the original Clear into the left margin", DESIGN, "raised"),
                 Scenario("clear-design-larger", "Enlarge Clear at its original position", DESIGN, "native-12")):
    SCENARIOS[scenario.id] = scenario
SCENARIOS.update(selective_scenarios())

for source_task, question in (
    (replace(DESIGN, id="clear-source", completion_checks=(*COMPLETION, "reload_cleared")),
     "Does this course revision preserve a saved checklist reset?"),
    (replace(SCENARIOS["untick-design-larger"].task, id="untick-source"),
     "Does this course revision preserve the saved single-item edit?"),
):
    source_task = replace(source_task, question=question, baseline="source",
                          layouts={"source": "Clear as shipped in the course stylesheet"})
    SCENARIOS[source_task.id] = Scenario(source_task.id, question, source_task, "source")

ADAPTER = ApplicationAdapter(
    id="manual-course", title="The Bite Point", pin=PIN, evidence_dir=EVIDENCE_DIR,
    scenarios=SCENARIOS, primary=("clear-placement",), launcher="launcher.py", conformance_task=TASK.id,
    fixture_files=("worker.cjs", "selective.cjs", "percept/auradream.py", "percept/auradream_capture.cjs"),
    policy_files=("policy.py", "selective_policy.py", "percept/browser_policy.py", "percept/conformance_policy.py"),
    evaluator_files=("worker.cjs", "policy.py", "button_size.py", "selective.cjs", "selective.py",
                     "choices.py", "percept/task_evidence.py",
                     "percept/step_evidence.py", "percept/matrix.py"),
    accepts_playwright=True, accepts_revisions=True, choices=checklist_choices(),
)
