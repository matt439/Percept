"""Internal trusted broker process for a coordinate-only DeckLab policy run."""
import json
import re
import sys

from .core import Box, Region
from .demo import BASELINE, NARROW, ScanPolicy, run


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
    def __init__(self):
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

    @staticmethod
    def matches_target(chunk):
        return chunk == "Undo"

    def evaluate(self, report):
        answer = next((item["value"] for item in (report or {}).get("answer_items", [])
                       if item["question_key"] == "slots" and item["evidence"]), None)
        return exchange("evaluate", answer=answer,
                        claimed_complete=bool(report and report["report_status"] == "complete"))


class DraftPolicy(ScanPolicy):
    """Recognize the requested status, including a possible visible line wrap."""
    count = None
    qualifier = None
    combined = False

    def preferred_looks(self, view, goal):
        if goal != "read" or bool(self.count) == bool(self.qualifier):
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
        x, y = (view["fixation_css_px"][k] for k in ("x", "y"))
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        ref = dict(view_id=view["view_id"], ref=region["ref"])
        if x >= .65*w and (match := re.search(r"\b(\d+) open$", label)):
            self.count = (int(match[1]), x, y, ref)
        if x <= .35*w and re.match(r"^slots\b", label):
            self.qualifier = (x, y, ref)
        if self.count and self.qualifier and abs(self.count[2] - self.qualifier[1]) < .12*h:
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

def main():
    mode = sys.argv[1]
    result = run(LiveBrowser(), NARROW if mode == "narrow" else BASELINE, full_view=mode == "full",
                 policy=DraftPolicy(["read", "Use this draft", "Undo"], "slots", ""))
    print(json.dumps(dict(operation="finish", result=result)), flush=True)


if __name__ == "__main__":
    main()
