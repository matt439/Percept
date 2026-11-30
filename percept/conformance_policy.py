"""Exercise the ordinary episode broker with the same five actions in each application."""
import argparse
import json

from .core import Box
from .demo import BASELINE, run


class ProbePolicy:
    def __init__(self):
        self.number = 0
        self.old_pointer = None

    def next(self, view):
        self.number += 1
        action = dict(schema_version="0.1", kind="action", action_id=f"action-{self.number:08d}",
                      view_id=view["view_id"])
        if self.number == 1:
            button = next((region for region in view["observed_regions"]
                           if region["pointer_permission"] == "click_and_hover"), None)
            if button is None:
                raise ValueError("The probe needs a visible actionable control in the initial full view")
            x, y = Box(**button["bounds_css_px"]).centre()
            self.old_pointer = dict(type="pointer", operation="click", point_css_px=dict(x=x, y=y),
                                    perceived_ref=button["ref"], view_id=view["view_id"])
            return dict(action, type="look", point_css_px=dict(x=x, y=y), dwell_ms=250)
        if self.number == 2:
            # A genuine observation supplied this point and ref, but its view has expired.
            return dict(action, **self.old_pointer)
        if self.number == 3:
            # Retrying just the ref against a fresh view must not dispatch a click either.
            return {**action, **self.old_pointer, "view_id": view["view_id"]}
        if self.number == 4:
            region = view["observed_regions"][0]
            x, y = Box(**region["bounds_css_px"]).centre()
            return dict(action, type="scroll", at_css_px=dict(x=x, y=y),
                        delta_x_css_px=-64, delta_y_css_px=0)
        return dict(action, type="stop", report_status="complete", summary="The task is complete.",
                    answer_items=[], evidence=[])

    def remember(self):
        return ()

    def accept(self, action, receipt):
        pass


class ObservedDispatch:
    """Record ordinary browser input forwarded by Episode, outside the policy."""
    def __init__(self, adapter):
        self.adapter = adapter
        self.inputs = []

    def __getattr__(self, attr):
        return getattr(self.adapter, attr)

    def click(self, x, y):
        self.inputs.append(dict(operation="click", x=x, y=y))
        return self.adapter.click(x, y)

    def scroll(self, x, y, dx, dy):
        moved = self.adapter.scroll(x, y, dx, dy)
        self.inputs.append(dict(operation="scroll", x=x, y=y, dx=dx, dy=dy, moved=moved))
        return moved


def exercise(adapter):
    observed = ObservedDispatch(adapter)
    result = run(observed, BASELINE, full_view=True, policy=ProbePolicy())
    result["conformance_dispatch"] = observed.inputs
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=("auradream", "decklab"), default="auradream")
    parser.add_argument("--task", required=True)
    parser.add_argument("--profile", choices=("full",), required=True)
    parser.add_argument("--scan-strategy", choices=("coverage",), required=True)
    args = parser.parse_args()
    if args.app == "auradream":
        from .auradream_policy import AuraBrowser
        adapter = AuraBrowser(args.task)
    else:
        from .browser_policy import LiveBrowser
        adapter = LiveBrowser(args.task)
    print(json.dumps(dict(operation="finish", scan_strategy=args.scan_strategy,
                          result=exercise(adapter))), flush=True)


if __name__ == "__main__":
    main()
