"""Correct the visible Commander search and open a row identified by its projected name."""

from .browser_policy import CoverageScan
from .commander_correction_policy import CorrectionBrowser, focused_field, text_region
from .core import Box


TARGETS = {"Marwyn": "Marwyn, the Nurturer", "Azami": "Azami, Lady of Scrolls"}


def cue_region(region, query):
    return text_region(region, f"Try {query}")


def candidate_region(region, query):
    if region["perceived_affordance"] != "button_like" or region["pointer_permission"] != "click_and_hover":
        return False
    words = TARGETS[query].split()
    # Each candidate has a distinctive first and last word. An unrelated card
    # that happens to share a filler word such as "the" gives no support.
    for chunk in region["observed_text_chunks"] or ():
        seen = chunk.split()
        if (words[0] in seen or words[-1] in seen) and any(
                seen == words[start:start + len(seen)] for start in range(len(words))):
            return True
    return False


def ranked_row(region):
    """Identify a candidate button by the visible coverage summary shared by both cards."""
    return (region["perceived_affordance"] == "button_like" and region["pointer_permission"] == "click_and_hover"
            and any("covered card" in chunk for chunk in region["observed_text_chunks"] or ()))


class PendingBrowser(CorrectionBrowser):
    def wait(self, duration_ms):
        response = self.request("pending_wait", duration_ms=duration_ms)
        if response["changed"]:
            self.scene = response["scene"]
            self.revision += 1
        return response["changed"]


class CommanderPendingPolicy(CoverageScan):
    def __init__(self, query, selection="named"):
        super().__init__(("read cue", "select query", "replace query", "find candidate"), "", "")
        if query not in TARGETS:
            raise ValueError(f"Unknown Commander task target: {query}")
        if selection not in ("named", "first-available"):
            raise ValueError(f"Unknown result selection: {selection}")
        self.query = query
        self.selection = selection
        self.field_point = None
        self.selected_point = None
        self.readings = {}
        self.failure = None
        self.wait_count = 0

    def remember(self):
        return list(self.readings.values())

    def preferred_looks(self, view, goal):
        if goal in ("select query", "replace query") and self.field_point:
            return [self.field_point]
        points = []
        for region in view["observed_regions"]:
            box = Box(**region["bounds_css_px"])
            chunks = region["observed_text_chunks"] or ()
            if goal == "read cue" and region["perceived_affordance"] == "text_block":
                x, y = box.centre()
                if "Try" in chunks:
                    points.append((x + 28, y))
                if self.query in chunks:
                    points.append((x - 28, y))
            if goal == "find candidate" and region["perceived_affordance"] == "button_like":
                # Start at the leading edge of large button-shaped rows to read
                # their names. No rank or target geometry comes from the fixture.
                if box.width >= 80 and box.height >= 24:
                    points.append((box.x + min(box.width / 3, 45), box.y + min(box.height / 3, 17)))
        points.extend(Box(**r["bounds_css_px"]).centre() for r in view["peripheral_cues"]
                      if goal == "read cue" and r["kind"] == "text_mass")
        return points

    def next(self, view):
        if self.failure or self.stage == len(self.stages):
            return self._action(view, "stop", report_status="confused" if self.failure else "complete",
                                summary=self.failure or ("Clicked the first available ranked result."
                                        if self.selection == "first-available" else "Clicked the named candidate."),
                                answer_items=[], evidence=self.remember())
        field = focused_field(view)
        if field:
            self.field_point = Box(**field["bounds_css_px"]).centre()
        if self.stage == 0:
            cue = next((r for r in view["observed_regions"] if cue_region(r, self.query)), None)
            if cue:
                self.readings["cue"] = dict(view_id=view["view_id"], ref=cue["ref"])
                self.stage = 1
        if self.stage == 2:
            if field and Box(**field["bounds_css_px"]).contains(*self.selected_point):
                return self._action(view, "type_text", text=self.query)
            self.stage = 1
        if self.stage == 1 and field and "Control+A" in view["allowed_key_chords"]:
            self.selected_point = self.field_point
            return self._action(view, "key", chord="Control+A")
        if self.stage == 3:
            for region in view["observed_regions"]:
                if (ranked_row(region) if self.selection == "first-available" else candidate_region(region, self.query)):
                    x, y = Box(**region["bounds_css_px"]).centre()
                    self.readings["candidate"] = dict(view_id=view["view_id"], ref=region["ref"])
                    return self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                        point_css_px=dict(x=x, y=y))
            # Give a changed query time to return while searching for its row.
            # The inspection and two polling intervals are fixed in all runs.
            if (self.wait_count < 2 and self.scan_steps >= self.wait_count + 1
                    and view["budgets"]["actions_remaining"] > 1):
                return self._action(view, "wait", duration_ms=(99, 100)[self.wait_count])
        action = self.search(view, self.stages[self.stage])
        if action["type"] == "stop":
            action["evidence"] = self.remember()
        return action

    def accept(self, action, receipt):
        status = receipt["status"]
        kind = action["type"]
        if kind == "key" and status == "applied":
            self.stage = 2
        elif kind == "type_text" and status == "applied":
            self.stage = 3
            self.begin_stage("type_text")
        elif kind == "pointer" and status == "applied":
            self.stage = len(self.stages)
        elif kind in ("type_text", "key") and status == "no_effect":
            self.failure = "The focused query replacement had no effect."
        elif status == "stale" and self.stage == 2:
            self.stage = 1
        elif kind == "wait" and status in ("applied", "no_effect"):
            self.wait_count += 1
            if status == "applied":
                self.visited.clear()  # Changed rows may occupy a point that was already inspected.
