"""Observation-only keyboard path into and out of DeckLab's Commander search."""
import json
import sys

from .browser_adapter import exchange
from .browser_policy import CommanderPolicy, LiveBrowser
from .core import Box
from .demo import BASELINE, run


BUILD = "Build from my cards"
FIND = "Find commanders"
SEARCH = CommanderPolicy.SEARCH_FIELD


class KeyboardBrowser(LiveBrowser):
    key_chords = ("Tab", "Escape", "Enter")

    def press_key(self, chord):
        reply = self.request("key", chord=chord)
        if self.scene != reply["scene"]:
            self.scene = reply["scene"]
            self.revision += 1
        if not reply["accepted"]:
            return "stale"
        return "applied" if reply["changed"] else "no_effect"

    def matches_target(self, chunk):
        # Search acquisition requires both identified text and the focused field.
        return False


def target_region(view, goal):
    for region in view["observed_regions"]:
        chunks = region["observed_text_chunks"] or ()
        if goal == SEARCH:
            if region["can_type_if_focused"] and any(
                "commander" in text.lower().split() and text.lower() in SEARCH.lower() for text in chunks
            ):
                return region
        elif region["perceived_affordance"] == "button_like" and any(
            text == goal or text in CommanderPolicy.ENTRY_FRAGMENTS[goal] for text in chunks
        ):
            return region
    return None


class CommanderKeyboardPolicy(CommanderPolicy):
    def __init__(self):
        super().__init__()
        self.stages = (BUILD, FIND, SEARCH, BUILD)

    def preferred_looks(self, view, goal):
        points = []
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            box = Box(**region["bounds_css_px"])
            x, y = box.centre()
            focused = region["ref"] == view["focus_ref"]
            if focused and not region["observed_text_chunks"]:
                points.append((x, y))
            # A clipped focused label can show only its middle words. Look toward
            # the missing part using the projected fragment and current bounds.
            for text in region["observed_text_chunks"] or ():
                words, label = text.lower().split(), goal.lower().split()
                if not words or words[0] not in label or text.lower() not in goal.lower():
                    continue
                direction = -1 if label.index(words[0]) else 1
                points.extend((x + direction * box.width * fraction, y) for fraction in (.18, .32))
        # A dialog can open entirely outside the current aperture. Check each
        # vertical band before spending the rest of the budget on local detail.
        width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
        controls = [Box(**cue["bounds_css_px"]).centre() for cue in view["peripheral_cues"] if cue["kind"] == "block"]
        sweep = [(width * column, height * row) for column in (.50, .20, .80)
                 for row in (.50, .75, .25, .90, .10, .63, .37)]
        return points + controls + sweep

    def stop(self, view, success, summary):
        return self._action(view, "stop", report_status="complete" if success else "confused",
                            summary=summary, answer_items=[], evidence=[])

    def next(self, view):
        goal = self.stages[self.stage]
        region = target_region(view, goal)
        if not region:
            # Traverse past a visibly identified, unrelated button. Look again
            # when a partial label could still be the requested target.
            current = next((r for r in view["observed_regions"] if r["ref"] == view["focus_ref"]), None)
            if self.stage in (1, 2) and current and current["observed_text_chunks"] and not any(
                chunk.casefold() in goal.casefold() for chunk in current["observed_text_chunks"]
            ) and view["budgets"]["actions_remaining"] > 1:
                return self._action(view, "key", chord="Tab")
            return self.search(view, goal)
        focused = region["ref"] == view["focus_ref"] and "focus_ring" in region["visible_cues"]
        if self.stage == 3:
            return self.stop(view, focused, "Focus returned to Build." if focused else
                             "Could not verify focus on Build after closing search.")
        if view["budgets"]["actions_remaining"] <= 1:
            return self.stop(view, False, "No remaining keyboard traversal budget.")
        if focused and goal == SEARCH:
            return self._action(view, "key", chord="Escape")
        if focused and "Enter" in view["allowed_key_chords"]:
            return self._action(view, "key", chord="Enter")
        return self._action(view, "key", chord="Tab")

    def accept(self, action, receipt):
        if action["type"] == "key" and receipt["status"] == "applied":
            if action["chord"] in ("Enter", "Escape"):
                self.stage += 1
            self.visited.clear()
            self.scene_anchor = None
            self.scan_steps = 0


class ObscuredFocusProbe(CommanderKeyboardPolicy):
    """Deliberately propose one Enter on a read label to exercise the broker."""

    def __init__(self):
        super().__init__()
        self.probed = False

    def next(self, view):
        if self.probed:
            return self.stop(view, False, "Recorded the activation probe.")
        if not target_region(view, BUILD):
            return self.search(view, BUILD)
        self.probed = True
        return self._action(view, "key", chord="Enter")


def main():
    mode, *flags = sys.argv[1:]
    policy = ObscuredFocusProbe() if "--probe-obscured" in flags else CommanderKeyboardPolicy()
    result = run(KeyboardBrowser("commander-keyboard"), BASELINE, full_view=mode == "full", policy=policy)
    print(json.dumps(dict(operation="finish", scan_strategy="coverage", result=result)), flush=True)


if __name__ == "__main__":
    main()
