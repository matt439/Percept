"""Join projected Library readings and admitted points to the deck actually previewed."""
from itertools import product
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import decklab_review as review
from .core import Box, visual_fields
from .decklab_review_policy import PROFILES, _words
from .demo import load_persona


VIEWPORT = Box(0, 0, 1280, 852)
INITIAL = "commander/woodland-council"
TARGET = "casual/safari-fixture"


def _selection(state, rows):
    deck = state["pane_id"]
    route = urlsplit(state["route"].removeprefix("#"))
    if (deck not in rows or state["pane_title"] != rows[deck]["title"]
            or state["pressed_ids"] != [deck] or state["selected_ids"] != [deck]
            or route.path != "/library" or parse_qs(route.query).get("deck") != [deck]):
        raise ValueError("The Library route, selected row, pressed Preview and visible detail pane disagree")
    return deck


def _native_hit(event):
    return (event["trusted"] is True and event["hit_recipient"] is True
            and Box(**event["control_bounds"]).contains(event["client_x"], event["client_y"]))


def _start(trial, layout, title):
    start, control = trial["library_start"], trial["control"]
    rows = {r["id"]: r for r in start["rows"]}
    if (trial["state"] != "qualified" or control["state"] != "confirmed" or control["matches"] != 1
            or start != control["library_start"]
            or start["layout"] != layout or start["target_title"] != title or start["target_id"] != TARGET
            or len(rows) < 2 or len(rows) != len(start["rows"]) or [r["id"] for r in rows.values()
                if r["title"] == title] != [TARGET] or _selection(start["selection"], rows) != INITIAL):
        raise ValueError("The matched Library fixture and independently opened control must share a qualified start")
    for row in rows.values():
        link, button = Box(**row["link_bounds"]), Box(**row["button_bounds"])
        expected = "Preview " + row["title"] if layout == "named" else "Preview"
        if (row["label"] != expected or " ".join(w["text"] for w in row["button_words"]) != expected
                or " ".join(w["text"] for w in row["title_words"]) != row["title"]
                or (layout == "named" and button.y < link.y + link.height - 1)
                or (layout == "original" and button.x < link.x + link.width - 1)):
            raise ValueError("The measured Library labels or placement differ from the declared layout")
    event = control["library_event"]
    if (not control["after"]["met"] or control["before"]["met"]
            or control["target"]["bounds"] != rows[TARGET]["button_bounds"]
            or control["target"]["label"] != rows[TARGET]["label"]
            or not _native_hit(event) or event["click_index"] != 1
            or event["preview_id"] != TARGET or event["row_id"] != TARGET or event["control_label"] != rows[TARGET]["label"]
            or any(event["control_bounds"][key] != rows[TARGET]["button_bounds"][key] for key in ("width", "height"))
            or _selection(control["library_after"], rows) != TARGET):
        raise ValueError("The scripted control did not click the requested Preview and open its detail pane")
    return rows


def _title_chunks(view, row, profile):
    """Identify exposed title words by their real source row and position in this observation."""
    persona, full = PROFILES[profile]
    sensor = load_persona(persona)["enforced_sensor"]
    _, field = visual_fields(VIEWPORT, (view["fixation_css_px"]["x"], view["fixation_css_px"]["y"]),
                             sensor["field"]["aperture"], full)
    link = Box(**row["link_bounds"])
    link_shape = Box(**link.rounded(view["geometry_grid_css_px"], VIEWPORT)).intersection(field)
    words = row["title_words"]
    tokens = tuple(w["text"].casefold() for w in words)
    for region in view["observed_regions"]:
        shape = Box(**region["bounds_css_px"])
        if region["perceived_affordance"] == "button_like" and shape != link_shape:
            continue
        for chunk in region["observed_text_chunks"] or ():
            phrase = tuple(chunk.casefold().split())
            for i in range(len(words) - len(phrase) + 1):
                source = [Box(w["x"], w["y"], w["width"], w["height"]) for w in words[i:i + len(phrase)]]
                if (phrase and tokens[i:i + len(phrase)] == phrase
                        and all(shape.fits(box) and field.fits(box) for box in source)):
                    yield region["ref"], chunk
                    break


def _title_readings(steps, trial, evidence, rows, first_step):
    policy = trial["library_policy"] == "row"
    limit = first_step or len(steps)
    claims = evidence["policy"]["title_readings"] if policy else []
    projected, used, seen = [], [], set()
    frame = rows[TARGET]
    wheels = iter(trial["library_scrolls"])
    last_move = 0
    looks = 0
    for n, step in enumerate(steps[:limit], 1):
        action, view, receipt = step["action"], step["view"], step["receipt"]
        for ref, chunk in _title_chunks(view, frame, trial["condition"]):
            reading = dict(step=n, view_id=view["view_id"], ref=ref, observed_text=chunk, look=looks)
            if chunk not in seen:
                projected.append(reading)
                seen.add(chunk)
            claim = {**reading, "trace_step": n}
            del claim["step"]
            if claim in claims:
                used.append(reading)
        if action["type"] == "scroll" and receipt["status"] in ("applied", "no_effect", "stale"):
            wheel = next(wheels, None)
            if (wheel is None or (wheel["x"], wheel["y"]) != (action["at_css_px"]["x"], action["at_css_px"]["y"])
                    or (wheel["dx"], wheel["dy"]) != (action["delta_x_css_px"], action["delta_y_css_px"])
                    or (receipt["status"] != "stale" and wheel["moved"] != (receipt["status"] == "applied"))):
                raise ValueError("The wheel witness differs from the projected scroll")
            new_frame = next(r for r in wheel["rows"] if r["id"] == TARGET)
            if new_frame["title"] != frame["title"]:
                raise ValueError("The observed deck title changed during the search")
            frame = new_frame
            if wheel["moved"]:
                last_move = n
        if action["type"] == "look" and receipt["status"] == "applied":
            looks += 1
    if policy and len(claims) != len(used):
        raise ValueError("A cited title reading did not come from the requested deck title before the first click")
    # A click can cite its retained title readings. On a miss the terminal
    # memory may have been cleared by a scroll, even after a complete reading.
    readings = used if policy and first_step is not None else projected
    covered = {word for reading in readings for word in _words(reading["observed_text"])}
    complete = set(_words(frame["title"])).issubset(covered)
    if policy and first_step and (not complete or any(r["step"] <= last_move for r in used)):
        raise ValueError("A row click needs complete title evidence from its current scroll position")
    return readings, complete


def _clicks(steps, actual, rows):
    admitted = [(index, step) for index, step in enumerate(steps, 1) if step["action"]["type"] == "pointer"
                and step["action"]["operation"] == "click" and step["receipt"]["status"] in ("applied", "no_effect")]
    if len(actual) != len(admitted):
        raise ValueError("Each admitted point needs exactly one actual Library click witness")
    results = []
    for ordinal, ((n, step), hit) in enumerate(zip(admitted, actual), 1):
        action = step["action"]
        point = action["point_css_px"]
        region = next((r for r in step["view"]["observed_regions"] if r["ref"] == action.get("perceived_ref")), None)
        event = hit["library_event"]
        recipient = event["preview_id"]
        pane = _selection(hit["library_after"], rows)
        if (not region or region["pointer_permission"] != "click_and_hover"
                or not Box(**region["bounds_css_px"]).contains(**point)
                or point != {"x": hit["x"], "y": hit["y"]} or event["click_index"] != ordinal
                or not _native_hit(event) or abs(event["client_x"] - hit["x"]) >= 1
                or abs(event["client_y"] - hit["y"]) >= 1 or event["control_label"] != hit["label"]
                or hit["expected_target"] is not (recipient == TARGET)
                or recipient is not None and (recipient not in rows or recipient != event["row_id"]
                                               or event["control_label"] != rows[recipient]["label"])):
            raise ValueError("The proposed point, admitted click and actual Preview recipient disagree")
        results.append(dict(step=n, ref=action["perceived_ref"], point_css_px=point,
                            recipient=recipient, recipient_title=rows[recipient]["title"] if recipient else None,
                            detail_pane=pane, detail_title=rows[pane]["title"], label=event["control_label"]))
    return results


def _record(root, trial, layout, search, scale, title):
    if (trial["library_layout"] != layout or trial["library_policy"] != search or trial["text_scale"] != scale
            or trial["viewport_width"] != 1280 or trial["viewport_height"] != 852 or trial["theme"] != "light"
            or trial["rendering"] != dict(width=1280, height=852, dpr=2, root_font_px=16 * scale / 100,
                                          horizontal_overflow_px=0)):
        raise ValueError("Unexpected layout, policy, viewport or text scale in the Library trial")
    rows = _start(trial, layout, title)
    path = root / trial["trace"]
    result = review.read_json(path)
    steps = result["trace"]
    if (any(step["view"]["viewport_css_px"] != {"width": 1280, "height": 852}
            or step["view"]["budgets"]["actions_remaining"] != 60 - index for index, step in enumerate(steps))
            or steps[0]["view"]["fixation_css_px"] != {"x": 640, "y": 426}
            or steps[-1]["action"]["type"] != "stop" or steps[-1]["receipt"]["status"] != "applied"
            or trial["policy"] != dict(result["policy"], metrics=result["metrics"], stopped=True)):
        raise ValueError("The Library policy summary, starting conditions or terminal evidence differ from its trace")
    proof = trial["proof"]
    clicks = _clicks(steps, proof["actual_clicks"], rows)
    first = clicks[0] if clicks else None
    readings, complete = _title_readings(steps, trial, result, rows, first["step"] if first else None)
    final_pane = _selection(trial["library_final"], rows)
    success = next((c["step"] for c in clicks if c["recipient"] == c["detail_pane"] == TARGET), None)
    correct = None if first is None else first["recipient"] == first["detail_pane"] == TARGET
    if (final_pane != (clicks[-1]["detail_pane"] if clicks else INITIAL) or proof["before"]["met"]
            or proof["after"]["met"] != (final_pane == TARGET)
            or proof["passed"] != (bool(correct) and final_pane == TARGET)):
        raise ValueError("The independent Library result disagrees with the measured click and detail pane")
    whole_title_step = next((r["step"] for r in readings if _words(r["observed_text"]) == _words(title)), None)
    return dict(layout=layout, search=search, profile=trial["condition"], text_scale=scale, trace=trial["trace"],
                title_basis="policy" if search == "row" and first else "projection",
                title_evidence=readings, title_complete=complete, whole_title_step=whole_title_step,
                first_click=first, clicks=clicks, first_correct=correct, success_step=success,
                eventual_success=success is not None and final_pane == TARGET, final_pane=final_pane,
                final_title=rows[final_pane]["title"],
                outcome="no-click" if first is None else "first-correct" if correct else "wrong-first",
                looks=result["metrics"]["looks"], actions=len(steps), fixtures_qualified=True)


def verified_rows(root, plans):
    """Re-read trusted captures and fresh projected traces for each of the 24 matched trials."""
    root = Path(root).resolve()
    records, starts, logical = [], {}, None
    expected = list(product(("original", "named"), (100, 125), ("label", "row")))
    if set(plans) != {f"{layout}-{scale}-{search}" for layout, scale, search in expected}:
        raise ValueError("Expected both Library policies, layouts and text sizes")
    for layout, scale, search in expected:
        name = f"{layout}-{scale}-{search}"
        plan = plans[name]
        directory = root / "discovery" / name / "attempt-01"
        batch = review._collect(directory, plan, root)
        if (not batch["clean"] or not batch["complete"] or batch["screenshots"]
                or len(batch["trials"]) != len(PROFILES) or {r["condition"] for r in batch["trials"]} != set(PROFILES)):
            raise ValueError(f"{name}: incomplete Library fixtures, controls or cleanup")
        title = plan["scenarios"][0]["library_preview"]["title"]
        for trial in batch["trials"]:
            record = _record(root, trial, layout, search, scale, title)
            start = trial["library_start"]
            if start != starts.setdefault((layout, scale), start):
                raise ValueError(f"{name}: policy or profile changed the starting Library geometry")
            state = (start["selection"], [(r["id"], r["title"]) for r in start["rows"]])
            if logical is not None and state != logical:
                raise ValueError(f"{name}: the starting selection or ordered Library rows changed between conditions")
            logical = state
            records.append(record)
    return records
