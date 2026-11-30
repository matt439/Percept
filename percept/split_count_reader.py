"""Read a trailing count when both qualifier words wrap to the next line."""
import re

from .browser_policy import DraftPolicy, StatusFragment
from .core import Box


class SplitCountDraftPolicy(DraftPolicy):
    draft_reader = "split-count"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bare_count = None
        self.split_evidence = None

    def read_answer(self, label, view, region):
        original = super().read_answer(label, view, region)
        if original is not None:
            return original
        if (region.get("perceived_affordance") != "text_block"
                or region.get("geometry_quality") == "uncertain"):
            return None

        width = view["viewport_css_px"]["width"]
        box = Box(**region["bounds_css_px"])
        numeral = re.search(r"(?:^|\s)([0-9]+)$", label)
        if numeral and box.x + box.width >= .65 * width:
            ref = dict(view_id=view["view_id"], ref=region["ref"])
            self.bare_count = StatusFragment(numeral[1], box, ref)
        elif not re.match(r"^open slots\b", label):
            return None

        qualifier = self.qualifier
        if not self.bare_count or not qualifier or qualifier.text != "open slots":
            return None
        line = self.bare_count.box
        next_line = qualifier.box
        gap = next_line.y - (line.y + line.height)
        grid = view["geometry_grid_css_px"]
        if (self.bare_count.evidence != qualifier.evidence and next_line.x <= .35 * width
                and next_line.y > line.y and -grid <= gap <= max(grid, max(line.height, next_line.height) / 2)):
            self.split_evidence = [self.bare_count.evidence, qualifier.evidence]
            return int(self.bare_count.text)
        return None

    def preferred_looks(self, view, goal):
        ordinary = super().preferred_looks(view, goal)
        if goal != "read":
            return ordinary
        width = view["viewport_css_px"]["width"]
        if self.qualifier and self.qualifier.text == "open slots" and self.qualifier.box.x <= .35 * width:
            # Look for a count at the trailing edge of the preceding line.
            box = self.qualifier.box
            return [(.875 * width, box.centre()[1] - box.height)] + ordinary
        for region in view["observed_regions"]:
            if (region.get("perceived_affordance") == "text_block"
                    and region.get("geometry_quality") != "uncertain"
                    and "open" in (region["observed_text_chunks"] or ())):
                box = Box(**region["bounds_css_px"])
                fixation = view["fixation_css_px"]["x"]
                if box.x <= .35 * width and box.x < fixation < box.x + box.width:
                    # Align the left edge of the reading field with "open" so
                    # more of the following word may fit on the next paid look.
                    half_field = box.x + box.width - fixation
                    return [(box.x + half_field, box.centre()[1])] + ordinary
        return ordinary

    def answer_evidence(self):
        return self.split_evidence or super().answer_evidence()

    def remember(self):
        evidence = super().remember()
        if self.bare_count and not self.answer:
            return evidence + [self.bare_count.evidence]
        return evidence

    def accept(self, action, receipt):
        if self.answer is None and (receipt["status"] == "stale" or (
                receipt["status"] == "applied" and action["type"] in ("pointer", "scroll", "type_text"))):
            self.bare_count = None
        super().accept(action, receipt)
