"""Run an observation-only policy against a disposable AuraDream browser session."""
import argparse
import json

from .browser_adapter import BrowserAdapter, exchange
from .browser_policy import CoverageScan, SCAN_COLUMNS, SCAN_ROWS
from .core import Box
from .demo import BASELINE, run
from .recovery_policy import ResumeNotices


CAPTION_TASKS = ("gallery-captions", "gallery-captions-reversed", "gallery-caption-action", "gallery-caption-action-reversed")
SELECTION_STAGES = ("Bin", "Lighthouse", "Restore")
STAGES = {"gallery-restore": ("Restore",), "setup-recovery": ("Restore", "Undo"),
          "gallery-selection": SELECTION_STAGES, **dict.fromkeys(CAPTION_TASKS, SELECTION_STAGES)}


class AuraBrowser(BrowserAdapter):
    """Trusted word provenance and independent state evaluation for the open task."""

    def __init__(self, task, exchange_func=exchange):
        targets = {"gallery-selection": "bin", **dict.fromkeys(CAPTION_TASKS, "lighthouse")}
        self.target = targets.get(task, STAGES[task][-1].casefold())
        super().__init__(exchange_func)

    def matches_target(self, chunk):
        # Another region can display the same word. Inspect admitted source words instead.
        return False

    def observe_target_reading(self, view_id, ref, source_words):
        sources = self.scene["target_sources"]
        if any(node in sources and word.casefold() == self.target for _, node, _, word in source_words):
            return [{"view_id": view_id, "ref": ref}]
        return None

    def evaluate(self, report, proof=None, *, word_evidence=None):
        claimed = bool(report and report["report_status"] == "complete")
        return self.request("evaluate", claimed_complete=claimed)


class AuraPolicy(CoverageScan):
    """Find each named control using the current projected words and pointer permissions."""

    def __init__(self, task):
        super().__init__(STAGES[task], "", "")

    def matches_button(self, label, goal):
        if goal == "Bin":
            # The visible count can share a chunk with the native button label.
            return label.casefold() in ("bin", "bin 2")
        # The recycle-bin button renders an arrow and word; either can share a text chunk.
        return label.casefold() in (goal.casefold(), f"↶ {goal.casefold()}")


class GalleryThumbnailSweep(AuraPolicy):
    """Keep entry and Restore searches fixed while sweeping the bin for the named thumbnail."""

    def __init__(self, task, *, guided_restore=False):
        super().__init__(task)
        self.guided_restore = guided_restore

    def choose_look(self, view, goal, local, cues, grid):
        width, height = (view["viewport_css_px"][k] for k in ("width", "height"))
        if self.guided_restore and goal == "Restore":
            # Positive control only. The existing native lightbox diagnostic
            # clicked Restore around (813, 640) in the 960 by 720 viewport.
            point = (.85 * width, .89 * height)
            if point not in self.visited:
                return point
        if goal == "Lighthouse":
            points = ((column * width, row * height) for row in SCAN_ROWS for column in SCAN_COLUMNS)
            return self.first_unvisited(points, width, height)
        return super().choose_look(view, goal, local, cues, grid)


def captioned_thumbnail(view, caption_box):
    """Return the one unlabelled, clickable region immediately above this visible caption."""
    grid = view["geometry_grid_css_px"]
    matches = []
    for region in view["observed_regions"]:
        if (region["perceived_affordance"] != "button_like" or region["pointer_permission"] != "click_and_hover"
                or region["geometry_quality"] == "uncertain" or region["observed_text_chunks"]):
            continue
        box = Box(**region["bounds_css_px"])
        gap = caption_box.y - (box.y + box.height)
        # Allow one grid cell of rounding where the edges meet. The entire
        # caption width must line up with this control, so a neighbouring
        # thumbnail or an icon above a single letter cannot supply its ref.
        if (box.x <= caption_box.x + grid and box.x + box.width >= caption_box.x + caption_box.width - grid
                and -grid <= gap <= caption_box.height and box.height >= caption_box.height):
            matches.append(region)
    return matches[0] if len(matches) == 1 else None


class GalleryCaptionPolicy(AuraPolicy):
    """Find the requested label on a thumbnail or directly below one."""

    def next(self, view):
        if self.stage >= len(self.stages) or self.stages[self.stage] != "Lighthouse":
            return super().next(view)
        captions = [region for region in view["observed_regions"]
                    if "Lighthouse" in (region["observed_text_chunks"] or ())]
        if len(captions) != 1:
            return self.search(view, "Lighthouse")
        caption = captions[0]
        if caption["pointer_permission"] == "click_and_hover":
            return super().next(view)
        if caption["perceived_affordance"] == "text_block" and caption["geometry_quality"] != "uncertain":
            box = Box(**caption["bounds_css_px"])
            thumbnail = captioned_thumbnail(view, box)
            if thumbnail:
                x, y = Box(**thumbnail["bounds_css_px"]).centre()
                return self._action(view, "pointer", operation="click", perceived_ref=thumbnail["ref"],
                                    point_css_px={"x": x, "y": y})
            # Inspect the upper edge of the caption's neighbourhood. The next
            # view must still show the word beside a current, unambiguous ref.
            if view["budgets"]["looks_remaining"] and view["budgets"]["actions_remaining"] > 1:
                point = (box.centre()[0], max(0, box.y - 2 * box.height))
                if point not in self.visited:
                    self.visited.add(point)
                    return self._action(view, "look", point_css_px=dict(zip(("x", "y"), point)), dwell_ms=250)
        return self.search(view, "Lighthouse")


class GalleryCaptionRowPolicy(GalleryCaptionPolicy):
    """Inspect an unread neighbour of the image the task asks to leave in Bin."""

    scan_strategy = "caption-row"

    def __init__(self, task):
        super().__init__(task)
        self.inspected_neighbour = False

    def choose_look(self, view, goal, local, cues, grid):
        if goal == "Lighthouse" and not self.inspected_neighbour:
            point = self.unread_neighbour(view)
            if point is not None:
                self.inspected_neighbour = True
                return point
        return super().choose_look(view, goal, local, cues, grid)

    def unread_neighbour(self, view):
        regions = view["observed_regions"]
        if any("Lighthouse" in (r["observed_text_chunks"] or ()) for r in regions):
            return None
        # Both image names are in the task. Their order and positions must come
        # from the current projection. Text and clickable captions can each form a row.
        anchors = [r for r in regions if "Harbour" in (r["observed_text_chunks"] or ())
                   and r["perceived_affordance"] in ("text_block", "button_like")
                   and r["geometry_quality"] != "uncertain"]
        if len(anchors) != 1:
            return None
        anchor = anchors[0]
        box = Box(**anchor["bounds_css_px"])
        x, y = box.centre()
        neighbours = []
        for region in regions:
            if (region["observed_text_chunks"] or region["reading_availability"] != "look_again"
                    or region["geometry_quality"] == "uncertain"
                    or region["perceived_affordance"] != anchor["perceived_affordance"]):
                continue
            other = Box(**region["bounds_css_px"])
            point = other.centre()
            if ((other.x >= box.x + box.width or box.x >= other.x + other.width)
                    and abs(point[1] - y) <= view["geometry_grid_css_px"]):
                neighbours.append(point)
        neighbours.sort(key=lambda point: (abs(point[0] - x), point))
        viewport = view["viewport_css_px"]
        return self.first_unvisited(neighbours, viewport["width"], viewport["height"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=STAGES, required=True)
    parser.add_argument("--profile", choices=("full", "reference"), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage", "caption-row", "top-to-bottom", "guided-restore"),
                        default="coverage")
    parser.add_argument("--max-looks", type=int)
    parser.add_argument("--measure-viewport", action="store_true",
                        help="record the projected aperture and reading area in trusted run metrics")
    parser.add_argument("--resume-notices", action="store_true",
                        help="resume the search if a visible interruption appears")
    args = parser.parse_args(argv)
    if args.scan_strategy == "coverage":
        policy = GalleryCaptionPolicy(args.task) if args.task in CAPTION_TASKS else AuraPolicy(args.task)
    elif args.scan_strategy == "caption-row":
        if args.task not in CAPTION_TASKS:
            parser.error("The caption-row search requires a gallery caption task")
        policy = GalleryCaptionRowPolicy(args.task)
    else:
        if args.task != "gallery-selection":
            parser.error("The thumbnail sweep requires the gallery-selection task")
        policy = GalleryThumbnailSweep(args.task, guided_restore=args.scan_strategy == "guided-restore")
    if args.resume_notices:
        policy = ResumeNotices(policy)
    browser = AuraBrowser(args.task)
    result = run(browser, BASELINE, full_view=args.profile == "full",
                 policy=policy, max_looks=args.max_looks)
    if args.measure_viewport:
        from .auradream_viewport import field_extents
        result["metrics"]["field_extents"] = field_extents(browser.viewport, args.profile)
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
