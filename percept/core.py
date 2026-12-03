"""Trust boundary for Percept's small, screenshot-free visual prototype."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from hashlib import blake2s
import json
import math

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
APPEARANCE = dict(luminance="mid", contrast="unknown", hue="ambiguous", prominence="medium")
NAVIGATION_CHORDS = ("Tab", "Shift+Tab", "Escape")
ACTIVATION_CHORDS = ("Enter", "Space")
INPUT_RECEIPTS = {
    "applied": ("applied", "accepted"),
    "no_effect": ("no_effect", "no_visible_change"),
    "stale": ("stale", "stale_view"),
}
POINTER_RECEIPTS = {
    True: INPUT_RECEIPTS["applied"],
    False: INPUT_RECEIPTS["no_effect"],
    "stale": INPUT_RECEIPTS["stale"],
}


@lru_cache
def validator(name):
    return Draft202012Validator(json.loads((ROOT / "contracts" / f"{name}.schema.json").read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def centre(self):
        return self.x + self.width / 2, self.y + self.height / 2

    def fits(self, other):
        return (self.x <= other.x and self.y <= other.y and
                other.x + other.width <= self.x + self.width and
                other.y + other.height <= self.y + self.height)

    def overlaps(self, other):
        return (self.x < other.x + other.width and other.x < self.x + self.width
                and self.y < other.y + other.height and other.y < self.y + self.height)

    def intersection(self, other):
        x, y = max(self.x, other.x), max(self.y, other.y)
        r, b = min(self.x+self.width, other.x+other.width), min(self.y+self.height, other.y+other.height)
        return Box(x, y, max(0, r-x), max(0, b-y))

    def rounded(self, grid, viewport):
        x = max(0, grid * math.floor(self.x / grid))
        y = max(0, grid * math.floor(self.y / grid))
        right = min(viewport.width, grid * math.ceil((self.x + self.width) / grid))
        bottom = min(viewport.height, grid * math.ceil((self.y + self.height) / grid))
        return dict(x=x, y=y, width=right - x, height=bottom - y)


@dataclass(frozen=True)
class Region:
    key: str                    # adapter-only
    box: Box
    words: tuple                # ordered (visible word, CSS-pixel box) pairs
    button: bool = False
    font_css_px: float = 16
    contrast: float | None = 7
    private_ax_name: str = ""   # never projected
    text_entry: bool = False
    focused: bool = False
    word_sources: tuple = ()    # trusted (text node, token index) per measured word, when available
    focus_points: tuple = ()    # trusted CSS-pixel samples of a visible button outline
    segment_starts: frozenset = frozenset()  # word offsets of separate measured runs inside this control
    word_contrasts: tuple = ()  # per-word ratios for compound browser controls with several painted labels
    word_font_sizes: tuple = ()  # per-word CSS pixel sizes for compound controls

    def continues_chunk(self, index):
        """Keep measured gaps and line breaks when capture rows share a control."""
        if index not in self.segment_starts:
            return True  # Inside one measured segment, or a synthetic region with one label.
        before, after = self.word_sources[index - 1:index + 1]
        if before and after and before[0] == after[0] and after[1] != before[1] + 1:
            return False
        left, right = self.words[index - 1][1], self.words[index][1]
        # Use the extractor's four CSS-pixel line tolerance. A normal inline
        # span can have a different font height and still share a bottom edge.
        same_line = (abs(left.y - right.y) <= 4
                     or abs(left.y + left.height - right.y - right.height) <= 4)
        gap = max(left.x, right.x) - min(left.x + left.width, right.x + right.width)
        # One em admits ordinary visible word spacing across inline elements.
        # Apply this geometry rule irrespective of the private source node.
        return same_line and gap <= self.font_css_px


@dataclass(frozen=True)
class Reading:
    chunks: tuple
    source_words: tuple


def supports_phrase(source_words, phrase):
    """All words must have been cited at consecutive positions in one source and scene."""
    words = {(scene, node, index): text for scene, node, index, text in source_words}
    return bool(phrase) and any(
        text == phrase[0] and all(words.get((scene, node, index + offset)) == word
                                  for offset, word in enumerate(phrase[1:], 1))
        for (scene, node, index), text in words.items())


def word_boxes(label, x, y, font=16):
    """Illustrative synthetic advances, not glyph or clinical measurements."""
    out = []
    for word in label.split():
        w = len(word) * font / 2
        out.append((word, Box(x, y, w, font)))
        x += w + font / 2
    return tuple(out)


def field_box(viewport, fixation, spec):
    """Map a gaze-relative field from viewport fractions to CSS pixels."""
    x, y = fixation
    w, h = viewport.width, viewport.height
    return Box(x + spec["x"] * w, y + spec["y"] * h, spec["width"] * w, spec["height"] * h)


def visual_fields(viewport, fixation, aperture_spec, full_view):
    if full_view:
        return viewport, viewport
    aperture = field_box(viewport, fixation, aperture_spec)
    gx, gy = fixation
    reading_area = Box(gx - viewport.width * .14, gy - viewport.height * .10,
                       viewport.width * .28, viewport.height * .20)
    return aperture, aperture.intersection(reading_area)


class Episode:
    """Project adapter captures and broker bounded input, including opt-in key chords."""
    def __init__(self, adapter, persona, seed=0, *, full_view=False, initial_fixation=None):
        validator("persona").validate(persona)
        self.adapter = adapter
        self.sensor = persona["enforced_sensor"]
        self.memory_limit = persona["memory"]["max_items"]
        self.actions_left = persona["run_budget"]["max_actions"]
        self.looks_left = persona["run_budget"]["max_looks"]
        self.wait_ms_left = persona["run_budget"]["max_wait_total_ms"]
        self.viewport = adapter.viewport
        self.fixation = self.viewport.centre() if initial_fixation is None else tuple(initial_fixation)
        if (len(self.fixation) != 2
                or not all(type(v) in (int, float) and math.isfinite(v) for v in self.fixation)
                or not self.viewport.contains(*self.fixation)):
            raise ValueError("Initial fixation must be a finite point inside the viewport")
        self.full_view = full_view
        self.seed = seed
        self.tick = 0
        self.action_ids = set()
        self.reports = None
        self.answer_proof = {}
        self.answer_word_evidence = {}
        self.receipts = []
        self.private_metrics = {"looks": 0, "errors": 0, "looks_before_target_read": None,
                                "scroll_attempts": 0, "scrolls_applied": 0}
        self._observe_target_reading = getattr(adapter, "observe_target_reading", None)
        self._regions = ()
        self._text = {}
        self._cursor = {}
        self._epoch = None
        self._retained = {}
        self._read_left = 0
        self._sync()
        # Only the labeled full-information engineering control gets a free full view.
        self.view = self._project(acquire=full_view)

    def _sync(self):
        revision, regions = self.adapter.capture()
        if revision != self._epoch:
            self._epoch = revision
            self._text.clear()
            self._cursor.clear()
            self._read_left = 0
        self._regions = tuple(regions)

    def _id(self, prefix, qualifier=""):
        s = f"{self.seed}|{self.tick}|{prefix}|{qualifier}".encode()
        return f"{prefix}-{blake2s(s, digest_size=4).hexdigest()}"

    def _project(self, *, acquire):
        field = self.sensor["field"]
        reading = self.sensor["reading"]
        grid = self.sensor["geometry_grid_css_px"]
        aperture, fovea = visual_fields(self.viewport, self.fixation, field["aperture"], self.full_view)
        masks = [] if self.full_view else [field_box(self.viewport, self.fixation, s) for s in field["occlusion_masks"]]
        visible = lambda b: self.viewport.fits(b) and not any(m.overlaps(b) for m in masks)

        def readable_contrast(ratio):
            return (ratio >= reading["min_contrast_ratio"] if ratio is not None
                    else reading["unknown_contrast_policy"] == "allow_with_uncertainty")

        shapes, cues, permissions = [], [], {}
        self._current_readings = {}
        focus_ref = None
        focused_button = False
        focused_field = False
        available = reading["max_words_per_look"] if acquire else self._read_left
        for region in self._regions:
            box = region.box
            if not self.viewport.overlaps(box) or any(m.overlaps(box) for m in masks):
                continue
            if not aperture.contains(*box.centre()) and not any(aperture.fits(b) for _, b in region.words):
                continue
            if not fovea.contains(*box.centre()) and not any(fovea.fits(b) for _, b in region.words):
                if (field["peripheral_policy"] == "unlabelled_coarse_regions" and
                        len(cues) < field["max_peripheral_regions"]):
                    cues.append(dict(bounds_css_px=vars(Box(**box.rounded(max(16, grid), self.viewport)).intersection(aperture)),
                                     kind="block" if region.button or region.text_entry else "text_mass",
                                     appearance=dict(APPEARANCE), pointer_permission="none"))
                continue
            if len(shapes) >= (32 if self.full_view else field["max_observed_regions"]):
                break
            in_field = [i for i, (_, b) in enumerate(region.words) if fovea.fits(b) and visible(b)]
            contrasts = region.word_contrasts or (region.contrast,) * len(region.words)
            fonts = region.word_font_sizes or (region.font_css_px,) * len(region.words)
            minimum_font = reading["min_font_size_css_px"]
            eligible = in_field if self.full_view else [i for i in in_field
                        if fonts[i] >= minimum_font and readable_contrast(contrasts[i])]
            # The control can offer a look cue while its readable title is outside
            # the fovea. A subordinate glyph cannot make differently sized text illegible.
            if in_field:
                legible = bool(eligible)
            elif self.full_view:
                legible = True
            elif region.word_font_sizes:
                legible = any(font >= minimum_font and readable_contrast(contrast)
                              for font, contrast in zip(fonts, contrasts))
            else:
                legible = region.font_css_px >= minimum_font and readable_contrast(region.contrast)
            old = self._text.get(region.key, set())
            if acquire:
                unread = [i for i in eligible if i not in old]
                if not reading["repeated_looks_may_reveal_more"]:
                    unread = [i for i in unread if i < reading["max_words_per_region"]]
                new = unread[:min(available, reading["max_words_per_region"])]
                available -= len(new)
                old = old | set(new)
                self._text[region.key] = old
            # Never reconstruct a sentence across hidden gaps.
            chunks = []
            source_words = []
            shown_contrasts = []
            prev = -2
            for i in eligible:
                if i not in old:
                    continue
                word = region.words[i][0]
                if len(word) > 160:
                    continue
                if i != prev + 1 or not region.continues_chunk(i) or len(chunks[-1]) + len(word) + 1 > 160:
                    if len(chunks) >= 8:
                        break
                    chunks.append(region.words[i][0])
                else:
                    chunks[-1] += " " + region.words[i][0]
                shown_contrasts.append(contrasts[i])
                if region.word_sources and region.word_sources[i] is not None:
                    node, index = region.word_sources[i]
                    source_words.append((self._epoch, node, index, word))
                prev = i
            ref = self._id("ref", len(shapes))
            if chunks:
                view_id = self._id("view")
                admitted = Reading(tuple(chunks), tuple(source_words))
                self._current_readings[view_id, ref] = admitted
                # A trusted adapter can recognize its target from word provenance.
                # The observer receives only words admitted to this projected region.
                if self._observe_target_reading and self.private_metrics["looks_before_target_read"] is None:
                    evidence = self._observe_target_reading(view_id, ref, admitted.source_words)
                    if evidence:
                        self.private_metrics["target_read_evidence"] = evidence
                        self.private_metrics["looks_before_target_read"] = self.private_metrics["looks"]
            bounds = vars(Box(**box.rounded(grid, self.viewport)).intersection(fovea))
            hit_area = Box(**bounds)
            clickable = region.button or region.text_entry
            if clickable:
                permissions[ref] = hit_area
            # The captured halo surrounds the field; clipping away all of its
            # edges leaves field content without a visible focus cue.
            edge_visible = (fovea.x <= box.x or fovea.y <= box.y
                            or fovea.x + fovea.width >= box.x + box.width
                            or fovea.y + fovea.height >= box.y + box.height)
            outline_visible = any(fovea.contains(x, y) and self.viewport.contains(x, y)
                                  for x, y in region.focus_points)
            # A sampled indicator must actually intersect the fovea, including on
            # fields. Older text-entry adapters capture only an unsampled halo.
            focused = region.focused and (outline_visible or (region.text_entry and not region.focus_points
                                                              and edge_visible))
            if focused:
                focus_ref = ref
                focused_button = region.button
                focused_field = region.text_entry
            affordance = "text_field_like" if region.text_entry else "button_like" if region.button else "text_block"
            # Describe the weakest contrast of the projected text. With no reading,
            # describe the in-field words. Raw ratios and colors stay private.
            ratios = shown_contrasts or [contrasts[i] for i in in_field]
            appearance = dict(APPEARANCE)
            if ratios and None not in ratios:
                weakest = min(ratios)
                appearance["contrast"] = "low" if weakest < 3 else "medium" if weakest < 4.5 else "high"
            shapes.append(dict(ref=ref, bounds_css_px=bounds, geometry_quality="rounded",
                               perceived_affordance=affordance,
                               observed_text_chunks=chunks or None,
                               reading_availability="readable_now" if chunks and len(old.intersection(eligible)) == len(region.words) else
                               ("look_again" if legible else "unavailable"),
                               appearance=appearance, visible_cues=["focus_ring"] if focused else [],
                               pointer_permission="click_and_hover" if clickable else "none",
                               can_type_if_focused=region.text_entry))
            if any(self.adapter.matches_target(chunk) for chunk in chunks) and self.private_metrics["looks_before_target_read"] is None:
                self.private_metrics["looks_before_target_read"] = self.private_metrics["looks"]
        self._admitted = permissions
        self._read_left = available
        key_chords = getattr(self.adapter, "key_chords", ())
        allowed_keys = [key for key in NAVIGATION_CHORDS if key in key_chords]
        if focused_button:
            allowed_keys.extend(key for key in ACTIVATION_CHORDS if key in key_chords)
        if focused_field and "Control+A" in key_chords:
            allowed_keys.append("Control+A")
        result = dict(schema_version="0.1", kind="view", channel="visual", view_id=self._id("view"),
                      viewport_css_px=dict(width=self.viewport.width, height=self.viewport.height),
                      geometry_grid_css_px=grid, fixation_css_px=dict(zip(("x", "y"), self.fixation)),
                      observed_regions=shapes, peripheral_cues=cues, focus_ref=focus_ref, allowed_key_chords=allowed_keys,
                      budgets=dict(actions_remaining=self.actions_left, looks_remaining=self.looks_left,
                                   read_words_remaining=available, memory_items_remaining=self.memory_limit))
        validator("view").validate(result)
        return result

    def retain(self, evidence):
        pair = evidence["view_id"], evidence["ref"]
        if not self.memory_limit or pair[0] != self.view["view_id"]:
            return
        if pair in self._current_readings:
            self._retained.pop(pair, None)
            self._retained[pair] = self._current_readings[pair]
            while len(self._retained) > self.memory_limit:
                del self._retained[next(iter(self._retained))]

    def retained_context(self):
        return [dict(view_id=view_id, ref=ref, text=list(reading.chunks))
                for (view_id, ref), reading in self._retained.items()]

    def apply(self, action):
        """Receipts contain no trusted target labels or exceptions."""
        prior_revision = self._epoch
        # No parser or schema exception is ever handed back as an action receipt.
        if not validator("action").is_valid(action):
            self.private_metrics["errors"] += 1
            original_view = self.view["view_id"]
            invalid = self._id("action", "invalid")
            next_view = None
            if self.actions_left > 0 and self.reports is None:
                self.actions_left -= 1
                self._sync()
                self.tick += 1
                self.view = self._project(acquire=self.full_view and prior_revision != self._epoch)
                next_view = self.view["view_id"]
            receipt = dict(schema_version="0.1", kind="action_result", action_id=invalid,
                           view_id=original_view, status="rejected", feedback_code="invalid_action",
                           new_view_id=next_view, evidence_refs=[])
            validator("action-result").validate(receipt)
            self.receipts.append(receipt)
            return receipt
        a_id, old_view, t = action["action_id"], action["view_id"], action["type"]
        status, feedback = "rejected", "not_available"
        acquire = False
        advance = False
        if self.actions_left == 0 or self.reports is not None:
            feedback = "budget_exhausted"
        else:
            self.actions_left -= 1
            advance = True
            self._sync()
            if old_view != self.view["view_id"] or prior_revision != self._epoch:
                status, feedback = "stale", "stale_view"
            elif a_id in self.action_ids:
                feedback = "invalid_action"
            elif t == "stop":
                submitted = (action["evidence"] +
                             [ref for item in action["answer_items"] for ref in item["evidence"]])
                legal = self._retained | self._current_readings
                if any((ref["view_id"], ref["ref"]) not in legal for ref in submitted):
                    feedback = "invalid_action"
                else:
                    self.reports = action
                    for item in action["answer_items"]:
                        readings = [legal[ref["view_id"], ref["ref"]] for ref in item["evidence"]]
                        key = item["question_key"]
                        self.answer_proof[key] = tuple(chunk for reading in readings for chunk in reading.chunks)
                        words = tuple(word for reading in readings for word in reading.source_words)
                        if words:
                            self.answer_word_evidence[key] = words
                    status, feedback = "applied", "accepted"
                    advance = False  # Accepted stop has no subsequent observation.
            elif t in ("look", "pointer"):
                p = action["point_css_px"]
                x, y = p["x"], p["y"]
                if not all(math.isfinite(v) for v in (x, y)) or not self.viewport.contains(x, y):
                    feedback = "invalid_action"
                elif t == "look":
                    gaze = self.sensor["gaze"]
                    if self.looks_left == 0:
                        feedback = "budget_exhausted"
                    elif gaze["min_dwell_ms"] <= action["dwell_ms"] <= gaze["max_dwell_ms"]:
                        self.looks_left -= 1
                        self.private_metrics["looks"] += 1
                        self.fixation = x, y
                        acquire = True
                        status, feedback = "applied", "accepted"
                elif action["operation"] == "click":
                    ref = action.get("perceived_ref")
                    boxes = self._admitted.values() if ref is None else [self._admitted[ref]] if ref in self._admitted else []
                    if any(b.contains(x, y) for b in boxes):
                        status, feedback = POINTER_RECEIPTS[self.adapter.click(x, y)]
                        self._sync()
            elif t == "scroll":
                p = action["at_css_px"]
                x, y = p["x"], p["y"]
                dx, dy = action["delta_x_css_px"], action["delta_y_css_px"]
                if (not all(math.isfinite(v) for v in (x, y, dx, dy))
                        or not self.viewport.contains(x, y) or not (dx or dy)):
                    feedback = "invalid_action"
                elif (scroll := getattr(self.adapter, "scroll", None)) is not None and any(
                        Box(**r["bounds_css_px"]).contains(x, y) for r in self.view["observed_regions"]):
                    self.private_metrics["scroll_attempts"] += 1
                    status, feedback = POINTER_RECEIPTS[scroll(x, y, dx, dy)]
                    if status == "applied":
                        self.private_metrics["scrolls_applied"] += 1
                    # Even a non-scrolling wheel can move the pointer and change the scene.
                    self._sync()
            elif t == "key":
                if action["chord"] in self.view["allowed_key_chords"]:
                    status, feedback = INPUT_RECEIPTS[self.adapter.press_key(action["chord"])]
                    self._sync()
            elif t == "type_text":
                focus = self.view["focus_ref"]
                field = next((r for r in self.view["observed_regions"] if r["ref"] == focus), None)
                text = action["text"]
                if not 1 <= len(text) <= 64 or not text.isprintable():
                    feedback = "invalid_action"
                elif (field and field["can_type_if_focused"] and "focus_ring" in field["visible_cues"]
                      and (type_text := getattr(self.adapter, "type_text", None)) is not None):
                    outcome = type_text(text)
                    status, feedback = INPUT_RECEIPTS[outcome]
                    self._sync()
            elif t == "wait":
                if action["duration_ms"] > self.wait_ms_left:
                    feedback = "budget_exhausted"
                else:
                    self.wait_ms_left -= action["duration_ms"]
                    # A fixture may deliver scheduled changes on a deterministic clock.
                    # A wait never charges a look or acquires new constrained text.
                    wait = getattr(self.adapter, "wait", None)
                    if wait is not None:
                        wait(action["duration_ms"])
                        self._sync()
                    changed = prior_revision != self._epoch
                    status, feedback = INPUT_RECEIPTS["applied" if changed else "no_effect"]
            self.action_ids.add(a_id)
        if status in ("rejected", "stale"):
            self.private_metrics["errors"] += 1
        if advance:
            self.tick += 1
            self.view = self._project(acquire=acquire or (self.full_view and prior_revision != self._epoch))
        receipt = dict(schema_version="0.1", kind="action_result", action_id=a_id, view_id=old_view,
                       status=status, feedback_code=feedback,
                       new_view_id=self.view["view_id"] if advance else None, evidence_refs=[])
        validator("action-result").validate(receipt)
        self.receipts.append(receipt)
        return receipt
