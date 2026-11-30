"""Predeclared layout comparisons for recovery with and without an interruption."""
from .suite_adapters import get_adapter
from .suite_types import SuiteCase


APPLICATIONS = ("decklab", "auradream")
CONDITIONS = ("uninterrupted", "interrupted")
DECISION_RULE = (
    "Prefer a placement that gains verified recovery after interruption without losing a recovery "
    "in another tested search or in the uninterrupted comparison. Report conflicting gains and "
    "losses by condition. If the interrupted trials tie, preserve a recovery demonstrated only "
    "in the uninterrupted trials and identify that condition. Keep native if all recoveries tie and at least one "
    "interrupted search recovers. Leave the decision open if neither placement recovers after "
    "interruption or a required comparison lacks qualified evidence."
)


def cases_for(application):
    adapter = get_adapter(application)
    scenario = adapter.scenarios[{"decklab": "raised-undo", "auradream": "gallery-restore"}[application]]
    searches = [("full", "coverage"), ("reference", "coverage")]
    if application == "decklab":
        searches.append(("reference", "top-to-bottom"))
    return tuple(SuiteCase(scenario, profile, "default", strategy, recovery_condition=condition)
                 for profile, strategy in searches for condition in CONDITIONS)


def plan_manifest():
    return {
        "decision_rule": DECISION_RULE,
        "applications": {
            app: [dict(task=case.task.id, native=case.task.baseline, candidate=case.candidate,
                       profile=case.profile, strategy=case.strategy, rendering=case.rendering,
                       condition=case.recovery_condition) for case in cases_for(app)]
            for app in APPLICATIONS
        },
    }
