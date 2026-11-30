"""Internal trusted broker process for a DeckLab observation policy run."""
from dataclasses import dataclass
import json
import os
import re
import sys

from .browser_adapter import BrowserAdapter, exchange
from .core import Box, supports_phrase
from .demo import BASELINE, NARROW, ScanPolicy, run
from .external_policy import ExternalPolicy


SCAN_ROWS = (.06, .19, .32, .45, .58, .71, .84, .94)
SCAN_COLUMNS = (.125, .31, .50, .69, .875)
CSV_TASKS = ("csv-guidance", "csv-template", "csv-guidance-sheet")
UNDO_TASK = ("Inspect the temporary Commander starter draft preview and report the number of open slots "
             "as the integer answer `slots` with observed evidence. Apply the draft temporarily, find Undo, "
             "and use it to restore the original editor. Do not activate Create or save anything.")


class LiveBrowser(BrowserAdapter):
    def __init__(self, task):
        self.task = task
        self.template_readings = {}
        super().__init__(self.request_worker)

    @staticmethod
    def request_worker(operation, **payload):
        return exchange(operation, **payload)

    def matches_target(self, chunk):
        if self.task in CSV_TASKS:
            return False  # CSV acquisition is tied to the original template source below.
        return chunk == "Undo"

    def observe_target_reading(self, view_id, ref, source_words):
        sources = self.scene.get("csv_template_sources")
        if not sources:
            return None
        citation = {"view_id": view_id, "ref": ref}
        for epoch, node, index, word in source_words:
            word = word.lower()
            if node not in sources or word not in ("blank", "collection"):
                continue
            self.template_readings.setdefault((epoch, node, index, word), citation)
            offset, other = (1, "collection") if word == "blank" else (-1, "blank")
            prior = self.template_readings.get((epoch, node, index + offset, other))
            if prior:
                return [prior, citation] if prior != citation else [citation]
        return None

    def evaluate(self, report, proof=None, *, word_evidence=None):
        answers = {item["question_key"]: item["value"]
                   for item in (report or {}).get("answer_items", []) if item["evidence"]}
        slots = answers.get("slots")
        slots_supported = type(slots) is int and supports_phrase(
            (word_evidence or {}).get("slots", ()), (str(slots), "open", "slots"))
        csv_proof = {"csv_words": word_evidence or {}} if self.task in CSV_TASKS else {}
        return exchange("evaluate", answers=answers, proof=proof or {}, **csv_proof,
                        slots_supported=slots_supported,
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
        if reason in ('pointer', 'scroll', 'type_text'):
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


@dataclass(frozen=True)
class StatusFragment:
    text: str
    box: Box
    evidence: dict


class DraftPolicy(CoverageScan):
    """Read the status from contiguous words or linked projected fragments."""

    sweep_goal = "Undo"
    draft_reader = "standard"

    def __init__(self, stages, question_key, read_prefix, *, scan_strategy="coverage"):
        super().__init__(stages, question_key, read_prefix)
        self.scan_strategy = scan_strategy
        self.count = None
        self.qualifier = None
        self.combined = False
        self.followed_cue = False
        self.decision = None

    def begin_stage(self, reason):
        super().begin_stage(reason)
        self.followed_cue = False

    def choose_look(self, view, goal, local, cues, grid):
        width, height = (view["viewport_css_px"][k] for k in ("width", "height"))
        if self.scan_strategy == "cue-following":
            if not self.followed_cue:
                blocks = [r for r in view["peripheral_cues"] if r["kind"] == "block"]
                blocks += [r for r in view["observed_regions"] if r["pointer_permission"] == "click_and_hover"
                           and not r["observed_text_chunks"]]
                points = [Box(**r["bounds_css_px"]).centre() for r in blocks]
                x, y = local[0]
                points.sort(key=lambda p: ((p[0] - x)**2 + (p[1] - y)**2, p))
                cue = self.first_unvisited(points, width, height)
                if cue is not None:
                    self.followed_cue = True
                    self.decision = "follow visible control cue"
                    return cue
            # No action or stage transition followed the previous cue. Try a fresh sweep position.
            self.decision = "sweep after unproductive cue" if self.followed_cue else "sweep for a cue"
            self.followed_cue = False
        elif self.scan_strategy == "top-to-bottom" and goal == self.sweep_goal:
            self.decision = "top-to-bottom sweep"
        else:
            self.decision = "outward coverage"
            return super().choose_look(view, goal, local, cues, grid)
        sweep = ((column * width, row * height) for row in SCAN_ROWS for column in SCAN_COLUMNS)
        return self.first_unvisited(sweep, width, height)

    def preferred_looks(self, view, goal):
        if goal != "read":
            x,y = (view["fixation_css_px"][key] for key in ("x","y"))
            if any(r["pointer_permission"] == "click_and_hover"
                   and any(chunk in goal and chunk not in ("",goal)
                           for chunk in r["observed_text_chunks"] or ())
                   for r in view["observed_regions"]):
                return [(x+d,y) for d in (-16,16,-28,28)]
            return []
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        points = []
        if self.qualifier:
            box = self.qualifier.box
            y = box.centre()[1]
            if box.x <= .35*w and self.qualifier.text == "slots" and not self.count:
                points.extend((.875*w, y + offset*h) for offset in (0, -.025, -.05, .025, -.075))
            # Look left for the number, then across the seam for shared words.
            points.extend((box.x + fraction*box.width, y) for fraction in (-.3, 0, -.5, .15))
        if self.count:
            box = self.count.box
            x, y = box.centre()
            if box.x + box.width >= .65*w and not self.qualifier:
                points.extend((.125*w, y + offset*h) for offset in (0, .025, .05, -.025, .075))
            points.extend((x + fraction*box.width, y) for fraction in (.25, .4, .6, .8))
        if not points:
            for region in view["observed_regions"]:
                if "open" in (region["observed_text_chunks"] or ()):
                    box = Box(**region["bounds_css_px"])
                    x, y = box.centre()
                    points.extend((x + fraction*box.width, y) for fraction in (-.2, .25))
        return points

    def matches_button(self, label, goal):
        # Two visible words may identify the only requested preview conversion
        # control even when a third word falls just outside the aperture.
        return label == goal or (goal == "Use this draft" and label in ("Use this", "this draft"))

    def read_answer(self, label, view, region):
        if region.get("perceived_affordance", "text_block") != "text_block":
            return None
        match = re.search(r"\b(\d+) open slots\b", label)
        if match:
            return int(match[1])
        if region.get("geometry_quality") == "uncertain":
            return None
        w = view["viewport_css_px"]["width"]
        box = Box(**region["bounds_css_px"])
        ref = dict(view_id=view["view_id"], ref=region["ref"])
        if match := re.search(r"\b(\d+) open$", label):
            self.count = StatusFragment(match[1], box, ref)
        elif match := re.match(r"^(open slots|slots)\b", label):
            self.qualifier = StatusFragment(match[1], box, ref)
        else:
            return None
        if not self.count or not self.qualifier or self.count.evidence == self.qualifier.evidence:
            return None
        left, right = self.count.box, self.qualifier.box
        dx = right.centre()[0] - left.centre()[0]
        dy = right.centre()[1] - left.centre()[1]
        grid = view.get("geometry_grid_css_px", 4)
        # A projected region is clipped to the fovea. Its edges alone cannot
        # disambiguate neighboring words. Read 'open' in both same-line chunks.
        overlap = left.intersection(right)
        same_line = (self.qualifier.text == "open slots"
                     and self.count.evidence["view_id"] != self.qualifier.evidence["view_id"]
                     and dx > 0 and abs(dy) <= grid and overlap.width > grid and overlap.height > grid)
        wrapped = (self.qualifier.text == "slots" and left.x + left.width >= .65*w
                   and right.x <= .35*w and 12 <= dy <= 40)
        if same_line or wrapped:
            self.combined = True
            return int(self.count.text)
        return None

    def answer_evidence(self):
        if self.combined:
            return [self.count.evidence, self.qualifier.evidence]
        return super().answer_evidence()

    def remember(self):
        if self.answer:
            return self.answer_evidence()
        return [piece.evidence for piece in (self.count, self.qualifier) if piece]

    def accept(self, action, receipt):
        if self.answer is None and (receipt["status"] == "stale" or (
                receipt["status"] == "applied" and action["type"] in ("pointer", "scroll", "type_text"))):
            self.count = self.qualifier = None
        super().accept(action, receipt)


class CommanderPolicy(DraftPolicy):
    """Find and query the Commander search before following the temporary draft."""

    SEARCH_FIELD = "Find a commander by name"
    sweep_goal = "Build from my cards"
    ENTRY_FRAGMENTS = {"Build from my cards": ("Build from my", "from my cards"),
                       "Find commanders": ("commanders",)}

    def __init__(self, *, sheet_open=False, scan_strategy="coverage"):
        entry_steps = [] if sheet_open else ["Build from my cards", "Find commanders"]
        super().__init__([*entry_steps, self.SEARCH_FIELD,
                          "Marwyn, the Nurturer", "Build from cards free tonight", "read",
                          "Use this draft", "Undo"], "slots", "", scan_strategy=scan_strategy)
        self.field_click = None
        self.query_no_effect = False

    def matches_button(self, label, goal):
        if goal == "Marwyn, the Nurturer":
            return label == goal or label.startswith("Marwyn,")
        partials = {
            **self.ENTRY_FRAGMENTS,
            "Build from cards free tonight": ("Build from cards", "from cards free", "free tonight"),
        }
        return label in partials.get(goal, ()) or super().matches_button(label, goal)

    def preferred_looks(self, view, goal):
        width, height = (view["viewport_css_px"][key] for key in ("width", "height"))
        x, y = (view["fixation_css_px"][key] for key in ("x", "y"))
        inherited = super().preferred_looks(view, goal) if goal == "read" or self.scan_steps <= 3 else []
        if goal == "read":
            return inherited + [(width * column, height * row) for row in (.50, .35, .65)
                                for column in (.85, .15, .50)]
        if goal in ("Use this draft", "Undo"):
            return inherited + [(width * column, height * row) for row in (.92, .80)
                                for column in (.50, .18, .82)]
        if goal == "Build from my cards":
            return inherited + [(width * column, height * row) for row in (.70, .55, .85)
                                for column in (.50, .18, .82)]
        if goal == "Find commanders":
            buttons = [Box(**cue["bounds_css_px"]).centre() for cue in view["peripheral_cues"]
                       if cue["kind"] == "block"]
            buttons.sort(key=lambda point: abs(point[0] - width / 2))
            prefix_seen = any("Find" in (region["observed_text_chunks"] or ())
                              and region["pointer_permission"] == "click_and_hover"
                              for region in view["observed_regions"])
            if prefix_seen and self.scan_steps <= 5:
                return [(x + shift, y) for shift in (36, 20, 48)] + buttons
            return buttons + [(x + shift, y) for shift in (24, -24, 44, -44)]
        # Read the leading edge of form fields and their results. Start near
        # the previous fixation, then cover the body in both directions.
        lane = width * .18
        _, anchor_y = self.scene_anchor or (x, y)
        lead = [(lane, anchor_y + height * offset) for offset in (0, -.14, .14, -.28, .28, -.42)]
        if goal == self.SEARCH_FIELD:
            prefix_seen = any(region["perceived_affordance"] == "text_field_like"
                              and any(chunk.startswith("Find") for chunk in region["observed_text_chunks"] or ())
                              for region in view["observed_regions"])
            return ([(x + shift, y) for shift in (40, 24, 56)] if prefix_seen else []) + lead
        return inherited + lead

    def next(self, view):
        if self.stage == len(self.stages) or self.stages[self.stage] != self.SEARCH_FIELD:
            return super().next(view)
        if self.query_no_effect:
            return self._action(view, "stop", report_status="confused", summary="Search text had no visible effect.",
                                answer_items=self.answer_items(), evidence=[])
        for field in view["observed_regions"]:
            if field["perceived_affordance"] != "text_field_like" or not field["can_type_if_focused"]:
                continue
            bounds = Box(**field["bounds_css_px"])
            label_seen = any("commander" in chunk.casefold().split() and chunk.casefold() in self.SEARCH_FIELD.casefold()
                             for chunk in field["observed_text_chunks"] or ())
            clicked_at_current_field = self.field_click is not None and bounds.contains(*self.field_click)
            if (field["ref"] == view["focus_ref"] and "focus_ring" in field["visible_cues"]
                    and (label_seen or clicked_at_current_field)):
                return self._action(view, "type_text", text="Marwyn")
            if label_seen and not clicked_at_current_field and field["pointer_permission"] == "click_and_hover":
                x, y = bounds.centre()
                return self._action(view, "pointer", operation="click", perceived_ref=field["ref"],
                                    point_css_px=dict(x=x, y=y))
        return self.search(view, self.SEARCH_FIELD)

    def accept(self, action, receipt):
        if self.stage == len(self.stages) or self.stages[self.stage] != self.SEARCH_FIELD:
            super().accept(action, receipt)
            return
        status = receipt["status"]
        if action["type"] == "pointer" and status in ("applied", "no_effect"):
            point = action["point_css_px"]
            self.field_click = (point["x"], point["y"])
        elif action["type"] == "type_text":
            if status == "applied":
                self.stage += 1
                self.begin_stage("type_text")
            elif status == "no_effect":
                self.query_no_effect = True
            else:
                self.field_click = None


class CsvPolicy(CoverageScan):
    """Find CSV instructions; never activate the template or the file picker."""

    def __init__(self, *, sheet_open=False):
        super().__init__(["Add cards", "Import a list", "Where to export, or start a CSV",
                          "collect instructions"], "", "")
        if sheet_open:
            self.stage = 2
        self.proofs = {}
        self.pending = {}
        self.wheel_no_effect = False
        self.after_wheel = False
        self.found_at_entry = False
        self.stopping = False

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
        if not self.after_wheel and not self.found_at_entry:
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
                        continue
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
        if self.stopping:
            return []  # Current readings are legal at stop; keep the cited memory intact.
        return [p for refs in self.proofs.values() for p in refs] + [
            ref for (key, _), (_, ref) in self.pending.items() if key not in self.proofs]

    def answer_items(self):
        return [dict(question_key=key, value=True if key == "blank_template" else key.replace("_", " "),
                     evidence=refs) for key,refs in self.proofs.items()]

    def next(self, view):
        if self.stage in (2, 3):
            self._read_fragments(view)
            if len(self.proofs) == 3:
                self.stage = len(self.stages)
            elif self.stage == 2 and self.proofs:
                # A printing field or template is already readable here. Inspect
                # the guidance in place before looking for the export disclosure.
                self.found_at_entry = True
                self.stage = 3
                self.begin_stage("read")
        return super().next(view)

    def next_with_context(self, view, context):
        action = self.next(view)
        self.stopping = action["type"] == "stop"
        if self.stopping:
            available = {(item["view_id"], item["ref"]) for item in context}
            available.update((view["view_id"], region["ref"]) for region in view["observed_regions"]
                             if region["observed_text_chunks"])
            answers = [item for item in action["answer_items"]
                       if all((ref["view_id"], ref["ref"]) in available for ref in item["evidence"])]
            if len(answers) != len(action["answer_items"]):
                action.update(answer_items=answers, report_status="confused",
                              summary="Some earlier answer evidence is no longer retained.")
        return action

    def search(self, view, goal):
        w,h = (view["viewport_css_px"][k] for k in ("width", "height"))
        willing_to_scroll = self.scan_steps >= 14 or (
            self.stage == 3 and not self.after_wheel and not self.found_at_entry)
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
            self.pending.clear()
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
    profile = NARROW if mode == "narrow" else BASELINE
    reader = os.environ.pop("PERCEPT_DRAFT_READER", None)
    if reader is not None and (reader not in ("standard", "follow-line", "split-count", "word-following")
                               or task not in ("marwyn", "undo-routes")):
        raise ValueError("Choose a supported draft reader for a Marwyn or Undo routes episode")
    search_case = os.environ.pop("PERCEPT_SEARCH_CASE", None)
    if search_case:
        from .heldback_policy import run_case
        if mode != "reference":
            raise ValueError("Held-back searches require the reference profile")
        result = run_case(LiveBrowser(task), task, search_case, scan_strategy)
        print(json.dumps(dict(operation="finish", scan_strategy=scan_strategy, result=result)), flush=True)
        return
    settings = os.environ.get("PERCEPT_LLM_SETTINGS")
    if settings:
        with ExternalPolicy(UNDO_TASK, json.loads(settings)) as policy:
            result = run(LiveBrowser(task), profile, full_view=mode == "full", policy=policy)
        print(json.dumps(dict(operation="finish", scan_strategy=scan_strategy, result=result)), flush=True)
        return
    browser = LiveBrowser
    if task == "commander-correction":
        from .commander_correction_policy import CommanderCorrectionPolicy, CorrectionBrowser
        browser = CorrectionBrowser
        policy = CommanderCorrectionPolicy()
    elif task == "commander-pending":
        from .commander_pending_policy import CommanderPendingPolicy, PendingBrowser
        browser = PendingBrowser
        policy = CommanderPendingPolicy(os.environ["PERCEPT_PENDING_TARGET"], os.getenv("PERCEPT_PENDING_SELECTION", "named"))
    elif task in CSV_TASKS:
        policy = CsvPolicy(sheet_open=task == "csv-guidance-sheet")
    elif task in ("commander-discovery", "commander-entry", "commander-sheet"):
        policy = CommanderPolicy(sheet_open=task == "commander-sheet")
    else:
        draft_policy = DraftPolicy
        if reader == "follow-line":
            from .draft_line_reader import LineFollowingDraftPolicy
            draft_policy = LineFollowingDraftPolicy
        elif reader == "split-count":
            from .split_count_reader import SplitCountDraftPolicy
            draft_policy = SplitCountDraftPolicy
        elif reader == "word-following":
            from .word_following_reader import WordFollowingDraftPolicy
            draft_policy = WordFollowingDraftPolicy
        policy = draft_policy(["read", "Use this draft", "Undo"], "slots", "", scan_strategy=scan_strategy)
    selected_strategy = policy.scan_strategy
    selected_reader = policy.draft_reader if reader is not None else None
    if "--resume-notices" in sys.argv[4:]:
        from .recovery_policy import ResumeNotices
        policy = ResumeNotices(policy)
    result = run(browser(task), profile, full_view=mode == "full", policy=policy)
    if selected_reader is not None:
        result["draft_reader"] = selected_reader
    print(json.dumps(dict(operation="finish", scan_strategy=selected_strategy, result=result)), flush=True)


if __name__ == "__main__":
    main()
