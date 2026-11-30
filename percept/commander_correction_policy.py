"""Find the visible search correction and open the requested Commander candidate."""

from .browser_policy import CoverageScan, LiveBrowser
from .core import Box
from .focused_edit import FocusedEditBrowser


GUIDANCE = "Try Marwyn"
QUERY = GUIDANCE.removeprefix("Try ")
CANDIDATE = "Marwyn, the Nurturer"


class CorrectionBrowser(FocusedEditBrowser, LiveBrowser):
    def matches_target(self, chunk):
        # The correction evaluator checks the cue against its measured placement.
        return False


def text_region(region, phrase):
    return region["perceived_affordance"] == "text_block" and phrase in (region["observed_text_chunks"] or ())


def no_match_region(region):
    return region["perceived_affordance"] == "text_block" and any(
        chunk == "No available" or chunk.startswith("No available commander")
        for chunk in region["observed_text_chunks"] or ())


def focused_field(view):
    return next((region for region in view["observed_regions"]
                 if region["ref"] == view["focus_ref"] and region["can_type_if_focused"]
                 and region["perceived_affordance"] == "text_field_like"
                 and "focus_ring" in region["visible_cues"]), None)


def candidate_region(region):
    words = CANDIDATE.split()
    if region["perceived_affordance"] != "button_like" or region["pointer_permission"] != "click_and_hover":
        return False
    for chunk in region["observed_text_chunks"] or ():
        seen = chunk.split()
        if ("Marwyn," in seen or "Nurturer" in seen) and any(
                seen == words[start:start + len(seen)] for start in range(len(words))):
            return True
    return False


class CommanderCorrectionPolicy(CoverageScan):
    """Require the empty-result response, correction cue and visible focus before editing."""

    def __init__(self):
        super().__init__(("read", "select text", "type", "candidate", "finish"), "", "")
        self.readings = {}
        self.field_point = None
        self.failure = None
        self.selected_point = None

    def remember(self):
        return list(self.readings.values())

    def preferred_looks(self, view, goal):
        if goal in ("select text", "type") and self.field_point:
            return [self.field_point]
        points = []
        if goal == "read":
            for region in view["observed_regions"]:
                if region["perceived_affordance"] != "text_block":
                    continue
                x, y = Box(**region["bounds_css_px"]).centre()
                for chunk in region["observed_text_chunks"] or ():
                    if (chunk == "Try" and "guidance" not in self.readings
                            or chunk == "No" and "no_match" not in self.readings):
                        points.append((x + 32, y))
                    elif (chunk == QUERY and "guidance" not in self.readings
                          or chunk.startswith("available") and "no_match" not in self.readings):
                        points.append((x - 32, y))
        return points

    def next(self, view):
        field = focused_field(view)
        if field:
            self.field_point = Box(**field["bounds_css_px"]).centre()
        if self.stage == 0:
            for region in view["observed_regions"]:
                citation = {"view_id": view["view_id"], "ref": region["ref"]}
                if no_match_region(region):
                    self.readings.setdefault("no_match", citation)
                if text_region(region, GUIDANCE):
                    self.readings.setdefault("guidance", citation)
            if len(self.readings) == 2:
                self.stage = 1
                self.begin_stage("read")
        if self.failure or self.stage == 4:
            return self._action(view, "stop", report_status="confused" if self.failure else "complete",
                                summary=self.failure or "Opened the requested candidate.",
                                answer_items=[], evidence=self.remember())
        if self.stage == 2:
            if field and Box(**field["bounds_css_px"]).contains(*self.selected_point):
                return self._action(view, "type_text", text=QUERY)
            self.stage = 1
        if self.stage == 1 and field and "Control+A" in view["allowed_key_chords"]:
            self.selected_point = self.field_point
            return self._action(view, "key", chord="Control+A")
        if self.stage == 3:
            for region in view["observed_regions"]:
                if candidate_region(region):
                    x, y = Box(**region["bounds_css_px"]).centre()
                    return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                        point_css_px={"x": x, "y": y})
        action = self.search(view, self.stages[self.stage])
        if action["type"] == "stop":
            action["evidence"] = self.remember()
        return action

    def accept(self, action, receipt):
        kind, status = action["type"], receipt["status"]
        if status == "stale" and self.stage == 2:
            self.stage = 1  # Re-establish the selection in the newly observed field.
        elif kind == "key":
            if status == "applied":
                self.stage = 2
            elif status == "no_effect":
                self.failure = "Could not verify selection of the original query."
        elif kind == "type_text":
            if status == "applied":
                self.stage = 3
                self.begin_stage("type_text")
            elif status == "no_effect":
                self.failure = "Search text had no effect."
        elif kind == "pointer" and status == "applied":
            self.stage = 4
