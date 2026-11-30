"""Application-independent task definitions and matched conditions."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path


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
    treatment_at_start: bool = False
    diagnostic_scope: str | None = None
    fixture_evidence: Callable[[dict, Path], bool] | None = None
    # A task may verify a treatment such as a font size at a fixed anchor.
    # Return whether the measurements show the requested design or its deliberate omission.
    treatment_check: Callable[[dict], tuple[bool, bool]] | None = None


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    task: TaskDefinition
    candidate: str
    control: str | None = None
    viewport_width: int | None = None
    control_for: str | None = None
    route_priority: str | None = None

    def __post_init__(self):
        if self.route_priority not in (None, "recovery", "recovery-then-looks"):
            raise ValueError("Route priority must be recovery or recovery-then-looks")
        if self.route_priority and self.control:
            raise ValueError("Declare route priority on the design comparison and control_for on its controls")


@dataclass(frozen=True)
class ChoiceTask:
    """Compare the named scenarios against their common baseline for this outcome."""

    task: str
    scenarios: tuple[str, ...]
    conditions: tuple[str, ...]  # rendering/profile/search strategy
    outcome: str  # cited milestone required alongside independent completion


@dataclass(frozen=True)
class DesignChoice:
    """Use the same candidate designs for each task. Only required tasks decide eligibility."""

    title: str
    tasks: tuple[ChoiceTask, ...]
    required_tasks: tuple[str, ...]


@dataclass(frozen=True)
class SuiteCase:
    """Two fresh episodes under the same task, profile, rendering and scan strategy."""

    scenario: Scenario
    profile: str
    rendering: str
    strategy: str
    recovery_condition: str | None = None

    def __post_init__(self):
        if self.recovery_condition not in (None, "uninterrupted", "interrupted"):
            raise ValueError("Unknown recovery condition")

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
