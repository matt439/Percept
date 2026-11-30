"""Associate a separately read Commander label with the visible focus indicator."""
import json
import sys

from .browser_adapter import union
from .commander_keyboard_policy import CommanderKeyboardPolicy, KeyboardBrowser, ObscuredFocusProbe
from .core import Box
from .demo import BASELINE, run


LABEL = "Commander search"
QUERY = "Marwyn"


def _adjacent(label, field):
    vertical = min(label.y + label.height, field.y + field.height) - max(label.y, field.y)
    horizontal = min(label.x + label.width, field.x + field.width) - max(label.x, field.x)
    horizontal_gap = field.x - (label.x + label.width)
    vertical_gap = field.y - (label.y + label.height)
    # Both rectangles are rounded out to the projection grid. A small overlap
    # can represent two adjacent edges after rounding.
    return ((-4 <= horizontal_gap <= 16 and vertical >= min(label.height, field.height) / 2)
            or (-4 <= vertical_gap <= 16 and horizontal >= min(label.width, field.width) / 2))


def _citation(view, region):
    return dict(view_id=view["view_id"], ref=region["ref"])


class FieldAssociation:
    """Remember one label and one partial reading while examining a static sheet."""
    def __init__(self):
        self.box = None
        self.readings = []
        self.partial = None

    def observe(self, view):
        regions = view["observed_regions"]
        for region in regions:
            if region["perceived_affordance"] != "text_block":
                continue
            chunks = region["observed_text_chunks"] or []
            if len(chunks) != 1:
                continue
            word = chunks[0].casefold()
            bounds = Box(**region["bounds_css_px"])
            citation = _citation(view, region)
            if word == LABEL.casefold():
                self.box, self.readings = bounds, [citation]
                self.partial = None
            elif word in ("commander", "search"):
                if self.partial and self.partial[0] != word:
                    previous, old_box, old_citation = self.partial
                    left, right = (old_box, bounds) if previous == "commander" else (bounds, old_box)
                    # The two glimpses must overlap along the same line and reveal
                    # the words in reading order. Refs cannot cross views.
                    if (abs(left.y - right.y) <= 4 and abs(left.height - right.height) <= 4
                            and left.x < right.x < left.x + left.width
                            and left.x + left.width < right.x + right.width):
                        self.box = union([left, right])
                        self.readings = ([old_citation, citation] if previous == "commander"
                                         else [citation, old_citation])
                self.partial = word, bounds, citation

        if self.box is None:
            return None
        candidates = [r for r in regions if r["can_type_if_focused"]
                      and r["perceived_affordance"] == "text_field_like"
                      and _adjacent(self.box, Box(**r["bounds_css_px"]))]
        if (len(candidates) == 1 and candidates[0]["ref"] == view["focus_ref"]
                and "focus_ring" in candidates[0]["visible_cues"]):
            return dict(label=self.readings, field=_citation(view, candidates[0]))
        return None


def field_citations(steps):
    """Reconstruct support for typing from the same policy-side projections."""
    association = FieldAssociation()
    citations = {}
    for index, step in enumerate(steps, 1):
        support = association.observe(step["view"])
        action = step["action"]
        if action["type"] == "type_text" and support:
            citations[index] = support
        if action["type"] not in ("look", "stop"):
            association = FieldAssociation()
    return citations


class CommanderFieldPolicy(CommanderKeyboardPolicy):
    def __init__(self):
        super().__init__()
        self.association = FieldAssociation()
        self.typed = False
        self.second_escape = False

    def preferred_looks(self, view, goal):
        if self.stage != 2:
            return super().preferred_looks(view, goal)
        points = []
        if self.association.box:
            label = self.association.box
            edge = label.x + label.width
            points.extend((edge + shift, label.centre()[1]) for shift in (48, 64, 80, 32, 96))
            points.extend((label.centre()[0], label.y + label.height + shift) for shift in (24, 40))
        elif self.association.partial:
            word, box, _ = self.association.partial
            edge = box.x + box.width if word == "commander" else box.x
            direction = 1 if word == "commander" else -1
            points.extend((edge + direction * shift, box.centre()[1]) for shift in (8, 20, -8, 32))
        for region in view["observed_regions"]:
            if region["can_type_if_focused"] and region["ref"] == view["focus_ref"]:
                field = Box(**region["bounds_css_px"])
                points.extend((field.x - offset, field.centre()[1]) for offset in (40, 72, 104, 16))
                points.append((field.centre()[0], field.y - 16))
        points += [Box(**cue["bounds_css_px"]).centre() for cue in view["peripheral_cues"]
                   if cue["kind"] == "text_mass"]
        return points + super().preferred_looks(view, goal)

    def next(self, view):
        if self.stage == 3 and not self.second_escape and view["budgets"]["actions_remaining"] > 1:
            # Chromium can consume Escape to clear an active search query.
            # Dismiss again only if a textbox still has a visible focus ring.
            if any(r["ref"] == view["focus_ref"] and r["can_type_if_focused"]
                   and "focus_ring" in r["visible_cues"] for r in view["observed_regions"]):
                return self._action(view, "key", chord="Escape")
        if self.stage != 2:
            return super().next(view)
        if view["budgets"]["actions_remaining"] <= 1:
            return self.stop(view, False, "The keyboard task exhausted its action budget.")
        if self.typed:
            return self._action(view, "key", chord="Escape")
        if self.association.observe(view):
            return self._action(view, "type_text", text=QUERY)
        return self.search(view, LABEL)

    def accept(self, action, receipt):
        if action["type"] not in ("look", "stop"):
            self.association = FieldAssociation()
        if action["type"] == "type_text":
            self.typed = receipt["status"] == "applied"
        elif self.stage == 3 and action.get("chord") == "Escape":
            self.second_escape = True
            self.visited.clear()
            self.scene_anchor = None
            self.scan_steps = 0
        else:
            super().accept(action, receipt)


def main():
    mode, *flags = sys.argv[1:]
    policy = ObscuredFocusProbe() if "--probe-obscured" in flags else CommanderFieldPolicy()
    result = run(KeyboardBrowser("commander-field"), BASELINE, full_view=mode == "full", policy=policy)
    print(json.dumps(dict(operation="finish", scan_strategy="coverage", result=result)), flush=True)


if __name__ == "__main__":
    main()
