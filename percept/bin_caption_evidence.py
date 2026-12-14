"""Qualify caption placements in the long bin and link the decision to the measured path."""
from dataclasses import replace

from .benchmark import save
from .benchmark_report import write_report
from .bin_return import _measure, trial_name
from .bin_return_policy import identified_thumbnail
from .bin_return_seed import LABELS, ORDERS
from .matrix import measured_box
from .step_evidence import _accepted


PLACEMENTS = ("overlay", "below")


def _geometry(summary, placement):
    before, after = summary["original_geometry"], summary["geometry"]
    if (summary["caption_placement"] != placement or len(before["rows"]) != len(LABELS)
            or len(after["rows"]) != len(LABELS)
            or any(before[k] != after[k] for k in ("grid", "start", "maximum"))):
        raise ValueError("Caption placement changed the bin viewport, scroll range or image count")
    for original, placed in zip(before["rows"], after["rows"]):
        if any(original[k] != placed[k] for k in ("id", "caption", "image")):
            raise ValueError("A thumbnail or its identifying name moved independently of the caption")
        image, label, word = (measured_box(original[k]) for k in ("image", "label", "word"))
        new_label, new_word = (measured_box(placed[k]) for k in ("label", "word"))
        if not all((image, label, word, new_label, new_word)) or not (image.fits(label) and label.fits(word)):
            raise ValueError("The original word must lie on its measured image")
        if placement == "overlay":
            if placed != original:
                raise ValueError("The overlaid caption differs from its original position")
        else:
            dy = new_label.y - label.y
            if (replace(label, y=label.y + dy) != new_label or replace(word, y=word.y + dy) != new_word
                    or not 0 <= new_word.y - (image.y + image.height) < new_word.height):
                raise ValueError("The plain caption must move vertically into the strip below its thumbnail")

    controls = summary["treatment"]["caption_controls"]
    harbour = next(r for r in after["rows"] if r["caption"] == "Harbour")
    overlay = placement == "overlay"
    point = controls["input"]
    word, clipped = measured_box(harbour["word"]), measured_box(controls["clipped_word"])
    if (controls["caption"] != "Harbour" or controls["id"] != harbour["id"] or controls["word"] != harbour["word"]
            or controls["recipient"] != ("image" if overlay else "plain")
            or controls["image_id"] != (harbour["id"] if overlay else None)
            or point["trusted"] is not True or (point["x"], point["y"]) != word.centre()
            or point["recipient"] != dict(role="image" if overlay else "other", id=controls["image_id"])
            or point["opened_id"] != controls["image_id"] or not clipped or replace(clipped, y=word.y) != word
            or not clipped.y < after["grid"]["y"] < clipped.y + clipped.height
            or not all(controls[k] is True for k in ("visible", "covered_excluded", "clipped_excluded", "restored"))):
        raise ValueError("Caption hit testing, visibility or the cover and clip controls failed")


def _outside_wheel(step, number, wheel, geometry):
    """Cite a stationary bin with scroll range left in the attempted direction."""
    point = wheel["x"], wheel["y"]
    grid = replace(measured_box(geometry["grid"]), y=wheel["grid_y_before"])
    remaining = geometry["maximum"] - wheel["before"] if wheel["dy"] > 0 else wheel["before"]
    if (step["receipt"]["status"] != "no_effect" or not wheel["dy"] or wheel["dx"] or remaining <= 0
            or wheel["after"] != wheel["before"] or wheel["grid_y_after"] != grid.y or grid.contains(*point)):
        return None
    regions = [r for r in step["view"]["observed_regions"] if measured_box(r["bounds_css_px"]).contains(*point)]
    label = None
    if len(regions) == 1:
        region = regions[0]
        chunks = region["observed_text_chunks"] or ()
        if (region["perceived_affordance"] == "button_like" and region["pointer_permission"] == "click_and_hover"
                and region["geometry_quality"] != "uncertain" and len(chunks) == 1):
            label = chunks[0]
    return dict(step=number, x=point[0], y=point[1], dy=wheel["dy"], offset=wheel["before"],
                remaining=remaining, button_label=label)


def _input_contexts(summary, steps):
    """Reconstruct the grid under every view using only ordinary browser input witnesses."""
    geometry = summary["geometry"]
    offset, grid_y = geometry["start"], geometry["grid"]["y"]
    open_id = None
    clicks, wheels = iter(summary["clicks"]), iter(summary["scrolls"])
    contexts, outside_wheels = [], []
    for number, step in enumerate(steps, 1):
        contexts.append((offset, grid_y) if open_id is None else None)
        action = step["action"]
        if not action or step["receipt"]["status"] not in ("applied", "no_effect"):
            continue
        if action["type"] == "scroll":
            wheel = next(wheels, None)
            if (not wheel or wheel["trusted"] is not True or wheel["before"] != offset
                    or wheel["grid_y_before"] != grid_y or not 0 <= wheel["after"] <= geometry["maximum"]
                    or {k: wheel[k] for k in ("x", "y")} != action["at_css_px"]
                    or (wheel["dx"], wheel["dy"]) != (action["delta_x_css_px"], action["delta_y_css_px"])):
                raise ValueError("The projected wheel input differs from the measured scroll")
            if open_id is None:
                outside = _outside_wheel(step, number, wheel, geometry)
                if outside:
                    outside_wheels.append(outside)
            offset, grid_y = wheel["after"], wheel["grid_y_after"]
        elif action["type"] == "pointer" and action["operation"] == "click":
            event = next(clicks, None)
            if not event or event["offset"] != offset or event["grid_y"] != grid_y:
                raise ValueError("The pointer input has no matching browser scroll state")
            rec = event["recipient"]
            if rec["role"] == "image":
                if open_id is not None or event["native_close"] != summary["treatment"]["native_close"]:
                    raise ValueError("Thumbnail input or native Close differs from the qualified bin")
                row = next(r for r in geometry["rows"] if r["id"] == rec["id"])
                box = _current_box(row["image"], geometry, contexts[-1])
            else:
                if rec["id"] != open_id or open_id is None or rec["role"] not in ("close", "restore"):
                    raise ValueError("Native lightbox input does not identify the opened image")
                box = measured_box(summary["treatment"]["native_" + rec["role"]])
            if not box or not box.contains(event["x"], event["y"]):
                raise ValueError("The witnessed pointer input missed its measured native control")
            open_id, offset, grid_y = event["opened_id"], event["offset_after"], event["grid_y_after"]
    if next(clicks, None) is not None or next(wheels, None) is not None:
        raise ValueError("Browser input has no corresponding projected action")
    return contexts, outside_wheels


def _current_box(bounds, geometry, context):
    offset, grid_y = context
    box = measured_box(bounds)
    return replace(box, y=box.y + geometry["start"] - offset + grid_y - geometry["grid"]["y"])


def _first_caption(steps, after, name, geometry, contexts):
    row = next(r for r in geometry["rows"] if r["caption"] == name)
    for index in range(after, len(steps)):
        context, view = contexts[index], steps[index]["view"]
        if context is None:
            continue
        regions = [r for r in view["observed_regions"] if name in (r["observed_text_chunks"] or ())]
        if not regions:
            continue
        word = _current_box(row["word"], geometry, context)
        grid = replace(measured_box(geometry["grid"]), y=context[1])
        if (len(regions) != 1 or not grid.fits(word) or not measured_box(regions[0]["bounds_css_px"]).fits(word)
                or index <= after or not _accepted(steps[index - 1], "look")):
            raise ValueError(f"The first reading of {name} requires a paid look at its visible bin caption")
        previous = steps[index - 1]
        if (view["view_id"] != previous["receipt"]["new_view_id"]
                or view["fixation_css_px"] != previous["action"]["point_css_px"]
                or view["budgets"]["looks_remaining"] != previous["view"]["budgets"]["looks_remaining"] - 1):
            raise ValueError("Caption acquisition needs the resulting fixation and charged look")
        return index + 1
    return None


def measure(case, summary, steps, *, strategy="viewport-sweep-captions"):
    placement = case["placement"]
    if (case["order"] not in ORDERS or placement not in PLACEMENTS or case["layout"] != "previous"
            or case["strategy"] != strategy or case["profile"] != "reference"
            or not steps or steps[0]["view"]["viewport_css_px"] != {"width": 960, "height": 720}
            or steps[0]["view"]["budgets"]["looks_remaining"] != 40
            or steps[0]["view"]["budgets"]["actions_remaining"] != 60):
        raise ValueError("The long-bin placement needs the frozen return, viewport, sweep and budgets")
    _geometry(summary, placement)
    contexts, outside_wheels = _input_contexts(summary, steps)

    def reading(steps, after, name):
        return _first_caption(steps, after, name, summary["geometry"], contexts)

    result = _measure(case, summary, steps, image_target=identified_thumbnail, read_step=reading)
    clicks, original = result["clicks"], summary["original"]
    if (any(row["prompt"] != LABELS[row["seed"] - 1] for row in original["bin"])
            or [event["pointer_index"] for event in summary["clicks"]] != list(range(1, len(clicks) + 1))):
        raise ValueError("Expected the seeded image names and complete native click sequence")
    restored_ids = [c["identity"] for c in clicks if c["role"] == "restore"]
    final = summary["final_inventory"]
    if (sorted(r["id"] for r in final["active"]) != sorted(restored_ids)
            or final["bin"] != [r for r in original["bin"] if r["id"] not in restored_ids]
            or any(r not in original["bin"] for r in final["active"])):
        raise ValueError("The final inventory disagrees with the images restored by native input")
    harbour = reading(steps, 0, "Harbour")
    inspected = next((c for c in clicks if c["role"] == "image"), None)
    if inspected and inspected["label"] == "Harbour" and (harbour is None or harbour > inspected["step"]):
        raise ValueError("The Harbour inspection lacks its projected caption")
    return dict(result, harbour_read=harbour, outside_wheels=outside_wheels, gallery=[r["prompt"] for r in final["active"]],
                bin=[r["prompt"] for r in final["bin"]], total_looks=sum(_accepted(s, "look") for s in steps))


def placement_decision(trials):
    pairs = {}
    for order in ORDERS:
        left, right = [trials[f"{order}-{p}"] for p in PLACEMENTS]
        a, b = left["looks_after_close"], right["looks_after_close"]
        pairs[order] = dict(overlay_restored=left["recovered"], below_restored=right["recovered"],
                            below_minus_overlay_looks=None if a is None or b is None else b - a)
    adjacent, farther = pairs["fixed"], pairs["farther"]
    for winner, other in (("below", "overlay"), ("overlay", "below")):
        if (farther[winner + "_restored"] and not farther[other + "_restored"]
                and adjacent[winner + "_restored"]):
            return winner, pairs
    return "open", pairs


def _findings(name, result, *, search=None, include_outside_wheels=True):
    case = result["case"]
    condition = f"{'Adjacent' if case['order'] == 'fixed' else 'Farther'} Lighthouse · {case['placement']} caption"
    if search:
        condition += " · " + search
    if case["repeat"]:
        condition += " · unchanged repeat"
    def finding(step, outcome, explanation):
        return dict(condition=condition, trace=[name], step=step, outcome=outcome, explanation=explanation)

    findings = []
    if result["harbour_read"]:
        findings.append(finding(result["harbour_read"], "Read Harbour", "A paid look exposed the Harbour name."))
    for click in result["clicks"]:
        if click["role"] == "image":
            label = click["label"]
            detail = f"The current caption identified the thumbnail. The native lightbox opened {label}."
            outcome = f"Opened {label}"
        elif click["role"] == "close":
            outcome, detail = "Closed the lightbox", f"The bin returned to {result['offsets']['after_close']} CSS pixels."
        else:
            outcome, detail = "Used native Restore", "The native button received the click on the opened image."
        findings.append(finding(click["step"], outcome, detail))
    if result["first_read"]:
        findings.append(finding(result["first_read"], "Read Lighthouse after Close",
                                f"The first post-close reading took {result['looks_after_close']} paid looks."))
    for wheel in result["outside_wheels"] if include_outside_wheels else ():
        where = f" over the visible {wheel['button_label']} button" if wheel["button_label"] else ""
        direction = "down" if wheel["dy"] > 0 else "up"
        detail = (f"The wheel input at ({wheel['x']:g}, {wheel['y']:g}){where} was outside the bin. "
                  f"The bin stayed at {wheel['offset']:g} CSS pixels with {wheel['remaining']:g} more to scroll {direction}.")
        findings.append(finding(wheel["step"], "Wheel input left the bin stationary", detail))
    if result["recovered"]:
        detail = "Only Lighthouse returned to the gallery. All 17 neighbours stayed binned."
    elif result["gallery"]:
        detail = f"The final gallery contained {', '.join(result['gallery'])}. {result['remaining_binned']} images stayed binned."
    elif result["close_step"] and result["first_read"] is None:
        detail = "The search closed the lightbox and ended before it read Lighthouse. All 18 images stayed binned."
    else:
        detail = "The gallery stayed empty. All 18 images remained in the bin."
    findings.append(finding(result["end_step"], f"Finished after {result['total_looks']} paid looks", detail))
    return findings


def summarize(output, measurements, *, write=True):
    trials, traces, starts = {}, {}, {}
    environment = None
    for case, run, summary, steps in measurements:
        name = trial_name(case)
        if name in trials:
            raise ValueError(f"Duplicate long-bin caption condition {name}")
        trials[name], traces[name] = measure(case, summary, steps), steps
        start = (summary["original_geometry"], summary["original"], summary["treatment"]["native_close"],
                 summary["treatment"]["native_restore"], steps[0]["view"]["fixation_css_px"], steps[0]["view"]["budgets"])
        if starts.setdefault(case["order"], start) != start:
            raise ValueError("The original grid, scroll position, native controls, seeds or budgets changed within an order")
        current = run["source"], run["toolchain"], summary["browser_version"], summary["playwright_core_version"]
        if environment is not None and current != environment:
            raise ValueError("The fixture source or measured toolchain changed")
        environment = current
    expected = {f"{order}-{suffix}" for order in ORDERS for suffix in (*PLACEMENTS, "overlay-repeat")}
    if set(trials) != expected:
        raise ValueError("The placement decision needs both orders, both layouts and both unchanged controls")
    for order in ORDERS:
        name, repeat = order + "-overlay", order + "-overlay-repeat"
        if traces[name] != traces[repeat] or any(trials[name][k] != trials[repeat][k] for k in trials[name] if k != "case"):
            raise ValueError("The unchanged placement failed to reproduce its projected trace and outcome")
    choice, pairs = placement_decision(trials)
    if choice == "open":
        advice = "The comparison leaves the placement choice open. No placement gained the farther restoration and kept the adjacent path."
        cited = "farther-below"
    else:
        advice = f"The {choice} caption gains a selective restoration in the farther order and restores Lighthouse in the adjacent order."
        cited = "farther-" + choice
    findings = [dict(condition="Placement across both image orders", outcome=advice, explanation=
                     "Require the Harbour inspection and return, then restoration of only Lighthouse.",
                     trace=[cited], step=trials[cited]["end_step"])]
    for name, result in trials.items():
        findings.extend(_findings(name, result))
    for order, pair in pairs.items():
        delta = pair["below_minus_overlay_looks"]
        if delta is not None:
            below, overlay = trials[f"{order}-below"], trials[f"{order}-overlay"]
            label = "Adjacent" if order == "fixed" else "Farther"
            findings.append(dict(condition=f"{label} Lighthouse · both placements",
                                 outcome="Paid looks from Close to the first Lighthouse reading",
                                 explanation=f"Below-thumbnail names took {below['looks_after_close']} paid looks. "
                                             f"Overlaid names took {overlay['looks_after_close']}.",
                                 trace=[f"{order}-below"], step=below["first_read"]))
    report = dict(scene_qualification=True, policy_checks_passed=True, browser_version=environment[2],
                  choice=choice, decisions=pairs, trials=trials, findings=findings)
    if write:
        component = output / "bin-caption-placement"
        component.mkdir()
        save(component / "projected-traces.json", traces)
        save(component / "report.json", report)
        write_report(output, {component.name: report})
    return report
