"""Task definitions and matched conditions for reusable, disposable DeckLab experiments."""
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from itertools import product

from .browser_policy import UNDO_TASK
from .suite_evidence import commander_evidence, csv_evidence, undo_evidence


@dataclass(frozen=True)
class TaskDefinition:
    id: str
    title: str
    question: str
    priority: str
    start: str
    goal: str
    layouts: Mapping[str, str]
    strategies: tuple[str, ...]
    actions: tuple[str, ...]
    target_label: str
    start_scope: str
    fixture_checks: Mapping[str, bool | int]
    completion_checks: tuple[str, ...]
    evidence: Callable[[dict, dict, dict], dict]
    renderings: tuple[str, ...] = ("default", "enlarged")
    profiles: tuple[str, ...] = ("full", "reference", "narrow")
    baseline: str = "native"


UNDO = TaskDefinition(
    id="marwyn",
    title="Undo recovery",
    question="Where should Undo appear after the temporary draft changes the editor?",
    priority="Preserve verified recoveries and gain a recovery where a search previously failed.",
    start="The temporary Marwyn draft preview is open over the original editor.",
    goal=UNDO_TASK,
    layouts={"native": "Native Undo", "row-undo": "Undo beside the Marwyn row",
             "raised-undo": "Undo raised by 300 CSS pixels"},
    strategies=("coverage", "top-to-bottom"),
    actions=("look", "pointer", "wait", "stop"),
    target_label="Undo read after Apply",
    start_scope="open dialog",
    fixture_checks={"open_slots_observed": 98},
    completion_checks=("observed_answer_supported", "answer_correct", "applied", "restored"),
    evidence=undo_evidence,
)

CSV = TaskDefinition(
    id="csv-guidance",
    title="Collection CSV guidance",
    question="Should the blank-template guidance appear at the CSV entry point or inside the disclosure?",
    priority="Find the fields for an exact printing and identify the blank template without starting an import.",
    start="The Collection is empty and the Add cards sheet is closed.",
    goal=("Find the CSV import guidance. Report the two printing fields and whether you found the "
          "blank collection template. Cite the words you read. Leave the collection empty."),
    layouts={"native": "Guidance inside the disclosure", "entry-guidance": "Guidance at the CSV entry point"},
    strategies=("coverage",),
    actions=("look", "pointer", "scroll", "wait", "stop"),
    target_label="Blank template identified from its label",
    start_scope="main",
    fixture_checks={"empty_collection_verified": True, "download_requested": False, "file_picker_opened": False},
    completion_checks=("guidance_verified", "set_code_supported", "collector_number_supported",
                       "template_observation_supported", "template_visible"),
    evidence=csv_evidence,
)

COMMANDER = TaskDefinition(
    id="commander-discovery",
    title="Commander discovery",
    question="Does placing Commander search before the instructions improve discovery from an empty editor?",
    priority="Preserve a verified path from search through temporary draft recovery.",
    start="The Commander editor is empty. The disposable inventory contains one Marwyn and one Llanowar Elves.",
    goal=("From the empty editor, find Marwyn, the Nurturer by name. Preview a draft built from "
          "available cards, report the open slot count with observed evidence, apply the draft "
          "temporarily and undo it. Leave the editor as you found it."),
    layouts={"native": "Search after the instructions", "search-first": "Search before the instructions"},
    strategies=("coverage",),
    actions=("look", "pointer", "scroll", "type_text", "wait", "stop"),
    target_label="Commander search field identified",
    start_scope="main",
    fixture_checks={"inventory_responses_verified": True, "empty_editor_verified": True},
    completion_checks=("submitted_matching_search", "selected_commander", "requested_draft_for_selection",
                       "observed_answer_supported", "answer_correct", "applied", "restored", "create_not_activated"),
    evidence=commander_evidence,
)

TASKS = {task.id: task for task in (UNDO, CSV, COMMANDER)}


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    task: TaskDefinition
    candidate: str
    control: str | None = None


SCENARIOS = {s.id: s for s in (
    Scenario("undo-recovery", "Undo beside the changed row", UNDO, "row-undo"),
    Scenario("csv-guidance", "CSV guidance at the import entry point", CSV, "entry-guidance"),
    Scenario("commander-discovery", "Commander search before the instructions", COMMANDER, "search-first"),
    Scenario("raised-undo", "Raise Undo after Apply", UNDO, "raised-undo"),
    Scenario("unchanged-control", "Repeat the native CSV layout", CSV, "native", "unchanged"),
    Scenario("broken-fixture", "Omit the declared CSV placement", CSV, "entry-guidance", "broken"),
)}
PRIMARY_SCENARIOS = ("undo-recovery", "csv-guidance", "commander-discovery")


@dataclass(frozen=True)
class SuiteCase:
    """Two fresh episodes under the same task, profile, rendering and scan strategy."""

    scenario: Scenario
    profile: str
    rendering: str
    strategy: str

    @property
    def task(self):
        return self.scenario.task

    @property
    def candidate(self):
        return self.scenario.candidate

    @property
    def control(self):
        return self.scenario.control

    @property
    def scan_strategy(self):
        return self.strategy


def _selected(scenario, condition, available, requested):
    if requested is None:
        # The authoring controls need a single deterministic pair by default.
        return available[:1] if scenario.control else available
    if requested not in available:
        choices = ", ".join(available)
        raise ValueError(f"{scenario.id} supports {condition} {choices}. Received {requested}.")
    return (requested,)


def plan_cases(scenario_ids: Iterable[str], *, profile=None, rendering=None, strategy=None):
    """Expand the catalog before touching DeckLab. Every returned pair owns two fixtures."""
    cases = []
    for scenario_id in dict.fromkeys(scenario_ids):
        if scenario_id not in SCENARIOS:
            raise ValueError(f"Unknown suite scenario {scenario_id}")
        scenario = SCENARIOS[scenario_id]
        task = scenario.task
        conditions = product(_selected(scenario, "profile", task.profiles, profile),
                             _selected(scenario, "rendering", task.renderings, rendering),
                             _selected(scenario, "strategy", task.strategies, strategy))
        cases.extend(SuiteCase(scenario, *condition) for condition in conditions)
    return tuple(cases)
