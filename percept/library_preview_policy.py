"""Identify a deck by its visible title, then read the Preview control beside its row."""

from .core import Box
from .decklab_review_policy import ReviewPolicy, _box, _point, _words


def _adjacent(row, button, tolerance):
    """The control touches the right edge or sits directly below the title row."""
    x, y = button.centre()
    return ((abs(button.x - row.x - row.width) <= tolerance and row.y <= y < row.y + row.height)
            or (abs(button.y - row.y - row.height) <= tolerance and row.x <= x < row.x + row.width))


def _covers_same_region(first, second, grid):
    overlap = first.intersection(second)
    return overlap.width > grid and overlap.height > grid


def _union(first, second):
    x, y = min(first.x, second.x), min(first.y, second.y)
    return Box(x, y, max(first.x + first.width, second.x + second.width) - x,
               max(first.y + first.height, second.y + second.height) - y)


class LibraryPreviewPolicy(ReviewPolicy):
    def __init__(self, steps, title):
        super().__init__(steps)
        self.title = _words(title)
        if len(self.stages) != 1 or self.stages[0].mode != "click" or not self.title:
            raise ValueError("A row search requires a deck title and one Preview action")
        self.action_words = self.stages[0].phrases[0]
        self._forget_row()
        self.first_click_readings = None
        self.trace_step = 0

    def _forget_row(self):
        self.readings = []
        self.row = None
        self.kind = None
        self.span = (0, 0)

    def _preview(self, chunk):
        words = _words(chunk)
        prefix = self.action_words
        suffix = words[len(prefix):]
        return words[:len(prefix)] == prefix and self.title[:len(suffix)] == suffix

    def _read_title(self, view):
        for region in view["observed_regions"]:
            kind = region["perceived_affordance"]
            chunks = region["observed_text_chunks"] or ()
            if kind not in ("button_like", "text_block") or not chunks:
                continue
            # A named Preview can itself expose the deck name. For a compound
            # control, require supporting row content beside the title.
            if (kind == "button_like" and len(chunks) < 2
                    or any(_words(c)[:len(self.action_words)] == self.action_words for c in chunks)):
                continue
            box = _box(region)
            for chunk in chunks:
                words = _words(chunk)
                if len(words) < min(2, len(self.title)):
                    continue
                positions = [i for i in range(len(self.title) - len(words) + 1)
                             if self.title[i:i + len(words)] == words]
                if len(positions) != 1:
                    continue
                start, end = positions[0], positions[0] + len(words)
                if words == self.title:
                    self._forget_row()
                if self.readings:
                    first, last = self.span
                    if (kind != self.kind or not _covers_same_region(self.row, box, view["geometry_grid_css_px"])
                            or start >= last or end <= first or first <= start and end <= last):
                        continue
                    start, end = min(start, first), max(end, last)
                if len(self.readings) >= view["budgets"]["memory_items_remaining"]:
                    continue
                self.row = _union(self.row, box) if self.row else box
                self.kind, self.span = kind, (start, end)
                self.readings.append(dict(view_id=view["view_id"], ref=region["ref"], observed_text=chunk,
                                          look=self.looks, trace_step=self.trace_step))
                if self.span == (0, len(self.title)):
                    return

    def next_with_context(self, view, context):
        self.trace_step += 1
        if self.stage:
            return self.next(view)
        retained = {(item["view_id"], item["ref"], chunk) for item in context for chunk in item["text"]}
        if any((r["view_id"], r["ref"], r["observed_text"]) not in retained for r in self.readings):
            self._forget_row()
        if self.span != (0, len(self.title)):
            self._read_title(view)
        return self.next(view)

    def remember(self):
        return self.readings

    def _right_of_title(self, view):
        """Match an isolated title line with the closest generic Preview at the same height."""
        if self.kind != "text_block":
            return []
        titles = [_box(region) for region in view["observed_regions"]
                  if region["perceived_affordance"] == "text_block"
                  and any(_words(chunk) == self.title for chunk in region["observed_text_chunks"] or ())]
        if titles != [self.row]:
            return []
        title = titles[0]
        grid = view["geometry_grid_css_px"]
        candidates = []
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            label = next((chunk for chunk in region["observed_text_chunks"] or ()
                          if _words(chunk) == self.action_words), None)
            button = _box(region)
            distance = abs(button.centre()[1] - title.centre()[1])
            if label and button.x >= title.x + title.width - grid and distance <= 1.5 * button.height:
                candidates.append((distance, region, label))
        candidates.sort(key=lambda item: item[0])
        if not candidates or len(candidates) > 1 and candidates[1][0] - candidates[0][0] <= grid:
            return []
        _, candidate, label = candidates[0]
        # A button already touching another visible card belongs to that card.
        for region in view["observed_regions"]:
            if (region["perceived_affordance"] == "button_like" and len(region["observed_text_chunks"] or ()) > 1
                    and not _covers_same_region(title, _box(region), grid)
                    and _adjacent(_box(region), _box(candidate), grid)):
                return []
        return [(candidate, label)]

    def _select_click(self, goal, view):
        if self.span != (0, len(self.title)):
            return None
        # A later look can reveal more of the *same* clipped row on the way
        # to its adjacent control. Preserve the already measured portion.
        for region in view["observed_regions"]:
            box = _box(region)
            if (region["perceived_affordance"] == "button_like"
                    and _covers_same_region(self.row, box, view["geometry_grid_css_px"])
                    and not any(_words(c)[:len(self.action_words)] == self.action_words
                                for c in region["observed_text_chunks"] or ())):
                self.row = _union(self.row, box)
        matches = []
        for region in view["observed_regions"]:
            if region["pointer_permission"] != "click_and_hover":
                continue
            label = next((chunk for chunk in region["observed_text_chunks"] or () if self._preview(chunk)), None)
            if label and _adjacent(self.row, _box(region), 2 * view["geometry_grid_css_px"]):
                matches.append((region, label))
        if not matches:
            matches = self._right_of_title(view)
        if len(matches) != 1:
            return None
        region, label = matches[0]
        action = self._action(view, "pointer", operation="click", perceived_ref=region["ref"],
                              point_css_px=_point(_box(region).centre()))
        self.pending = self._record(goal, view, region, label, action)
        self.sightings.append(self.pending)
        return action

    def _look_points(self, view, goal):
        w, h = (view["viewport_css_px"][k] for k in ("width", "height"))
        if self.span == (0, len(self.title)):
            r = self.row
            # Inspect the trailing edge or the next line of the row. Each
            # tentative location requests a paid look before it can be used.
            yield r.x + r.width + .045*w, r.centre()[1]
            yield r.centre()[0], r.y + r.height + .035*h
            yield r.x + r.width, r.centre()[1]
        for region in view["observed_regions"]:
            box = _box(region)
            for chunk in region["observed_text_chunks"] or ():
                words = _words(chunk)
                if not words or len(words) >= len(self.title):
                    continue
                if words == self.title[:len(words)]:
                    yield view["fixation_css_px"]["x"] + .055*w, box.y + min(box.height / 2, .03*h)
                elif words == self.title[-len(words):]:
                    yield view["fixation_css_px"]["x"] - .055*w, box.y + min(box.height / 2, .03*h)
        # Read down successive columns before scrolling. Dense list rows can
        # display the title and the neighbouring action in separate apertures.
        for x in (.18, .48, .78):
            for y in (.10, .25, .40, .55, .70, .85, .95):
                yield w*x, h*y
        yield from super()._look_points(view, goal)

    def accept(self, action, receipt):
        if (action["type"] == "pointer" and receipt["status"] in ("applied", "no_effect")
                and self.first_click_readings is None):
            self.first_click_readings = list(self.readings)
        if (receipt["status"] == "stale" or action["type"] == "scroll" and receipt["status"] == "applied"
                or action["type"] == "pointer" and receipt["status"] != "applied"):
            self._forget_row()
        super().accept(action, receipt)

    def summary(self):
        return dict(super().summary(), title_readings=self.first_click_readings or self.readings)
