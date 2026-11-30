"""Follow the individual projected words of a count on one line."""
import re

from .browser_policy import StatusFragment
from .core import Box
from .draft_line_reader import LineFollowingDraftPolicy


def adjoining(left, right, grid):
    if left is right:  # Two words acquired together in a single chunk.
        return True
    a, b = left.box, right.box
    ax, ay = a.centre()
    bx, by = b.centre()
    return (left.evidence != right.evidence and ax < bx and abs(ay - by) <= grid
            and b.x - (a.x + a.width) <= max(grid, min(a.height, b.height) / 2))


class WordFollowingDraftPolicy(LineFollowingDraftPolicy):
    """Keep one projected reading for each word. Geometry proposes a claim for independent evaluation."""

    draft_reader = "word-following"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.words = {}
        self.word_evidence = []
        self.stopping = False

    def matches_button(self, label, goal):
        return (goal == "Use this draft" and label == "Apply") or super().matches_button(label, goal)

    def read_answer(self, label, view, region):
        inherited = super().read_answer(label, view, region)
        if inherited is not None:
            return inherited
        if (region.get("perceived_affordance") != "text_block"
                or region.get("geometry_quality") == "uncertain"):
            return None

        # Only an exposed end of a chunk can continue into another reading.
        # An unrelated word between two requested words breaks that sequence.
        number = re.search(r"(?:^|\s)([0-9]+)( open)?$", label)
        if number:
            tokens = ["number", "open"] if number[2] else ["number"]
            value = number[1]
        elif label == "open slots" or label.startswith("open slots "):
            tokens, value = ["open", "slots"], "open slots"
        elif label == "slots" or label.startswith("slots "):
            tokens, value = ["slots"], "slots"
        elif label == "open":
            tokens, value = ["open"], "open"
        else:
            return None

        ref = dict(view_id=view["view_id"], ref=region["ref"])
        piece = StatusFragment(value, Box(**region["bounds_css_px"]), ref)
        for token in tokens:
            self.words[token] = piece
        if len(self.words) == 3:
            count, first, last = (self.words[key] for key in ("number", "open", "slots"))
            grid = view["geometry_grid_css_px"]
            if adjoining(count, first, grid) and adjoining(first, last, grid):
                self.word_evidence = []
                for word in (count, first, last):
                    if word.evidence not in self.word_evidence:
                        self.word_evidence.append(word.evidence)
                return int(count.text)
        return None

    def preferred_looks(self, view, goal):
        if goal != "read":
            return super().preferred_looks(view, goal)
        points = []
        # Start from a named qualifier when possible. Use a visible line
        # height to probe the next word, then try the neighbouring positions.
        for known, wanted, direction in (("open", "number", -1), ("open", "slots", 1),
                                         ("slots", "open", -1), ("number", "open", 1)):
            anchor = self.words.get(known)
            if not anchor:
                continue
            neighbor = self.words.get(wanted)
            if neighbor:
                ordered = (neighbor, anchor) if direction < 0 else (anchor, neighbor)
                if adjoining(*ordered, view["geometry_grid_css_px"]):
                    continue
            x, y = anchor.box.centre()
            points.extend((x + direction * multiple * anchor.box.height, y)
                          for multiple in (1.5, 1, 2, .5))
        return points + super().preferred_looks(view, goal)

    def answer_evidence(self):
        return self.word_evidence or super().answer_evidence()

    def remember(self):
        if self.stopping:
            return []  # Current citations already qualify at stop. Preserve older retained refs.
        evidence = super().remember()
        if self.answer is None:
            for piece in self.words.values():
                if piece.evidence not in evidence:
                    evidence.append(piece.evidence)
        return evidence

    def next_with_context(self, view, context):
        # Repeated peripheral readings can evict an old partial from bounded
        # memory. Only combine readings that can still be cited at this step.
        retained = [(item["view_id"], item["ref"]) for item in context]
        if self.answer is None:
            self.words = {key: piece for key, piece in self.words.items()
                          if (piece.evidence["view_id"], piece.evidence["ref"]) in retained}
            for name in ("count", "qualifier"):
                piece = getattr(self, name)
                if piece and (piece.evidence["view_id"], piece.evidence["ref"]) not in retained:
                    setattr(self, name, None)
        action = self.next(view)
        self.stopping = action["type"] == "stop"
        if self.answer and not self.stopping:
            # Another action rotates the refs. If retaining the current words
            # would evict an earlier citation, report the count while all its
            # evidence is still available, before making a temporary edit.
            refs = [(item["view_id"], item["ref"]) for item in self.answer_evidence()]
            current = [ref for ref in refs if ref[0] == view["view_id"]]
            limit = view["budgets"]["memory_items_remaining"]
            kept = (retained + current)[-limit:] if limit else []
            if not all(ref in kept for ref in refs):
                self.stopping = True
                return self._action(view, "stop", report_status="confused", answer_items=self.answer_items(),
                                    evidence=[], summary="Read the count but cannot retain its citations for Apply.")
        return action

    def accept(self, action, receipt):
        if self.answer is None and (receipt["status"] == "stale" or (
                receipt["status"] == "applied" and action["type"] in ("pointer", "scroll", "type_text"))):
            self.words.clear()
        super().accept(action, receipt)
