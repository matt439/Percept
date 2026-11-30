"""Plan matched comparisons; historical task imports refer to the DeckLab catalog."""
from collections.abc import Iterable
from itertools import product

from .decklab_tasks import COMMANDER, CSV, PRIMARY_SCENARIOS, SCENARIOS, TASKS, UNDO
from .suite_types import Scenario, SuiteCase, TaskDefinition


def _selected(scenario, condition, available, requested):
    if requested is None:
        # The authoring controls need a single deterministic pair by default.
        return available[:1] if scenario.control else available
    if requested not in available:
        choices = ", ".join(available)
        raise ValueError(f"{scenario.id} supports {condition} {choices}. Received {requested}.")
    return (requested,)


def plan_cases(scenario_ids: Iterable[str], *, profile=None, rendering=None, strategy=None, catalog=SCENARIOS):
    """Expand the selected catalog without starting the application. Every returned pair owns two fixtures."""
    cases = []
    for scenario_id in dict.fromkeys(scenario_ids):
        if scenario_id not in catalog:
            raise ValueError(f"Unknown suite scenario {scenario_id}")
        scenario = catalog[scenario_id]
        task = scenario.task
        conditions = product(_selected(scenario, "profile", task.profiles, profile),
                             _selected(scenario, "rendering", task.renderings, rendering),
                             _selected(scenario, "strategy", task.strategies, strategy))
        cases.extend(SuiteCase(scenario, *condition) for condition in conditions)
    return tuple(cases)
