"""Qualify observed-field selection and bounded native typing before a correction trial."""
from pathlib import Path
import re

from .benchmark_io import SceneWorker, playwright_dependency
from .browser_adapter import BrowserAdapter
from .core import Episode, validator
from .demo import BASELINE, load_persona


class FocusedEditBrowser:
    """Opt a browser adapter into native selection on an observed, focused field."""
    key_chords = ("Control+A",)

    def press_key(self, chord):
        return self._edit_receipt(self.request("key", chord=chord))


class _ControlledEditor(FocusedEditBrowser, BrowserAdapter):
    @staticmethod
    def matches_target(chunk):
        return False


# Each action is separate and consumes a budget slot, including selecting the text.
PROBES = (
    ("ordinary-insertion", "type_text", "x", "applied"),
    ("select-all", "key", "Control+A", "applied"),
    ("already-selected", "key", "Control+A", "no_effect"),
    ("replace-selected-value", "type_text", "Marwyn", "applied"),
    ("old-view", "type_text", "wrong", "stale"),
    ("oversize-input", "type_text", "x" * 65, "rejected"),
    ("nonprintable-input", "type_text", "a\nb", "rejected"),
    ("live-focus-moved", "key", "Control+A", "stale"),
    ("unobserved-selection", "key", "Control+A", "rejected"),
    ("unobserved-insertion", "type_text", "wrong", "rejected"),
    *((f"queued-insertion-after-{mutation}", "type_text", "wrong", "stale")
      for mutation in ("replace", "readonly", "disabled", "focus")),
)


def _field(view):
    return next((r for r in view["observed_regions"] if r["ref"] == view["focus_ref"]
                 and r["can_type_if_focused"] and "focus_ring" in r["visible_cues"]), None)


def _delivery(case, expected):
    before, state = case["before"], case["state"]
    events = state["events"]
    if (before["events"] or before["other"] != "other" or state["other"] != "other"
            or any(e["target"] != "query" or e["trusted"] is not True for e in events)):
        return False
    if expected in ("applied", "no_effect"):
        if not (before["focus"] == state["focus"] == "query" and before["observed_node"] is True
                and state["observed_node"] is True and before["disabled"] is False and before["readonly"] is False):
            return False
        if case["action"]["type"] == "key":
            return (any(e["name"] == "keydown" and e["ctrl"] is True and e["key"].lower() == "a" for e in events)
                    and all(e["name"] == "keydown" for e in events))
        return [e["name"] for e in events] == ["beforeinput", "input"]
    return not events and before["selection"] == state["selection"] and before["value"] == state["value"] == "Marwyn"


def _case_verified(case, name, kind, payload, expected, index):
    view, action, receipt = case["view"], case["action"], case["receipt"]
    state, before = case["state"], case["before"]
    key = "chord" if kind == "key" else "text"
    if (not all(validator(schema).is_valid(value) for schema, value in
                (("view", view), ("action", action), ("action-result", receipt)))
            or action["type"] != kind or action[key] != payload
            or action["action_id"] != f"action-{index:08x}" or receipt["action_id"] != action["action_id"]
            or receipt["view_id"] != action["view_id"] or receipt["status"] != expected
            or (action["view_id"] != view["view_id"]) != (name == "old-view")
            or any(r["observed_text_chunks"] for r in view["observed_regions"])
            or not _delivery(case, expected)):
        return False
    has_focus = name not in ("unobserved-selection", "unobserved-insertion")
    if ((view["focus_ref"] is not None) != has_focus or bool(_field(view)) != has_focus
            or view["allowed_key_chords"] != (["Control+A"] if has_focus else [])):
        return False
    if expected in ("applied", "no_effect"):
        edit = (before["value"], before["selection"], state["value"], state["selection"])
        return edit == {
            "ordinary-insertion": ("Mrwyn", [5, 5], "Mrwynx", [6, 6]),
            "select-all": ("Mrwynx", [6, 6], "Mrwynx", [0, 6]),
            "already-selected": ("Mrwynx", [0, 6], "Mrwynx", [0, 6]),
            "replace-selected-value": ("Mrwynx", [0, 6], "Marwyn", [6, 6]),
        }[name]
    if name == "queued-insertion-after-replace":
        return before["observed_node"] is False and before["focus"] == state["focus"] == "query"
    if name == "queued-insertion-after-readonly":
        return before["readonly"] is True and before["observed_node"] is True
    if name == "queued-insertion-after-disabled":
        return before["disabled"] is True and before["observed_node"] is True
    if name in ("live-focus-moved", "queued-insertion-after-focus") or not has_focus:
        return before["focus"] == state["focus"] == "other"
    return before["focus"] == "query" and before["observed_node"] is True


def _check(proof):
    if (not proof["qualified"] is True or not proof["disposed"] is True
            or not all(re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", proof[k])
                       for k in ("playwright_version", "browser_version"))
            or set(proof["cases"]) != {p[0] for p in PROBES}
            or proof["initial"] != proof["cases"]["ordinary-insertion"]["before"]):
        raise ValueError("Focused edit scene has an incomplete qualification record")
    previous = None
    for i, spec in enumerate(PROBES, 1):
        name = spec[0]
        case = proof["cases"][name]
        if not _case_verified(case, *spec, i):
            raise ValueError(f"Focused edit evidence mismatch: {name}")
        if previous and not name.startswith("queued-insertion") and case["view"]["view_id"] != previous["new_view_id"]:
            raise ValueError(f"Focused edit trace discontinuity: {name}")
        previous = case["receipt"]


def verified(proof):
    """Recheck native input, observable permissions, stale targets and cleanup in saved evidence."""
    try:
        _check(proof)
    except (AttributeError, TypeError, KeyError, ValueError):
        return False
    return True


def qualify(decklab, browser=None):
    """Run the focused-edit controls before opening the pinned application fixture."""
    module, version = playwright_dependency(Path(decklab))
    with SceneWorker("focused_edit_scene.cjs", module, Path(browser) if browser else None) as worker:
        opened = worker.request("start")
        try:
            episode = Episode(_ControlledEditor(worker.request), load_persona(BASELINE))
            first_view_id = episode.view["view_id"]
            start = worker.request("inspect")
            cases = {}
            for i, (name, kind, payload, _) in enumerate(PROBES, 1):
                if name.startswith("queued-insertion-after-"):
                    worker.request("prepare")
                    episode = Episode(_ControlledEditor(worker.request), load_persona(BASELINE))
                    worker.request("mutate", variant=name.removeprefix("queued-insertion-after-"))
                elif name == "live-focus-moved":
                    worker.request("mutate", variant="focus")
                view = episode.view
                before = worker.request("inspect")
                action = dict(schema_version="0.1", kind="action", action_id=f"action-{i:08x}", type=kind,
                              view_id=first_view_id if name == "old-view" else view["view_id"])
                action["chord" if kind == "key" else "text"] = payload
                receipt = episode.apply(action)
                cases[name] = dict(view=view, before=before, action=action, receipt=receipt, state=worker.request("inspect"))
        finally:
            closed = worker.request("close")
    proof = dict(qualified=True, browser_version=opened["browser"], playwright_version=version,
                 initial=start, cases=cases, disposed=closed["disposed"])
    _check(proof)
    return proof
