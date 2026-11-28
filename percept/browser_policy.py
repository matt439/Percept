"""Internal trusted broker process for a coordinate-only DeckLab policy run."""
import json
import re
import sys

from .core import Box, Region
from .demo import BASELINE, NARROW, ScanPolicy, run


SCAN_ROWS = (.06, .19, .32, .45, .58, .71, .84, .94)
SCAN_COLUMNS = (.125, .31, .50, .69, .875)


def exchange(operation, **data):
    print(json.dumps(dict(operation=operation, **data)), flush=True)
    line = sys.stdin.readline()
    if not line:
        raise RuntimeError("Browser session closed")
    reply = json.loads(line)
    if not reply.get("ok"):
        raise RuntimeError("Browser operation failed")
    return reply["value"]


def union(boxes):
    x = min(b.x for b in boxes)
    y = min(b.y for b in boxes)
    r = max(b.x + b.width for b in boxes)
    bottom = max(b.y + b.height for b in boxes)
    return Box(x, y, r-x, bottom-y)


class LiveBrowser:
    def __init__(self, task):
        self.task = task
        self.revision = 0
        self.scene = exchange("capture")
        self.viewport = Box(0, 0, self.scene["width"], self.scene["height"])

    def capture(self):
        buttons = [(Box(**r["bounds"]), []) for r in self.scene["controls"] if not r["disabled"]]
        regions = []
        # The raw capture's text and styles are private. Reconstruct text only from admitted
        # measured word boxes, never from controls' private composed labels or AX.
        for row in self.scene["text"]:
            words = [(w["text"], Box(**w["box"])) for w in row["words"]]
            if not words:
                continue
            match = next((pending for box, pending in buttons if all(box.fits(b) for _, b in words)), None)
            if match is not None:
                match.extend((w, b, row["font_css_px"]) for w, b in words)
            else:
                regions.append(Region(f"row-{len(regions)}", union([b for _, b in words]),
                                      tuple(words), font_css_px=row["font_css_px"], contrast=None))
        controls = [Region(f"control-{i}", box, tuple((w,b) for w,b,_ in words), button=True,
                           font_css_px=min((f for _,_,f in words), default=16), contrast=None)
                    for i, (box, words) in enumerate(buttons)]
        return self.revision, tuple(controls + regions)

    def click(self, x, y):
        reply = exchange("click", x=x, y=y)
        if reply["changed"]:
            self.scene = reply["scene"]
            self.revision += 1
        return reply["changed"]

    def scroll(self, x, y, dx, dy):
        reply = exchange("scroll", x=x, y=y, dx=dx, dy=dy)
        if reply["moved"] or reply["scene"] != self.scene:
            self.scene = reply["scene"]
            self.revision += 1
        return reply["moved"]

    def matches_target(self, chunk):
        if self.task == "csv-guidance":
            return False  # CSV separates field and template proof from the Undo metric.
        return chunk == "Undo"

    def evaluate(self, report, proof=None):
        answers = {item["question_key"]: item["value"]
                   for item in (report or {}).get("answer_items", []) if item["evidence"]}
        return exchange("evaluate", answers=answers, proof=proof or {},
                        claimed_complete=bool(report and report["report_status"] == "complete"))


class CoverageScan(ScanPolicy):
    """Interleave spatial coverage with visible cues, without exposing fixture selectors."""

    scan_strategy = "coverage"

    def __init__(self, *args):
        super().__init__(*args)
        self.scan_steps = 0
        self.scene_anchor = None

    def begin_stage(self, reason):
        # Reading a newly discovered value is not a layout change. Don't walk the same
        # non-target text again. A coordinate click that changed the view is a fresh scene.
        if reason in ('pointer', 'scroll'):
            self.visited.clear()
            self.scene_anchor = None
        self.scan_steps = 0

    def first_unvisited(self, choices, width, height):
        def bucket(point):
            x, y = point
            return round(x / 8), round(y / 8)

        used = {bucket(point) for point in self.visited}
        return next((point for point in choices if bucket(point) not in used
                     and 0 <= point[0] < width and 0 <= point[1] < height), None)

    def choose_look(self, view, goal, local, cues, grid):
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        anchor = self.scene_anchor
        if anchor is None:
            anchor = self.scene_anchor = local[0]
        x, y = anchor
        # A centred lane plus both edge lanes, in each row. Alternate row coverage
        # with coarse region approaches so decorative fragments can't consume the budget.
        rows = sorted(SCAN_ROWS, key=lambda r: abs(r*h-y))
        columns = sorted(SCAN_COLUMNS, key=lambda c: abs(c*w-x))
        xy = [(c*w, r*h) for r in rows for c in columns]
        rim = [(a*w,b*h) for a,b in ((.50,.95),(.15,.9),(.85,.9),(.50,.07),(.15,.12),(.85,.12))]
        cross = [(c*w, y) for c in columns] + [(x, r*h) for r in rows[:2]]
        sweep = cross + rim + xy + grid
        slots = self.scan_steps
        self.scan_steps += 1
        choices = self.preferred_looks(view, goal) + (local if slots == 0 else [])
        choices += (cues + sweep) if slots % 3 == 1 else (sweep + cues)
        return self.first_unvisited(choices, w, h)


class DraftPolicy(CoverageScan):
    """Recognize the requested status, including a possible visible line wrap."""
    count = None
    qualifier = None
    combined = False

    def __init__(self, stages, question_key, read_prefix, *, scan_strategy="coverage"):
        super().__init__(stages, question_key, read_prefix)
        self.scan_strategy = scan_strategy

    def choose_look(self, view, goal, local, cues, grid):
        if self.scan_strategy == "top-to-bottom" and goal == "Undo":
            width = view["viewport_css_px"]["width"]
            height = view["viewport_css_px"]["height"]
            points = ((column * width, row * height) for row in SCAN_ROWS for column in SCAN_COLUMNS)
            return self.first_unvisited(points, width, height)
        return super().choose_look(view, goal, local, cues, grid)

    def preferred_looks(self, view, goal):
        if goal != "read":
            x,y = (view["fixation_css_px"][key] for key in ("x","y"))
            if any(r["pointer_permission"] == "click_and_hover"
                   and any(chunk in goal and chunk not in ("",goal)
                           for chunk in r["observed_text_chunks"] or ())
                   for r in view["observed_regions"]):
                return [(x+d,y) for d in (-16,16,-28,28)]
            return []
        if bool(self.count) == bool(self.qualifier):
            return []
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        if self.qualifier:
            x, y, _ = self.qualifier
            # A chunk beginning with a qualifier near the left edge may continue
            # a line ending at the right. Probe that edge at nearby heights.
            return [(.875*w, v) for offset in (0, -.025, -.05, .025, -.075)
                    if 0 <= (v := y + offset*h) < h]
        _, x, y, _ = self.count
        return [(.125*w, v) for offset in (0, .025, .05, -.025, .075)
                if 0 <= (v := y + offset*h) < h]

    def matches_button(self, label, goal):
        # Two visible words may identify the only requested preview conversion
        # control even when a third word falls just outside the aperture.
        return label == goal or (goal == "Use this draft" and label in ("Use this", "this draft"))

    def read_answer(self, label, view, region):
        match = re.search(r"\b(\d+) open slots\b", label)
        if match:
            return int(match[1])
        w = view["viewport_css_px"]["width"]
        box = Box(**region["bounds_css_px"])
        y = box.centre()[1]
        ref = dict(view_id=view["view_id"], ref=region["ref"])
        # Judge actual projected line geometry, not where gaze happened to be.
        # The full-view control can read both lines in one observation.
        right = box.x + box.width
        if right >= .65*w and (match := re.search(r"\b(\d+) open$", label)):
            self.count = (int(match[1]), right, y, ref)
        if box.x <= .35*w and re.match(r"^slots\b", label):
            self.qualifier = (box.x, y, ref)
        if self.count and self.qualifier and 12 <= self.qualifier[1] - self.count[2] <= 40:
            self.combined = True
            return self.count[0]
        return None

    def answer_evidence(self):
        if self.combined:
            return [self.count[-1], self.qualifier[-1]]
        return super().answer_evidence()

    def remember(self):
        if self.answer:
            return self.answer_evidence()
        return [piece[-1] for piece in (self.count, self.qualifier) if piece]

class CsvPolicy(CoverageScan):
    """Find CSV instructions; never activate the template or the file picker."""

    def __init__(self):
        super().__init__(["Add cards", "Import a list", "Where to export, or start a CSV",
                          "collect instructions"], "", "")
        self.proofs = {}
        self.pending = {}
        self.wheel_no_effect = False
        self.after_wheel = False

    def matches_button(self, label, goal):
        partial = {
            "Add cards": ("Add cards",),
            "Import a list": ("Import a list", "Import a", "a list"),
            "Where to export, or start a CSV": ("Where to export, or start a CSV", "Where to",
                                                "to export,", "export, or", "start a CSV"),
        }
        return label in partial.get(goal, ())

    def preferred_looks(self, view, goal):
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        # Text-first scan: sweep the leading edge in vertical order rather than
        # drawing a full horizontal cross before exploring another row.
        left_lane = [(.18*w, fraction*h) for fraction in (.25,.70,.83,.55,.38,.15,.94,.48,.62,.32,.75)]
        if goal != "collect instructions":
            return left_lane if self.scan_steps % 4 != 3 else []
        if not self.after_wheel:
            # Inspect the fold first when newly expanded content may be below it.
            return [(.31*w,.78*h),(.50*w,.72*h),(.68*w,.70*h),(.50*w,.55*h)]
        points = []
        for (key, word), (box, _) in self.pending.items():
            if key in self.proofs:
                continue
            x,y = box.centre()
            direction = 1 if word in ("set", "collector", "blank") else -1
            points.extend((x + direction*dx*w, y) for dx in (.11,.19,.26))
            if x > .65*w and direction > 0:
                points.append((.12*w,y+24))
            if x < .35*w and direction < 0:
                points.append((.85*w,y-24))
        fold = [(x*w,y*h) for y in (.80,.70,.60,.90,.52)
                for x in (.31,.58,.81,.15,.45)]
        return points + fold if self.scan_steps % 4 != 3 else []

    def _read_fragments(self, view):
        expected = {"set_code": ("set", "code", False),
                    "collector_number": ("collector", "number", False),
                    "blank_template": ("blank", "collection", True)}
        for region in view["observed_regions"]:
            ref = dict(view_id=view["view_id"], ref=region["ref"])
            box = Box(**region["bounds_css_px"])
            is_button = region["pointer_permission"] == "click_and_hover"
            for chunk in region["observed_text_chunks"] or ():
                words = re.findall(r"[a-z]+", chunk.lower())
                for key, (first, second, button) in expected.items():
                    if is_button != button or key in self.proofs:
                        continue
                    if any(a == first and b == second for a,b in zip(words, words[1:])):
                        self.proofs[key] = [ref]
                        break
                    for token in (first, second):
                        if token not in words:
                            continue
                        other = second if token == first else first
                        prior = self.pending.get((key, other))
                        if prior:
                            a,b = (box, prior[0]) if token == first else (prior[0], box)
                            dx,dy = b.centre()[0]-a.centre()[0], b.centre()[1]-a.centre()[1]
                            a_x, b_x = a.centre()[0], b.centre()[0]
                            w = view.get("viewport_css_px",{}).get("width", 393)
                            same_line = abs(dy) <= 13 and 0 < dx <= 130
                            wrapped = not button and 14 <= dy <= 30 and a_x >= .65*w and b_x <= .35*w
                            if same_line or wrapped:
                                self.proofs[key] = [prior[1], ref]
                                break
                        self.pending[(key, token)] = (box, ref)

    def remember(self):
        return [p for refs in self.proofs.values() for p in refs] + [
            ref for (key, _), (_, ref) in self.pending.items() if key not in self.proofs]

    def answer_items(self):
        return [dict(question_key=key, value=True if key == "blank_template" else key.replace("_", " "),
                     evidence=refs) for key,refs in self.proofs.items()]

    def next(self, view):
        if self.stage == 3:
            self._read_fragments(view)
            if len(self.proofs) == 3:
                self.stage = len(self.stages)
        return super().next(view)

    def search(self, view, goal):
        w,h = (view["viewport_css_px"][k] for k in ("width", "height"))
        willing_to_scroll = self.scan_steps >= 14 or (self.stage == 3 and not self.after_wheel)
        if (self.stage >= 2 and willing_to_scroll and not self.wheel_no_effect
                and view["budgets"]["actions_remaining"] > 1 and view["budgets"]["looks_remaining"] > 0):
            points = [Box(**r["bounds_css_px"]).centre() for r in view["observed_regions"]
                      if r["perceived_affordance"] == "text_block"]
            usable = [(x,y) for x,y in points if .12*h < y < .94*h]
            if usable:
                x,y = min(usable, key=lambda p: abs(p[1]-.53*h))
                return self._action(view, "scroll", at_css_px=dict(x=x,y=y),
                                    delta_x_css_px=0, delta_y_css_px=round(h*.38))
        return super().search(view, goal)

    def accept(self, action, receipt):
        if action["type"] == "pointer" and receipt["status"] == "applied":
            self.wheel_no_effect = False
        if action["type"] == "scroll":
            self.wheel_no_effect = receipt["status"] != "applied"
            if not self.wheel_no_effect:
                self.pending.clear()
                self.after_wheel = True
                # A previously visible template does not establish visibility after another wheel.
                self.proofs.pop("blank_template", None)
                self.begin_stage("scroll")
        super().accept(action, receipt)


def main():
    mode, task = sys.argv[1:3]
    scan_strategy = sys.argv[3] if len(sys.argv) > 3 else "coverage"
    policy = CsvPolicy() if task == "csv-guidance" else DraftPolicy(
        ["read", "Use this draft", "Undo"], "slots", "", scan_strategy=scan_strategy)
    result = run(LiveBrowser(task), NARROW if mode == "narrow" else BASELINE, full_view=mode == "full",
                 policy=policy)
    print(json.dumps(dict(operation="finish", scan_strategy=policy.scan_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
