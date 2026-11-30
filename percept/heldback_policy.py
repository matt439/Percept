"""Frozen task wording, fixation and deterministic searches for the DeckLab transfer."""
import re

from .browser_policy import CommanderPolicy, DraftPolicy
from .decklab_tasks import COMMANDER_ENTRY, UNDO
from .demo import BASELINE, run


PROMPTS = {
    UNDO.id: (UNDO.goal,
              "Read how many vacancies the temporary Commander starter draft has. Cite the count as "
              "the integer answer slots. Try the draft, then revert it to restore the original editor. "
              "Leave the deck unsaved."),
    COMMANDER_ENTRY.id: (COMMANDER_ENTRY.goal,
                         "Starting in the empty editor, look up Marwyn, the Nurturer. Preview a deck "
                         "from available cards. Cite how many vacancies remain, try the temporary "
                         "draft, then revert it and leave the editor as it was."),
}
SEARCHES = ("coverage", "top-to-bottom", "cue-following")
CASES = ("baseline", "fixation", "paraphrase", "distractor")


def condition(task, case):
    """The trusted broker gives the policy a prompt and the episode a viewport CSS point."""
    if task not in PROMPTS or case not in CASES:
        raise ValueError("Unknown held-back task or case")
    original, alternate = PROMPTS[task]
    fixation = (18, 40) if case == "fixation" else (196.5, 426)
    return (alternate if case == "paraphrase" else original), fixation


def make_policy(prompt, strategy):
    """Decode the two supported task vocabularies before starting an observation-only search."""
    if strategy not in SEARCHES:
        raise ValueError("Unknown search strategy")
    tokens = re.findall(r"\b(?:open slots?|vacancies|apply|try|undo|revert)\b", prompt.casefold())
    groups = ({"open slots", "open slot", "vacancies"}, {"try", "apply"}, {"undo", "revert"})
    if len(tokens) != len(groups) or any(t not in group for t, group in zip(tokens, groups)):
        raise ValueError("Expected the slot count, temporary application and recovery in order")
    if re.search(r"\b(?:find|look up) marwyn, the nurturer\b.*?\bpreview\b", prompt, re.I):
        return CommanderPolicy(scan_strategy=strategy)
    if re.search(r"\btemporary commander starter draft\b", prompt, re.I):
        return DraftPolicy(("read", "Use this draft", "Undo"), "slots", "", scan_strategy=strategy)
    raise ValueError("Expected a draft preview or a named Commander selection task")


class RecordedSearch:
    """Keep the search explanation that preceded each admitted look alongside the replay."""

    def __init__(self, policy):
        self.policy = policy
        self.decisions = []
        self.step = 0

    def next(self, view):
        return self.policy.next(view)

    def remember(self):
        return self.policy.remember()

    def accept(self, action, receipt):
        self.step += 1
        if action["type"] == "look" and receipt["status"] == "applied":
            self.decisions.append(dict(step=self.step, reason=self.policy.decision))
        self.policy.accept(action, receipt)
        if receipt["status"] == "stale":
            self.policy.begin_stage("pointer")


def run_case(browser, task, case, strategy):
    prompt, fixation = condition(task, case)
    search = RecordedSearch(make_policy(prompt, strategy))
    result = run(browser, BASELINE, policy=search, initial_fixation=fixation)
    result["search"] = dict(prompt=prompt, strategy=search.policy.scan_strategy,
                            initial_fixation=result["trace"][0]["view"]["fixation_css_px"],
                            decisions=search.decisions)
    return result
