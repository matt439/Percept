"""Run an observation-only policy against a disposable AuraDream browser session."""
import argparse
import json

from .browser_adapter import BrowserAdapter, exchange
from .browser_policy import CoverageScan, SCAN_COLUMNS, SCAN_ROWS
from .demo import BASELINE, run
from .recovery_policy import ResumeNotices


STAGES = {"gallery-restore": ("Restore",), "setup-recovery": ("Restore", "Undo"),
          "gallery-selection": ("Bin", "Lighthouse", "Restore")}


class AuraBrowser(BrowserAdapter):
    """Trusted word provenance and independent state evaluation for the open task."""

    def __init__(self, task, exchange_func=exchange):
        self.target = "bin" if task == "gallery-selection" else STAGES[task][-1].casefold()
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=STAGES, required=True)
    parser.add_argument("--profile", choices=("full", "reference"), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage", "top-to-bottom", "guided-restore"), default="coverage")
    parser.add_argument("--max-looks", type=int)
    parser.add_argument("--measure-viewport", action="store_true",
                        help="record the projected aperture and reading area in trusted run metrics")
    parser.add_argument("--resume-notices", action="store_true",
                        help="resume the search if a visible interruption appears")
    args = parser.parse_args(argv)
    if args.scan_strategy == "coverage":
        policy = AuraPolicy(args.task)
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
