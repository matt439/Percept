"""Search the projected AuraDream bin, inspect Harbour and restore Lighthouse."""
import argparse
import json

from .auradream_policy import AuraBrowser, captioned_thumbnail
from .core import Box
from .demo import BASELINE, ScanPolicy, run


CAPTION_SWEEPS = ("viewport-sweep-captions", "identified-thumbnail-wheel", "reacquire-thumbnail-wheel", "second-column-wheel")
WHEEL_STRATEGIES = ("identified-thumbnail-wheel", "reacquire-thumbnail-wheel", "second-column-wheel")
REACQUIRE_STRATEGIES = ("reacquire-thumbnail-wheel", "second-column-wheel")
STRATEGIES = ("coverage", "viewport-sweep", *CAPTION_SWEEPS)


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


def _named_caption(view, label):
    names = [r for r in view["observed_regions"] if r["observed_text_chunks"] == [label]]
    if len(names) == 1 and names[0]["geometry_quality"] != "uncertain":
        return names[0]
    return None


def _thumbnail_for_caption(view, caption):
    if caption["perceived_affordance"] == "button_like" and caption["pointer_permission"] == "click_and_hover":
        return caption
    if caption["perceived_affordance"] == "text_block" and caption["pointer_permission"] == "none":
        return captioned_thumbnail(view, Box(**caption["bounds_css_px"]))
    return None


def identified_thumbnail(view, label):
    """Resolve a currently read name on an image or immediately below it."""
    caption = _named_caption(view, label)
    return _thumbnail_for_caption(view, caption) if caption else None


class BinReturnPolicy(ScanPolicy):
    """Scan thumbnail captions and the lightbox using only the current projection."""

    def __init__(self, scan_strategy="coverage"):
        super().__init__(("Harbour", "✕", "Lighthouse", "Restore"), "", "")
        if scan_strategy not in STRATEGIES:
            raise ValueError("Unknown bin search strategy")
        self.scan_strategy = scan_strategy
        self.close_point = None
        self.inspection_point = None
        self.gallery_points = []
        self.last_thumbnail = None
        self.end_of_list = False
        self.inspected_tile = None
        self.wheel_fixation = None
        self.tile_top_offset = None
        self.tile_bottom_offset = None
        self.caption_offset = None
        self.reacquiring_tile = False
        self.reacquire_stage = 0
        self.reacquire_blocked = False
        self.sibling_column_x = None
        self.post_scroll = False
        self.sibling_points = []

    def matches_button(self, label, goal):
        return label == goal or (goal == "Restore" and label == "↶ Restore")

    def next(self, view):
        if self.scan_strategy in CAPTION_SWEEPS and self.stage in (0, 2):
            goal = self.stages[self.stage]
            caption = _named_caption(view, goal)
            if caption is not None:
                thumbnail = _thumbnail_for_caption(view, caption)
                if thumbnail:
                    box = Box(**thumbnail["bounds_css_px"])
                    if self.scan_strategy in WHEEL_STRATEGIES and goal == "Harbour":
                        self.inspected_tile = box
                        self.wheel_fixation = tuple(view["fixation_css_px"][k] for k in ("x", "y"))
                        fix_y = view["fixation_css_px"]["y"]
                        self.tile_top_offset = fix_y - box.y
                        self.tile_bottom_offset = fix_y - (box.y + box.height)
                        self.caption_offset = (fix_y - caption["bounds_css_px"]["y"]
                                               if caption["perceived_affordance"] == "text_block" else None)
                    point = dict(zip(("x", "y"), box.centre()))
                    return self._action(view, "pointer", operation="click",
                                        perceived_ref=thumbnail["ref"], point_css_px=point)
                if (caption["perceived_affordance"] == "text_block" and caption["pointer_permission"] == "none"
                        and view["budgets"]["looks_remaining"] and view["budgets"]["actions_remaining"] > 1):
                    box = Box(**caption["bounds_css_px"])
                    point = (box.centre()[0], max(0, box.y - 2 * box.height))
                    if point not in self.visited:
                        return self._look(view, point)
            return self.search(view, goal)
        if self.stage == 1:
            region = close_from_glyph(view)
            if region:
                point = dict(zip(("x", "y"), Box(**region["bounds_css_px"]).centre()))
                return self._action(view, "pointer", operation="click", perceived_ref=region["ref"], point_css_px=point)
        return super().next(view)

    def accept(self, action, receipt):
        if self.reacquiring_tile and action["type"] == "look" and receipt["status"] != "applied":
            self.reacquiring_tile = False
            self.wheel_fixation = None
            self.reacquire_blocked = True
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
        self.reacquiring_tile = False
        self.reacquire_stage = 0
        self.reacquire_blocked = False
        self.post_scroll = reason == "scroll"
        self.sibling_points.clear()

    def _fresh(self, points):
        # Nearby samples cover the same word-sized patch. Projected boxes can
        # shift slightly between a coarse peripheral cue and a foveal view.
        return next((p for p in points if not any(abs(p[0]-x) < 32 and abs(p[1]-y) < 22
                                                  for x, y in self.visited)), None)

    def _look(self, view, point):
        self.visited.add(point)
        return self._action(view, "look", point_css_px=dict(zip(("x", "y"), point)), dwell_ms=250)

    def _wheel_tile(self, view):
        """Find a named thumbnail in the column demonstrated by the Harbour inspection."""
        if self.inspected_tile is None:
            return None
        column, _ = self.inspected_tile.centre()
        grid = view["geometry_grid_css_px"]
        for region in view["observed_regions"]:
            chunks = region["observed_text_chunks"] or ()
            if len(chunks) != 1:
                continue
            tile = identified_thumbnail(view, chunks[0])
            if tile is None:
                continue
            box = Box(**tile["bounds_css_px"])
            # Another name needs a tile of the demonstrated size and column.
            # Compare projected sizes with one cell of rounding tolerance.
            if (box.x <= column < box.x + box.width and abs(box.width - self.inspected_tile.width) <= grid
                    and abs(box.height - self.inspected_tile.height) <= grid):
                return box
        return None

    def _reacquire_tile_point(self, view, height):
        """Spend a look on a current column tile to reacquire its name and demonstrated shape."""
        if (self.inspected_tile is None or self.reacquire_blocked or self.reacquire_stage >= 2
                or view["budgets"]["looks_remaining"] <= 0 or view["budgets"]["actions_remaining"] <= 1):
            return None
        column, _ = self.inspected_tile.centre()
        grid = view["geometry_grid_css_px"]
        fix_x, fix_y = view["fixation_css_px"]["x"], view["fixation_css_px"]["y"]
        if self.caption_offset is not None:
            captions = []
            for region in view["observed_regions"]:
                chunks = region["observed_text_chunks"] or ()
                if (region["perceived_affordance"] == "text_block" and region["pointer_permission"] == "none"
                        and region["geometry_quality"] != "uncertain" and len(chunks) == 1):
                    cbox = Box(**region["bounds_css_px"])
                    if (self.inspected_tile.x - grid <= cbox.x
                            and cbox.x + cbox.width <= self.inspected_tile.x + self.inspected_tile.width + grid):
                        captions.append(cbox)
            if len(captions) == 1:
                x = fix_x if self.inspected_tile.x <= fix_x < self.inspected_tile.x + self.inspected_tile.width else column
                y = max(0, min(height - 1, captions[0].y + self.caption_offset))
                point = (x, y)
                if point != (fix_x, fix_y) and point not in self.visited:
                    return point, 2
        if self.reacquire_stage >= 1:
            return None
        min_height = max(44, self.inspected_tile.height / 2)
        matches = []
        for region in view["observed_regions"]:
            if (region["perceived_affordance"] != "button_like"
                    or region["pointer_permission"] != "click_and_hover"
                    or region["geometry_quality"] == "uncertain"):
                continue
            box = Box(**region["bounds_css_px"])
            if (box.x <= column < box.x + box.width
                    and abs(box.width - self.inspected_tile.width) <= grid
                    and box.height >= min_height):
                matches.append((region, box))
        if len(matches) != 1:
            return None
        region, box = matches[0]
        x = fix_x if box.x <= fix_x < box.x + box.width else column
        if self.caption_offset is not None:
            if region["observed_text_chunks"] or box.height > self.inspected_tile.height * 2:
                return None
            y = max(0, min(height - 1, box.y + self.inspected_tile.height))
        else:
            if box.height >= self.inspected_tile.height - grid:
                return None
            offset = self.tile_top_offset if box.centre()[1] >= fix_y else box.height + self.tile_bottom_offset
            y = max(0, min(height - 1, box.y + offset))
        point = (x, y)
        return (point, 1) if point != (fix_x, fix_y) and point not in self.visited else None

    def _record_sibling_column(self, view):
        if self.inspected_tile is None or self.sibling_column_x is not None:
            return
        grid = view["geometry_grid_css_px"]
        for region in view["observed_regions"]:
            if (region["perceived_affordance"] != "button_like"
                    or region["pointer_permission"] != "click_and_hover"
                    or region["geometry_quality"] == "uncertain"):
                continue
            box = Box(**region["bounds_css_px"])
            disjoint = (box.x >= self.inspected_tile.x + self.inspected_tile.width
                        or box.x + box.width <= self.inspected_tile.x)
            if (disjoint and abs(box.width - self.inspected_tile.width) <= max(grid * 4, 16)
                    and self.inspected_tile.height - grid <= box.height <= self.inspected_tile.height * 2):
                self.sibling_column_x = box.centre()[0]
                return

    def _post_scroll_sibling_point(self, view, height):
        fix_y = view["fixation_css_px"]["y"]
        column, _ = self.inspected_tile.centre()
        grid = view["geometry_grid_css_px"]
        min_height = max(44, self.inspected_tile.height / 2)
        y = fix_y
        for region in view["observed_regions"]:
            if (region["pointer_permission"] != "click_and_hover"
                    or region["geometry_quality"] == "uncertain"):
                continue
            box = Box(**region["bounds_css_px"])
            if (box.x <= column < box.x + box.width
                    and abs(box.width - self.inspected_tile.width) <= grid
                    and box.height >= min_height):
                if self.caption_offset is not None:
                    y = max(0, min(height - 1, box.y + self.inspected_tile.height))
                else:
                    offset = self.tile_top_offset if box.centre()[1] >= fix_y else box.height + self.tile_bottom_offset
                    y = max(0, min(height - 1, box.y + offset))
                break
        return self.sibling_column_x, y

    def _identified_wheel(self, view, tile, height):
        if tile is not None:
            self.reacquiring_tile = False
            self.reacquire_stage = 0
            return self._action(view, "scroll", at_css_px=dict(zip(("x", "y"), tile.centre())),
                                delta_x_css_px=0, delta_y_css_px=round(height * .20))
        if self.scan_strategy in REACQUIRE_STRATEGIES:
            target = self._reacquire_tile_point(view, height)
            if target is not None:
                point, stage = target
                self.reacquiring_tile = True
                self.reacquire_stage = stage
                return self._look(view, point)
        if self.wheel_fixation is not None and not self.reacquiring_tile and not self.reacquire_blocked:
            # A remembered fixation buys only a look. Test the new view's word and
            # thumbnail again before issuing the ordinary wheel at its current point.
            self.reacquiring_tile = True
            return self._look(view, self.wheel_fixation)
        return self._action(view, "stop", report_status="confused",
                            summary="Could not identify a current bin thumbnail for scrolling.",
                            answer_items=[], evidence=[])

    def _search_gallery(self, view, width, height):
        identified_wheel = self.scan_strategy in WHEEL_STRATEGIES
        if self.scan_strategy == "second-column-wheel":
            self._record_sibling_column(view)
        tile = self._wheel_tile(view) if identified_wheel else None
        if tile is not None:
            self.wheel_fixation = tuple(view["fixation_css_px"][k] for k in ("x", "y"))
        if self.reacquiring_tile:
            return self._identified_wheel(view, tile, height)
        if (self.scan_strategy == "second-column-wheel" and self.post_scroll and not self.end_of_list
                and self.sibling_column_x is not None and self.inspected_tile is not None):
            if not self.sibling_points:
                self.sibling_points = [self._post_scroll_sibling_point(view, height)]
            sibling = self._fresh(self.sibling_points)
            if sibling is not None:
                return self._look(view, sibling)
            return self._identified_wheel(view, tile, height)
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
            if identified_wheel:
                return self._identified_wheel(view, tile, height)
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
    parser.add_argument("--scan-strategy", choices=STRATEGIES,
                        default="coverage")
    parser.add_argument("--profile", choices=("reference", "full"), required=True)
    args = parser.parse_args(argv)
    # The native Restore control supplies the worker's target provenance;
    # post-close thumbnail readings are selected from the projected trace.
    browser = AuraBrowser("gallery-restore")
    result = run(browser, BASELINE, full_view=args.profile == "full", policy=BinReturnPolicy(args.scan_strategy))
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
