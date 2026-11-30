"""Find the named checklist item from the bottom of the page and untick it."""
import argparse
import json

from percept.browser_policy import CoverageScan
from percept.core import Box
from percept.demo import BASELINE, run

if __package__:
    from .policy import ChecklistBrowser
else:  # The trusted worker launches this file in the external checkout.
    from policy import ChecklistBrowser


RADIO_LABEL = "Radio off, phone away"


class ItemBrowser(ChecklistBrowser):
    label = RADIO_LABEL


class ItemSearch(CoverageScan):
    """Read across each part of the list, paging upwards with overlapping views."""

    def __init__(self):
        super().__init__((RADIO_LABEL,), "", "")
        self.at_top = False

    def preferred_looks(self, view, goal):
        width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
        points = []
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            for chunk in region["observed_text_chunks"] or ():
                if chunk and chunk != goal and chunk in goal:
                    box = Box(**region["bounds_css_px"])
                    x, y = box.centre()
                    # Move towards the missing beginning or end of a partially read label.
                    dx = .07 * width if goal.startswith(chunk) else -.07 * width
                    points.extend(((x, y), (x + dx, y)))
        points.extend((x * width, y * height) for y in (.84, .67, .5, .33, .16) for x in (.36, .64))
        return points

    def search(self, view, goal):
        regions = view["observed_regions"]
        budgets = view["budgets"]
        if (self.scan_steps >= 10 and not self.at_top and regions
                and budgets["looks_remaining"] > 0 and budgets["actions_remaining"] > 1):
            x, y = Box(**regions[0]["bounds_css_px"]).centre()
            return self._action(view, "scroll", at_css_px={"x": x, "y": y}, delta_x_css_px=0,
                                delta_y_css_px=-round(.65 * view["viewport_css_px"]["height"]))
        return super().search(view, goal)

    def accept(self, action, receipt):
        if action["type"] == "scroll":
            if receipt["status"] == "applied":
                self.begin_stage("scroll")
            elif receipt["status"] == "no_effect":
                self.at_top = True
        super().accept(action, receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("full", "reference"), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage",), default="coverage")
    args = parser.parse_args()
    result = run(ItemBrowser(), BASELINE, full_view=args.profile == "full", policy=ItemSearch())
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
