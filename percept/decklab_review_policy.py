"""Find task cues and follow them through bounded, projected browser views."""

from dataclasses import dataclass
import re

from .core import Box
from .demo import BASELINE, NARROW, ScanPolicy, run


PROFILES = {"reference": (BASELINE, False), "narrow": (NARROW, False), "full": (BASELINE, True)}
INITIAL_SCAN = (
    (.50, .50), (.50, .09), (.13, .09), (.87, .09), (.50, .93), (.13, .93), (.87, .93),
    (.50, .23), (.13, .23), (.87, .23), (.13, .50), (.87, .50),
    (.50, .72), (.13, .72), (.87, .72), (.50, .35), (.13, .35), (.87, .35),
)
GRID_ROWS = (.03, .14, .26, .38, .50, .62, .74, .86, .97)
GRID_COLUMNS = (.04, .18, .34, .50, .66, .82, .96)
MAX_WHEEL_ATTEMPTS = 6


def _words(label):
    return tuple(re.findall(r"[^\W_]+", label.casefold().replace("&", " and ")))


def _contains(words, phrase):
    return any(words[i:i + len(phrase)] == phrase for i in range(len(words) - len(phrase) + 1))


def _point(point):
    return dict(zip(("x", "y"), point))


def _box(region):
    return Box(**region["bounds_css_px"])


@dataclass(frozen=True)
class ReviewStep:
    mode: str
    label: str | None
    phrases: tuple[tuple[str, ...], ...]
    value: str | None = None

    @classmethod
    def from_public(cls, step):
        mode = step["mode"]
        if mode == "type":
            value = step["value"]
            if not 1 <= len(value) <= 64 or not value.isprintable():
                raise ValueError("Type steps require 1–64 printable characters")
            return cls(mode, None, (), value)
        if mode not in ("read", "click"):
            raise ValueError("Review steps use read, click or type")
        label = step["label"]
        phrases = tuple(_words(text) for text in (label, *step.get("aliases", ())))
        if not all(phrases):
            raise ValueError("Find steps require visible task words")
        return cls(mode, label, phrases)

    def match(self, chunk):
        words = _words(chunk)
        if self.mode == "read":
            return any(_contains(words, phrase) for phrase in self.phrases)
        return words in self.phrases


class ReviewPolicy(ScanPolicy):
    """Search with the same observation and input rules in every review condition."""

    def __init__(self, steps):
        super().__init__(tuple(ReviewStep.from_public(step) for step in steps), "", "")
        if not self.stages:
            raise ValueError("A review task requires at least one step")
        self.milestones = []
        self.sightings = []
        self.pending = None
        self.looks = 0
        self.stop_reason = None
        self.looks_here = 0
        self.wheel_attempts = 0
        self.scrolled = 0
        self.last_wheel_look = -3
        self.wheel_anchor = None
        self.wheel_anchor_used = False
        self.wheel_points = set()
        self.click_points = set()
        self.type_attempted = False

    def _record(self, goal, view, region, text=None, action=None):
        return dict(step=self.stage + 1, mode=goal.mode, label=goal.label, look=self.looks,
                    view_id=view["view_id"], ref=region["ref"], observed_text=text,
                    action_id=action["action_id"] if action else None)

    def _advance(self, event, reason):
        self.milestones.append(event)
        self.stage += 1
        if reason != "read":
            self.visited.clear()
            self.wheel_points.clear()
            self.click_points.clear()
            self.looks_here = 0
            self.scrolled = 0
            self.wheel_anchor = None
            self.wheel_anchor_used = False

    def _stop(self, view, reason):
        self.stop_reason = reason
        complete = reason == "completed"
        summary = "Attempted all task steps." if complete else "Search ended before the next task step."
        return self._action(view, "stop", report_status="complete" if complete else "confused",
                            summary=summary, answer_items=[], evidence=[])

    def next(self, view):
        while self.stage < len(self.stages):
            goal = self.stages[self.stage]
            if view["budgets"]["actions_remaining"] <= 1 and goal.mode != "read":
                return self._stop(view, "action_budget")
            if goal.mode == "type":
                if self.type_attempted:
                    return self._stop(view, "type_not_applied")
                field = next((region for region in view["observed_regions"]
                              if region["ref"] == view["focus_ref"] and region["can_type_if_focused"]
                              and "focus_ring" in region["visible_cues"]), None)
                if field:
                    action = self._action(view, "type_text", text=goal.value)
                    self.pending = self._record(goal, view, field, action=action)
                    self.type_attempted = True
                    return action
                return self._search(view, goal)
            if goal.mode == "read":
                match = next(((region, chunk) for region in view["observed_regions"]
                              for chunk in region["observed_text_chunks"] or () if goal.match(chunk)), None)
                if match:
                    self._advance(self._record(goal, view, *match), "read")
                    continue
            else:
                action = self._select_click(goal, view)
                if action:
                    return action
            return self._search(view, goal)
        return self._stop(view, "completed")

    def _select_click(self, goal, view):
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            label = next((chunk for chunk in region["observed_text_chunks"] or () if goal.match(chunk)), None)
            if label is None:
                continue
            if not self.sightings or self.sightings[-1]["step"] != self.stage + 1:
                self.sightings.append(self._record(goal, view, region, label))
            bounds = _box(region)
            x, y = bounds.centre()
            points = ((x, y), (x - bounds.width / 4, y), (x + bounds.width / 4, y))
            for point in points:
                key = tuple(round(n / 4) for n in point)
                if key not in self.click_points:
                    self.click_points.add(key)
                    action = self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                                          point_css_px=_point(point))
                    self.pending = self._record(goal, view, region, label, action)
                    return action
        return None

    @staticmethod
    def _partial_looks(view, goal):
        width = view["viewport_css_px"]["width"]
        for region in view["observed_regions"]:
            if goal.mode == "click" and region["pointer_permission"] != "click_and_hover":
                continue
            x, y = _box(region).centre()
            for chunk in region["observed_text_chunks"] or ():
                words = _words(chunk)
                if not words or len(chunk) < 3:
                    continue
                for phrase in goal.phrases:
                    if len(words) >= len(phrase) or not _contains(phrase, words):
                        continue
                    if phrase[:len(words)] != words:
                        yield x - .08 * width, y
                    if phrase[-len(words):] != words:
                        yield x + .08 * width, y
                    yield x, y + min(24, .04 * view["viewport_css_px"]["height"])

    def _look_points(self, view, goal):
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        yield from self._partial_looks(view, goal)
        cues = [_box(region).centre() for region in view["peripheral_cues"] if region["kind"] == "block"]
        cues += [_box(region).centre() for region in view["observed_regions"]
                 if region["reading_availability"] == "look_again"
                 and (goal.mode == "read" or region["pointer_permission"] == "click_and_hover")]
        if self.looks_here % 3 == 1:
            yield from cues
        yield from ((w * x, h * y) for x, y in INITIAL_SCAN)
        if self.looks_here % 3 != 1:
            yield from cues
        yield from ((w * x, h * y) for y in GRID_ROWS for x in GRID_COLUMNS)

    @staticmethod
    def _wheel_points(view):
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        candidates = [_box(region).centre() for region in view["observed_regions"]]
        candidates = [p for p in candidates if .15 * h < p[1] < .9 * h]
        candidates.sort(key=lambda p: ((p[0] - w / 2)**2 + (p[1] - h * .59)**2, p))
        return candidates

    def _wheel(self, view, points):
        height = view["viewport_css_px"]["height"]
        for point in points:
            key = tuple(round(n / 24) for n in point)
            if key not in self.wheel_points:
                self.wheel_points.add(key)
                self.wheel_attempts += 1
                self.last_wheel_look = self.looks
                return self._action(view, "scroll", at_css_px=_point(point), delta_x_css_px=0,
                                    delta_y_css_px=round(height * .57))
        return None

    def _search(self, view, goal):
        if view["budgets"]["actions_remaining"] <= 1:
            return self._stop(view, "action_budget")
        if view["budgets"]["looks_remaining"] == 0:
            return self._stop(view, "look_budget")
        # Inspect the entry screen before wheeling, then preserve a share of the budget
        # for newly visible content. A no-effect wheel leaves the current scan intact.
        interval = 18 if self.scrolled == 0 else 9
        wheel_points = self._wheel_points(view)
        if wheel_points:
            self.wheel_anchor = wheel_points[0]
        if (self.wheel_attempts < MAX_WHEEL_ATTEMPTS and self.looks_here >= interval
                and self.looks - self.last_wheel_look >= 3):
            if action := self._wheel(view, wheel_points):
                return action
            if not wheel_points and self.wheel_anchor and not self.wheel_anchor_used:
                self.wheel_anchor_used = True
                return self._action(view, "look", point_css_px=_point(self.wheel_anchor), dwell_ms=250)
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        for point in self._look_points(view, goal):
            x, y = point
            key = (round(x / 8), round(y / 8))
            if key not in self.visited and 0 <= x < w and 0 <= y < h:
                self.visited.add(key)
                return self._action(view, "look", point_css_px=_point(point), dwell_ms=250)
        return self._stop(view, "search_exhausted")

    def accept(self, action, receipt):
        kind = action["type"]
        if receipt["status"] == "applied":
            if kind == "look":
                self.looks += 1
                self.looks_here += 1
            if kind == "scroll":
                self.visited.clear()
                self.wheel_points.clear()
                self.click_points.clear()
                self.looks_here = 0
                self.scrolled += 1
                self.wheel_anchor = None
                self.wheel_anchor_used = False
            if self.pending and self.pending["action_id"] == action["action_id"]:
                self._advance(self.pending, kind)
                self.type_attempted = False
        self.pending = None

    def summary(self):
        stalled = None
        if self.stage < len(self.stages):
            goal = self.stages[self.stage]
            stalled = dict(step=self.stage + 1, mode=goal.mode, label=goal.label)
        return dict(completed=stalled is None, steps_total=len(self.stages), stalled_step=stalled,
                    stop_reason=self.stop_reason, milestones=self.milestones, sightings=self.sightings)


def run_review_policy(adapter, steps, profile, *, seed=0, max_looks=None, row_title=None):
    """Record a policy trace separately from evidence of what its inputs changed."""
    persona, full_view = PROFILES[profile]
    if row_title is None:
        policy = ReviewPolicy(steps)
    else:
        from .library_preview_policy import LibraryPreviewPolicy
        policy = LibraryPreviewPolicy(steps, row_title)
    result = run(adapter, persona, seed, full_view=full_view, policy=policy, max_looks=max_looks)
    return {**result, "policy": policy.summary()}
