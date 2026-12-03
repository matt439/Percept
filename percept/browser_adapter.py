"""Trusted bridge from measured browser scenes to the shared episode projection."""
import json
import sys

from .core import Box, Region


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


class BrowserAdapter:
    """Adapt an application's private capture and ordinary input operations for Episode."""

    word_font_sizes = False

    def __init__(self, exchange_func=exchange):
        self.request = exchange_func
        self.revision = 0
        self.scene = self.request("capture")
        self.viewport = Box(0, 0, self.scene["width"], self.scene["height"])

    def capture(self):
        controls = [(r, Box(**r["bounds"]), [], set()) for r in self.scene["controls"] if not r["disabled"]]
        regions = []
        # The raw capture's text and styles are private. Reconstruct text only from admitted
        # measured word boxes, never from controls' private composed labels or AX.
        for row in self.scene["text"]:
            words = [(w["text"], Box(**w["box"])) for w in row["words"]]
            if not words:
                continue
            sources = tuple((row["source_node"], w["source_index"])
                            if "source_node" in row and "source_index" in w else None
                            for w in row["words"])
            contrast = row.get("resolved_contrast")
            match = next(((pending, starts) for _, box, pending, starts in controls
                          if all(box.fits(b) for _, b in words)), None)
            if match is not None:
                pending, starts = match
                if pending:
                    starts.add(len(pending))
                pending.extend((w, b, row["font_css_px"], source, contrast) for (w, b), source in zip(words, sources))
            else:
                regions.append(Region(f"row-{len(regions)}", union([b for _, b in words]),
                                      tuple(words), font_css_px=row["font_css_px"], contrast=contrast,
                                      word_sources=sources))
        visual_controls = [
            Region(f"control-{i}", box, tuple((w, b) for w, b, _, _, _ in words),
                   button=not control.get("text_entry", False),
                   font_css_px=min((f for _, _, f, _, _ in words), default=16), contrast=None,
                   text_entry=control.get("text_entry", False), focused=control.get("focused", False),
                   word_sources=tuple(source for _, _, _, source, _ in words),
                   word_contrasts=tuple(contrast for _, _, _, _, contrast in words),
                   segment_starts=frozenset(starts),
                   focus_points=tuple((p["x"], p["y"]) for p in control.get("focus_points", ())),
                   word_font_sizes=(tuple(font for _, _, font, _, _ in words) if self.word_font_sizes else ()))
            for i, (control, box, words, starts) in enumerate(controls)
        ]
        return self.revision, tuple(visual_controls + regions)

    def click(self, x, y):
        reply = self.request("click", x=x, y=y)
        stale = reply.get("accepted") is False
        if stale or reply["changed"]:
            self.scene = reply["scene"]
            self.revision += 1
        return "stale" if stale else reply["changed"]

    def scroll(self, x, y, dx, dy):
        reply = self.request("scroll", x=x, y=y, dx=dx, dy=dy)
        stale = reply.get("accepted") is False
        if stale or reply["moved"] or reply["scene"] != self.scene:
            self.scene = reply["scene"]
            self.revision += 1
        return "stale" if stale else reply["moved"]

    def type_text(self, text):
        return self._edit_receipt(self.request("type_text", text=text))

    def _edit_receipt(self, reply):
        if not reply["accepted"] or reply["changed"] or reply["scene"] != self.scene:
            self.scene = reply["scene"]
            self.revision += 1
        if not reply["accepted"]:
            return "stale"
        return "applied" if reply["changed"] else "no_effect"
