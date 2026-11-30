"""Layout candidates and required outcomes for the two checklist goals."""
from percept.suite_types import ChoiceTask, DesignChoice


LAYOUTS = {
    "native": "Original 11 px Clear beside the tally",
    "raised": "11 px Clear in the left margin",
    "native-12": "12 px Clear beside the tally",
}
CONDITIONS = ("default/full/coverage", "default/reference/coverage")
RESET = ChoiceTask("clear-design", ("clear-design-raised", "clear-design-larger"), CONDITIONS,
                   "Cleared the planted ticks with the checklist button")
SELECTIVE = ChoiceTask("untick-design", ("untick-design-raised", "untick-design-larger"), CONDITIONS,
                       "Unticked Radio off, phone away and preserved the shoes tick")


def checklist_choices():
    tasks = (RESET, SELECTIVE)
    return {
        "checklist-reset": DesignChoice("Which checklist layout preserves reset?", tasks, (RESET.task,)),
        "checklist-both": DesignChoice("Which checklist layout preserves reset and a single-item edit?",
                                      tasks, (RESET.task, SELECTIVE.task)),
    }
