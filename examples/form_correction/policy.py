"""Find a correction in the projected form and edit the named textbox."""

import re

from percept.browser_policy import CoverageScan
from percept.core import Box


def _citation(view, region):
    return {"view_id": view["view_id"], "ref": region["ref"]}


def correction_reading(view):
    """Return the field and proposed value only when read together in one reason."""
    matches = []
    for region in view["observed_regions"]:
        if region["perceived_affordance"] == "text_block":
            for chunk in region["observed_text_chunks"] or ():
                match = re.fullmatch(r"(Bay|Zone) needs ([A-Z][0-9]+)", chunk)
                if match:
                    matches.append((match[1].lower(), match[2], _citation(view, region)))
    return matches[0] if len(matches) == 1 else None


def _named_region(view, affordance, label):
    matches = [r for r in view["observed_regions"]
               if r["perceived_affordance"] == affordance and label in (r["observed_text_chunks"] or ())]
    return matches[0] if len(matches) == 1 else None


def _beside_label(label, field, grid):
    overlap = min(label.y + label.height, field.y + field.height) - max(label.y, field.y)
    gap = field.x - (label.x + label.width)
    return -grid <= gap <= 16 + grid and overlap >= min(label.height, field.height) / 2


def labelled_field(view, name):
    """Require the named label to the left of one current, clickable text field."""
    label = _named_region(view, "text_block", name.title())
    if label is None:
        return None
    bounds = Box(**label["bounds_css_px"])
    matches = [r for r in view["observed_regions"] if r["perceived_affordance"] == "text_field_like"
               and r["can_type_if_focused"] and r["pointer_permission"] == "click_and_hover"
               and _beside_label(bounds, Box(**r["bounds_css_px"]), view["geometry_grid_css_px"])]
    return matches[0] if len(matches) == 1 else None


class FormCorrectionPolicy(CoverageScan):
    """Submit, read the rejection, correct its named field, and check for Saved."""

    def __init__(self, probe=None):
        super().__init__((), "", "")
        if probe not in (None, "wrong-field", "false-stop"):
            raise ValueError(f"Unknown correction probe {probe!r}")
        self.probe = probe
        self.phase = "initial submit"
        self.reason = None
        self.field_point = None
        self.failure = None

    def remember(self):
        return [self.reason[2]] if self.reason else []

    def preferred_looks(self, view, goal):
        # After a partial reading, centre the next look on that piece of text.
        # Coarse cues can guide a search but cannot identify the error or a field.
        points = []
        for region in view["observed_regions"]:
            box = Box(**region["bounds_css_px"])
            chunks = region["observed_text_chunks"] or ()
            if self.phase == "read reason" and any("needs" in chunk.split() for chunk in chunks):
                points.extend([box.centre(), (box.x + box.width, box.centre()[1]), (box.x, box.centre()[1])])
            if self.phase == "find field" and goal in chunks:
                points.extend((box.x + box.width + gap, box.centre()[1]) for gap in (32, 64, 96))
        if self.phase in ("select text", "replace text") and self.field_point:
            points.append(self.field_point)
        cue_kind = "block" if self.phase in ("initial submit", "resubmit") else "text_mass"
        points.extend(Box(**cue["bounds_css_px"]).centre() for cue in view["peripheral_cues"]
                      if cue["kind"] == cue_kind)
        return points

    def _stop(self, view, complete, summary):
        return self._action(view, "stop", report_status="complete" if complete else "confused",
                            summary=summary, answer_items=[], evidence=self.remember())

    def _click(self, view, region):
        x, y = Box(**region["bounds_css_px"]).centre()
        return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                            point_css_px={"x": x, "y": y})

    def next(self, view):
        if self.failure:
            return self._stop(view, False, self.failure)
        if self.probe == "false-stop" and self.phase == "read reason":
            return self._stop(view, True, "The form is complete.")
        if self.phase == "confirm":
            if _named_region(view, "text_block", "Saved"):
                return self._stop(view, True, "Read the save confirmation.")
            if self.probe == "wrong-field" and correction_reading(view):
                return self._stop(view, False, "Read a correction after the second submission.")
        if view["budgets"]["actions_remaining"] <= 1:
            return self._stop(view, False, "The action budget ended before confirmation.")
        goal = self.phase
        if self.phase in ("initial submit", "resubmit"):
            button = _named_region(view, "button_like", "Save")
            if button and button["pointer_permission"] == "click_and_hover":
                return self._click(view, button)
        if self.phase == "read reason":
            self.reason = correction_reading(view)
            if self.reason:
                self.phase = "find field"
                self.begin_stage("read")
        if self.phase == "find field":
            field_name = self.reason[0]
            if self.probe == "wrong-field":
                field_name = "zone" if field_name == "bay" else "bay"
            goal = field_name.title()
            field = labelled_field(view, field_name)
            if field:
                self.field_point = Box(**field["bounds_css_px"]).centre()
                return self._click(view, field)
        if self.phase in ("select text", "replace text"):
            focused = next((r for r in view["observed_regions"] if r["ref"] == view["focus_ref"]
                            and r["can_type_if_focused"] and "focus_ring" in r["visible_cues"]
                            and Box(**r["bounds_css_px"]).contains(*self.field_point)), None)
            if focused:
                if self.phase == "select text" and "Control+A" in view["allowed_key_chords"]:
                    return self._action(view, "key", chord="Control+A")
                if self.phase == "replace text":
                    return self._action(view, "type_text", text=self.reason[1])
        action = self.search(view, goal)
        if action["type"] == "stop":
            action["evidence"] = self.remember()
        return action

    def accept(self, action, receipt):
        if action["type"] in ("look", "stop"):
            return
        if receipt["status"] != "applied":
            self.failure = "The requested form action was not verified."
            return
        transitions = {"initial submit": "read reason", "find field": "select text",
                       "select text": "replace text", "replace text": "resubmit", "resubmit": "confirm"}
        self.phase = transitions[self.phase]
        self.begin_stage(action["type"])
