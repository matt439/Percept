"""Follow projected fragments of the draft status during an ordinary search."""
import re

from .browser_policy import DraftPolicy
from .core import Box


class LineFollowingDraftPolicy(DraftPolicy):
    """Use paid looks to find adjoining words before submitting the original reader's citations."""

    draft_reader = "follow-line"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.next_button = None
        self.next_button_words = 0

    def read_answer(self, label, view, region):
        # Remember one promising button seen while still inspecting the count.
        # The remembered position can request a look, never authorize a click.
        next_goal = self.stages[self.stage + 1] if self.stage + 1 < len(self.stages) else None
        if (next_goal and label and region.get("pointer_permission") == "click_and_hover"
                and (self.matches_button(label, next_goal) or f" {label} " in f" {next_goal} ")):
            words = len(label.split())
            box = Box(**region["bounds_css_px"])
            if words > self.next_button_words:
                self.next_button_words = words
                self.next_button = box
            elif words == self.next_button_words and self.next_button and not self.next_button.overlaps(box):
                # Equally strong readings on separate buttons give no unique location.
                self.next_button = None
        return super().read_answer(label, view, region)

    def accept(self, action, receipt):
        if receipt["status"] == "stale" or (receipt["status"] == "applied"
                and action["type"] in ("pointer", "type_text", "scroll")):
            self.next_button = None
            self.next_button_words = 0
        super().accept(action, receipt)

    def preferred_looks(self, view, goal):
        ordinary = super().preferred_looks(view, goal)
        if goal != "read":
            if self.next_button and self.stage == 1:
                box = self.next_button
                x, y = box.centre()
                return [(x + fraction * box.width, y) for fraction in (0, -1/3, 1/3)] + ordinary
            return ordinary

        width = view["viewport_css_px"]["width"]
        if self.count and not self.qualifier:
            box = self.count.box
            if box.x + box.width >= .65 * width and box.width > 0:
                # A count near the right can continue on the next line. Read
                # from its left edge, using overlapping fields to cover seams.
                y = box.centre()[1] + box.height
                start = box.width / 2
                stride = max(view.get("geometry_grid_css_px", 4), box.width / 3)
                return [(start + column * stride, y)
                        for column in range(int((box.x - start) / stride) + 1)] + ordinary
        if self.count or self.qualifier:
            return ordinary

        # A bare "open" can have a count on its left. A number at the end
        # of a reading can have the task words on its right. Prioritize the
        # named cue, then the nearest line if several contain numbers.
        partials = []
        for region in view["observed_regions"]:
            if region.get("perceived_affordance") != "text_block":
                continue
            labels = region["observed_text_chunks"] or ()
            box = Box(**region["bounds_css_px"])
            x, y = box.centre()
            if "open" in labels:
                points = [(x, y), (x - box.width / 4, y)]
                rank = 0
            elif any(re.search(r"\b\d+$", label) for label in labels):
                points = [(x + box.width / 2, y)]
                rank = 1
            else:
                continue
            distance = abs(y - view["fixation_css_px"]["y"])
            partials.append((rank, distance, points))
        return [point for _, _, points in sorted(partials) for point in points] + ordinary
