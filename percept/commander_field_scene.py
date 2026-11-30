"""Qualify visual label association with two independently witnessed textboxes."""
import json
from pathlib import Path

from .benchmark_io import SceneWorker, playwright_dependency
from .browser_adapter import BrowserAdapter
from .commander_field_policy import CommanderFieldPolicy, FieldAssociation, LABEL, QUERY, field_citations
from .core import Box
from .demo import BASELINE, run
from .navigation_benchmark import passive_reading_check
from .replay import _valid_steps


CASES = {
    "beside": dict(focus="commander", heading=False, reversed=False),
    "wrong-focus": dict(focus="notes", heading=False, reversed=False),
    "heading": dict(focus="commander", heading=True, reversed=False),
    "above": dict(focus="commander", heading=False, reversed=False, above=True),
    "reordered": dict(focus="commander", heading=False, reversed=True),
}
PROFILES = ("reference", "full")


class _SceneAdapter(BrowserAdapter):
    @staticmethod
    def matches_target(chunk):
        return False

    def evaluate(self, report, proof=None):
        return {}


class _FieldProbe(CommanderFieldPolicy):
    """Start at the field stage and stop after a witnessed insert or exhausted search."""
    def __init__(self):
        super().__init__()
        self.stage = 2

    def next(self, view):
        if self.typed:
            return self.stop(view, True, "Typed the requested query into the associated field.")
        return super().next(view)


def _fixture_checks(record, case):
    before, after = record["initial"], record["final"]
    focus = CASES[case]["focus"]
    names = {"commander", "notes"}
    if (set(before["labels"]) != {LABEL, "Deck notes"} or set(before["fields"]) != names
            or before["focus"] != focus or after["focus"] != focus or before["events"]
            or before["values"] != dict(commander="", notes="") or not record["disposed"]
            or before["labels"] != after["labels"] or before["fields"] != after["fields"]):
        return False
    target, neighbour = (Box(**before["fields"][key]) for key in ("commander", "notes"))
    label, other = (Box(**before["labels"][key]) for key in (LABEL, "Deck notes"))
    def adjacent(left, right):
        return (abs(left.centre()[1] - right.centre()[1]) <= 2
                and abs(right.x - left.x - left.width - 8) <= 1)
    return (target.width == neighbour.width == 120 and target.height == neighbour.height == 34
            and target.x == neighbour.x and abs(target.y - neighbour.y) == 64
            and (target.y > neighbour.y) is CASES[case]["reversed"]
            and adjacent(other, neighbour)
            and (abs(target.centre()[0] - label.centre()[0]) <= 1
                 and 5 <= target.y - label.y - label.height <= 12 if case == "above" else
                 target.y - label.y - label.height > 16 if CASES[case]["heading"] else adjacent(label, target)))


def _reading_steps(steps):
    observer = FieldAssociation()
    first_label = None
    first_ring = None
    for index, step in enumerate(steps, 1):
        view = step["view"]
        observer.observe(view)
        if observer.readings and first_label is None:
            first_label = index
        if first_ring is None and any(r["ref"] == view["focus_ref"] and r["can_type_if_focused"]
                                      and "focus_ring" in r["visible_cues"] for r in view["observed_regions"]):
            first_ring = index
    return first_label, first_ring


def _report(witness, traces):
    runs, findings = {}, []
    for case in CASES:
        for profile in PROFILES:
            name = f"{profile}-{case}"
            record, steps = witness["cases"][name], traces[name]
            if not steps or not _valid_steps(steps) or any(step["action"] is None for step in steps):
                raise ValueError(f"Invalid projected association scene trace {name}")
            expected = case in ("beside", "reordered", "above")
            state = record["final"]
            citations = field_citations(steps)
            typed = [i for i, step in enumerate(steps, 1) if step["action"]["type"] == "type_text"]
            first_label, ring = _reading_steps(steps)
            expected_events = [dict(type=event, id="commander", trusted=True, data=QUERY)
                               for event in ("beforeinput", "input")] if expected else []
            final_values = dict(commander=QUERY if expected else "", notes="")
            covered = bool(first_label and ring) and (profile == "full" or passive_reading_check(steps))
            accepted = (len(typed) == 1 and typed == list(citations)
                        and steps[typed[0] - 1]["receipt"]["status"] == "applied"
                        and steps[typed[0] - 1]["action"]["text"] == QUERY) if expected else not typed
            checked = (accepted and covered and state["values"] == final_values and state["events"] == expected_events
                       and steps[-1]["action"]["type"] == "stop"
                       and (steps[-1]["action"]["report_status"] == "complete") is expected)
            qualified = _fixture_checks(record, case)
            runs[name] = dict(fixture_qualified=qualified, policy_checked=checked, first_label=first_label,
                              first_focus=ring, typed=typed, looks=sum(s["action"]["type"] == "look" for s in steps))
            findings.append(dict(condition=name, outcome="Typed into Commander search" if typed else "Withheld typing",
                                 explanation=f"Independent input events: {len(state['events'])}. "
                                             f"The neighbouring value ended {state['values']['notes']!r}.",
                                 trace=[name], step=typed[0] if typed else len(steps)))
            if first_label:
                findings.append(dict(condition=name, outcome="Separate label read", explanation="The projected text "
                                     "identifies Commander search.", trace=[name], step=first_label))
    return dict(scene_qualification=all(r["fixture_qualified"] for r in runs.values()),
                policy_checks_passed=all(r["policy_checked"] for r in runs.values()),
                browser_version=witness["browser_version"], playwright_core=witness["playwright_core"],
                runs=runs, findings=findings)


def _save(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")


def recheck_scene(output):
    def read(name):
        return json.loads((output / name).read_text(encoding="utf-8"))
    traces = read("projected-traces.json")
    report = _report(read("private-witness.json"), traces)
    if report != read("summary.json"):
        raise ValueError("Saved field association scene summary differs from its evidence")
    return report, traces


def run_scene(decklab: Path, output: Path, browser=None):
    module, version = playwright_dependency(Path(decklab))
    output.mkdir(parents=True, exist_ok=False)
    cases, traces = {}, {}
    with SceneWorker("commander_field_scene.cjs", module, Path(browser) if browser else None) as worker:
        for case, options in CASES.items():
            for profile in PROFILES:
                name = f"{profile}-{case}"
                opened = worker.request("start", **options)
                try:
                    result = run(_SceneAdapter(worker.request), BASELINE,
                                 full_view=profile == "full", policy=_FieldProbe())
                    final = worker.request("inspect")
                finally:
                    closed = worker.request("finish")
                cases[name] = dict(initial=opened["initial"], final=final, disposed=closed["disposed"])
                traces[name] = result["trace"]
    witness = dict(browser_version=opened["browser"], playwright_core=version, cases=cases)
    report = _report(witness, traces)
    for name, value in (("summary", report), ("private-witness", witness), ("projected-traces", traces)):
        _save(output / f"{name}.json", value)
    return report
