"""Search the projected AuraDream bin, inspect Harbour and restore Lighthouse."""
import argparse
import json

from .auradream_policy import AuraBrowser
from .core import Box
from .demo import BASELINE, ScanPolicy, run


def close_from_glyph(view):
    """Resolve a close mark whose measured line box extends past the actual button."""
    regions = view["observed_regions"]
    glyphs = [Box(**r["bounds_css_px"]) for r in regions
              if r["perceived_affordance"] == "text_block" and r["observed_text_chunks"] == ["✕"]]
    if len(glyphs) != 1:
        return None
    glyph = glyphs[0]
    matches = []
    for region in regions:
        box = Box(**region["bounds_css_px"])
        if (region["pointer_permission"] == "click_and_hover" and not region["observed_text_chunks"]
                and glyph.contains(*box.centre()) and box.contains(*glyph.centre())):
            matches.append(region)
    return matches[0] if len(matches) == 1 else None


class BinReturnPolicy(ScanPolicy):
    """Scan thumbnail captions and the lightbox using only the current projection."""

    def __init__(self, scan_strategy="coverage"):
        super().__init__(("Harbour", "✕", "Lighthouse", "Restore"), "", "")
        if scan_strategy not in ("coverage", "viewport-sweep"):
            raise ValueError("Unknown bin search strategy")
        self.scan_strategy = scan_strategy
        self.close_point = None
        self.inspection_point = None
        self.gallery_points = []
        self.last_thumbnail = None
        self.end_of_list = False

    def matches_button(self, label, goal):
        return label == goal or (goal == "Restore" and label == "↶ Restore")

    def next(self, view):
        if self.stage == 1:
            region = close_from_glyph(view)
            if region:
                point = dict(zip(("x", "y"), Box(**region["bounds_css_px"]).centre()))
                return self._action(view, "pointer", operation="click", perceived_ref=region["ref"], point_css_px=point)
        return super().next(view)

    def accept(self, action, receipt):
        if action["type"] == "scroll":
            if receipt["status"] == "applied":
                self.begin_stage("scroll")
            elif receipt["status"] == "no_effect":
                self.end_of_list = True
        if action["type"] == "pointer" and receipt["status"] == "applied":
            point = tuple(action["point_css_px"][axis] for axis in ("x", "y"))
            if self.stage == 0 and self.scan_strategy == "coverage":
                self.inspection_point = point
            elif self.stage == 1:
                self.close_point = point
        super().accept(action, receipt)

    def begin_stage(self, reason):
        super().begin_stage(reason)
        self.gallery_points.clear()
        self.last_thumbnail = None
        self.end_of_list = False

    def _fresh(self, points):
        # Nearby samples cover the same word-sized patch. Projected boxes can
        # shift slightly between a coarse peripheral cue and a foveal view.
        return next((p for p in points if not any(abs(p[0]-x) < 32 and abs(p[1]-y) < 22
                                                  for x, y in self.visited)), None)

    def _look(self, view, point):
        self.visited.add(point)
        return self._action(view, "look", point_css_px=dict(zip(("x", "y"), point)), dwell_ms=250)

    def _search_gallery(self, view, width, height):
        # Inspect the center of each image-sized shape, as in the list scene.
        # A familiar location still needs a current readable caption.
        shapes = [(Box(**r["bounds_css_px"]), r["reading_availability"]) for r in view["observed_regions"]
                  if r["pointer_permission"] == "click_and_hover"]
        cues = [Box(**r["bounds_css_px"]) for r in view["peripheral_cues"] if r["kind"] == "block"]
        tiles = [b for b, _ in shapes if b.width >= 64 and b.height >= 44]
        unread = [b for b, reading in shapes if reading != "readable_now"]
        for box in (b for b in unread + cues if b.width >= 64 and b.height >= 44):
            point = box.centre()
            if point not in self.gallery_points:
                self.gallery_points.append(point)
        point = self._fresh(sorted(self.gallery_points, key=lambda p: (p[1], p[0])))
        if tiles:
            self.last_thumbnail = tiles[0].centre()
        if point:
            return self._look(view, point)
        if self.last_thumbnail is not None and not self.end_of_list:
            if not tiles:
                return self._look(view, self.last_thumbnail)
            return self._action(view, "scroll", at_css_px=dict(zip(("x", "y"), tiles[0].centre())),
                                delta_x_css_px=0, delta_y_css_px=round(height * .20))
        if self.end_of_list:
            return self._action(view, "stop", report_status="confused",
                                summary="The bin search reached its end.", answer_items=[], evidence=[])
        # Explore both halves when the current projection has no image cue.
        sweep = ((width*x, height*y) for y in (.5, .3, .7, .1, .9) for x in (.5, .25, .75, .1, .9))
        point = self._fresh(sweep)
        return self._look(view, point) if point else super().search(view, self.stages[self.stage])

    def search(self, view, goal):
        if view["budgets"]["looks_remaining"] <= 0 or view["budgets"]["actions_remaining"] <= 1:
            return super().search(view, goal)
        width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
        if goal in ("Harbour", "Lighthouse"):
            if goal == "Lighthouse" and not self.visited and self.inspection_point and not self.end_of_list:
                # Resume from the last observed image. Reading after returning
                # or scrolling still costs a look if the desired label is new.
                return self._look(view, self.inspection_point)
            return self._search_gallery(view, width, height)
        # Search the top corners for the close glyph. On returning to the
        # lightbox, scan the control column where the glyph was last seen.
        if goal == "✕":
            points = [(width*x, height*y) for y in (.10, .26) for x in (.88, .12)]
        else:
            x = self.close_point[0] if self.close_point else width/2
            # A button flush against the edge can align with the outer edge of
            # a wider actions panel. Inspect inside that side of the viewport.
            if self.scan_strategy == "coverage":
                x = max(.15 * width, min(x, .85 * width))
            points = [(x, height*y) for y in (.9, .7, .5, .3, .1)]
        point = self._fresh(points)
        return self._look(view, point) if point else super().search(view, goal)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("bin-return",), default="bin-return")
    parser.add_argument("--scan-strategy", choices=("coverage", "viewport-sweep"), default="coverage")
    parser.add_argument("--profile", choices=("reference", "full"), required=True)
    args = parser.parse_args(argv)
    # The native Restore control supplies the worker's target provenance;
    # post-close thumbnail readings are selected from the projected trace.
    browser = AuraBrowser("gallery-restore")
    result = run(browser, BASELINE, full_view=args.profile == "full", policy=BinReturnPolicy(args.scan_strategy))
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
