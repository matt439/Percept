"""Verify the target and effect of actual wheel input while recovering an image from the bin."""
from dataclasses import replace

from .benchmark import save
from .benchmark_report import write_report
from .bin_caption_evidence import PLACEMENTS, _current_box, _findings, measure as caption_measure
from .bin_return import trial_name
from .bin_return_policy import identified_thumbnail
from .bin_return_seed import ORDERS
from .matrix import measured_box
from .step_evidence import _accepted


SWEEP = "viewport-sweep-captions"
IDENTIFIED = "identified-thumbnail-wheel"
REACQUIRE = "reacquire-thumbnail-wheel"
SECOND_COLUMN = "second-column-wheel"
SEARCH_NAMES = {
    SWEEP: "Viewport sweep",
    IDENTIFIED: "Identified-thumbnail wheel",
    REACQUIRE: "Tile-reacquiring wheel",
    SECOND_COLUMN: "Second-column wheel",
}
COMPARISON_STRATEGIES = {
    "wheel-targets": (SWEEP, IDENTIFIED),
    "wheel-reacquisition": (IDENTIFIED, REACQUIRE),
    "wheel-second-column": (REACQUIRE, SECOND_COLUMN),
}


def _native_wheel(wheel):
    bounds = measured_box(wheel["target_bounds"])
    point = wheel["x"], wheel["y"]
    if (wheel["trusted"] is not True or not bounds or not bounds.contains(*point)
            or abs(wheel["client_x"] - point[0]) >= 1 or abs(wheel["client_y"] - point[1]) >= 1):
        raise ValueError("The native wheel recipient must contain the admitted input at its measured point")
    return bounds


def _paid_acquisition(steps, index, label):
    # A view may retain text from the preceding look. Follow the uninterrupted
    # reading back to its acquisition rather than requiring the wheel itself to charge.
    while index > 0:
        previous, current = steps[index - 1], steps[index]["view"]
        if (not any(label in (r["observed_text_chunks"] or ()) for r in previous["view"]["observed_regions"])
                or previous["action"] and previous["action"]["type"] in ("pointer", "scroll")):
            if (_accepted(previous, "look") and previous["receipt"]["new_view_id"] == current["view_id"]
                    and previous["action"]["point_css_px"] == current["fixation_css_px"]
                    and current["budgets"]["looks_remaining"] == previous["view"]["budgets"]["looks_remaining"] - 1):
                return index
            break
        index -= 1
    raise ValueError("A current wheel-target name needs an unbroken reading from a charged look")


def _wheel_record(steps, index, wheel, geometry, *, identified):
    step = steps[index]
    action, view = step["action"], step["view"]
    point = wheel["x"], wheel["y"]
    if (action["type"] != "scroll" or action["at_css_px"] != dict(zip(("x", "y"), point))
            or (action["delta_x_css_px"], action["delta_y_css_px"]) != (wheel["dx"], wheel["dy"])
            or not 0 <= wheel["before"] <= geometry["maximum"] or not 0 <= wheel["after"] <= geometry["maximum"]
            or (step["receipt"]["status"] == "no_effect" and wheel["before"] != wheel["after"])):
        raise ValueError("The projected scroll differs from the native wheel or the measured bin movement")
    bounds = _native_wheel(wheel)
    recipient = wheel["recipient"]
    role, identity = recipient["role"], recipient["id"]
    if identified and role != "image":
        raise ValueError("The identified-thumbnail wheel must land on the native image")
    label = acquisition = target_ref = None
    if role == "image":
        row = next((r for r in geometry["rows"] if r["id"] == identity), None)
        context = wheel["before"], wheel["grid_y_before"]
        grid = replace(measured_box(geometry["grid"]), y=context[1])
        if (row is None or bounds != _current_box(row["image"], geometry, context) or not grid.contains(*point)):
            raise ValueError("The wheel recipient or its bounds differ from the seeded thumbnail at that offset")
        name = row["caption"]
        target = identified_thumbnail(view, name)
        word = _current_box(row["word"], geometry, context)
        if (target and measured_box(target["bounds_css_px"]).contains(*point) and grid.fits(word)
                and any(r["observed_text_chunks"] == [name] and measured_box(r["bounds_css_px"]).fits(word)
                        for r in view["observed_regions"])):
            label, target_ref = name, target["ref"]
            acquisition = _paid_acquisition(steps, index, name)
        elif identified:
            raise ValueError("The native wheel must land on the thumbnail identified by a current projected caption")
    elif role == "button":
        regions = [r for r in view["observed_regions"] if measured_box(r["bounds_css_px"]).contains(*point)]
        if len(regions) == 1:
            region = regions[0]
            words = region["observed_text_chunks"] or ()
            if (region["perceived_affordance"] == "button_like" and region["pointer_permission"] == "click_and_hover"
                    and region["geometry_quality"] != "uncertain" and len(words) == 1):
                label, target_ref = words[0], region["ref"]
    elif role != "other" or identity is not None:
        raise ValueError("Unknown native wheel recipient")
    return dict(step=index + 1, target_label=label, target_ref=target_ref, native_role=role, native_id=identity,
                acquisition_step=acquisition, x=point[0], y=point[1], dy=wheel["dy"],
                before=wheel["before"], after=wheel["after"], maximum=geometry["maximum"])


def _wheel_control(summary):
    geometry = summary["geometry"]
    probe = summary["treatment"]["wheel_control"]
    wheel, revealed = probe["thumbnail"], probe["newly_visible"]
    before = geometry["start"], geometry["grid"]["y"]
    after = wheel["after"], wheel["grid_y_after"]
    harbour = next(r for r in geometry["rows"] if r["caption"] == "Harbour")
    row = next((r for r in geometry["rows"] if r["id"] == revealed["id"]), None)
    grid = measured_box(geometry["grid"])
    if (wheel["recipient"] != dict(role="image", id=harbour["id"]) or _native_wheel(wheel) != measured_box(harbour["image"])
            or not grid.contains(wheel["x"], wheel["y"]) or (wheel["dx"], wheel["dy"]) != (0, 288)
            or (wheel["before"], wheel["grid_y_before"]) != before or not before[0] < after[0] <= geometry["maximum"]
            or probe["returned_offset"] != before[0] or row is None or row["caption"] != revealed["caption"]
            or measured_box(row["word"]).y < grid.y + grid.height
            or _current_box(row["word"], geometry, after) != measured_box(revealed["word"])
            or not replace(grid, y=after[1]).fits(measured_box(revealed["word"]))):
        raise ValueError("The positive wheel control must bring a new bin caption into view and reset the origin")


def _measure(case, summary, steps):
    strategy = case["strategy"]
    if strategy not in SEARCH_NAMES:
        raise ValueError("Unexpected wheel strategy")
    result = caption_measure(case, summary, steps, strategy=strategy)
    _wheel_control(summary)
    scroll_indices = [i for i, step in enumerate(steps) if step["action"] and step["action"]["type"] == "scroll"
                      and step["receipt"]["status"] in ("applied", "no_effect")]
    records = [_wheel_record(steps, i, wheel, summary["geometry"], identified=strategy != SWEEP)
               for i, wheel in zip(scroll_indices, summary["scrolls"], strict=True)]
    return dict(result, wheels=records, looks_left=steps[-1]["view"]["budgets"]["looks_remaining"])


def wheel_decision(baseline_adjacent, candidate_adjacent, baseline_farther, candidate_farther):
    return baseline_adjacent and candidate_adjacent and not baseline_farther and candidate_farther


def _prefix(sweep, candidate):
    common = next((i for i, (a, b) in enumerate(zip(sweep, candidate)) if a != b), min(len(sweep), len(candidate)))
    first_wheel = next((i for i, step in enumerate(sweep, 1) if step["action"] and step["action"]["type"] == "scroll"), None)
    identical = common == len(sweep) == len(candidate)
    if not identical and (common == min(len(sweep), len(candidate))
                          or sweep[common]["view"] != candidate[common]["view"]
                          or sweep[common]["action"] == candidate[common]["action"]):
        raise ValueError("The searches diverged without choosing different actions in the same projected view")
    return dict(matching_steps=common, identical_trace=identical,
                first_different_step=None if identical else common + 1, sweep_first_wheel=first_wheel)


def _wheel_findings(name, result, steps=None):
    strategy = result["case"]["strategy"]
    search = SEARCH_NAMES[strategy]
    findings = _findings(name, result, search=search, include_outside_wheels=False)
    condition = findings[0]["condition"]
    for event in result["wheels"]:
        target = event["target_label"] or "unidentified region"
        if event["acquisition_step"] is not None:
            findings.append(dict(condition=condition, outcome=f"Look to read {target} for the wheel",
                                 explanation="This paid look supplied the current thumbnail name.",
                                 trace=[name], step=event["acquisition_step"]))
            if (strategy in (REACQUIRE, SECOND_COLUMN) and steps is not None and event["acquisition_step"] < event["step"] - 1):
                preceding = steps[event["step"] - 2]
                current_view = steps[event["step"] - 1]["view"]
                if (_accepted(preceding, "look")
                        and preceding["receipt"]["new_view_id"] == current_view["view_id"]
                        and preceding["action"]["point_css_px"] == current_view["fixation_css_px"]
                        and current_view["budgets"]["looks_remaining"] == preceding["view"]["budgets"]["looks_remaining"] - 1):
                    findings.append(dict(condition=condition, outcome=f"Look to frame {target} for the wheel",
                                         explanation="This paid look reacquired the thumbnail's demonstrated shape.",
                                         trace=[name], step=event["step"] - 1))
        detail = (f"The native wheel at ({event['x']:g}, {event['y']:g}) reached a {event['native_role']}. "
                  f"The bin offset was {event['before']:g} before input and {event['after']:g} afterward, "
                  f"with a maximum of {event['maximum']:g} CSS pixels.")
        findings.append(dict(condition=condition, outcome=f"Wheel over {target}", explanation=detail,
                             trace=[name], step=event["step"]))
    if not result["recovered"]:
        findings.append(dict(condition=condition, outcome="Search stopped", trace=[name], step=result["end_step"],
                             explanation=f"The terminal view had {result['looks_left']} looks left. "
                                         f"The bin contained {result['remaining_binned']} images."))
    return findings


def summarize(output, measurements, *, comparison="wheel-targets", write=True):
    from .bin_caption_placement import cases

    if comparison not in COMPARISON_STRATEGIES:
        raise ValueError(f"Unknown wheel comparison {comparison!r}")
    baseline_strategy, candidate_strategy = COMPARISON_STRATEGIES[comparison]
    expected = {trial_name(c): c for c in cases(comparison)}
    trials, traces, starts = {}, {}, {}
    environment = None
    for case, run, summary, steps in measurements:
        name = trial_name(case)
        if expected.get(name) != case or name in trials:
            raise ValueError("Unexpected or duplicate bin wheel comparison")
        trials[name], traces[name] = _measure(case, summary, steps), steps
        key = case["order"], case["placement"]
        start = (summary["original_geometry"], summary["geometry"], summary["original"], summary["treatment"], steps[0]["view"])
        if starts.setdefault(key, start) != start:
            raise ValueError("The two wheel searches need the same qualified layout, input controls and initial view")
        current = run["source"], run["toolchain"], summary["browser_version"], summary["playwright_core_version"]
        if environment is not None and environment != current:
            raise ValueError("Wheel comparisons need identical application sources and toolchains")
        environment = current
    if trials.keys() != expected.keys():
        raise ValueError("The wheel decision needs both placements, orders, strategies and unchanged repeats")
    decisions, overviews = {}, []
    for placement in PLACEMENTS:
        farther = f"farther-{placement}-{candidate_strategy}"
        repeated = farther + "-repeat"
        if traces[farther] != traces[repeated] or any(
                trials[farther][k] != trials[repeated][k] for k in trials[farther] if k != "case"):
            raise ValueError("The repeated candidate wheel search must reproduce its full trace and verdict")
        paths = {}
        for order in ORDERS:
            old_name = f"{order}-{placement}-{baseline_strategy}"
            new_name = f"{order}-{placement}-{candidate_strategy}"
            old, new = trials[old_name], trials[new_name]
            prefix = _prefix(traces[old_name], traces[new_name])
            a, b = old["looks_after_close"], new["looks_after_close"]
            if comparison == "wheel-targets":
                paths[order] = dict(sweep_restored=old["recovered"], identified_restored=new["recovered"],
                                    looks_difference=None if a is None or b is None else b - a, **prefix)
            else:
                if order == "farther":
                    if (not old["wheels"] or prefix["matching_steps"] < old["wheels"][0]["step"]
                            or not new["wheels"] or new["wheels"][0] != old["wheels"][0]):
                        raise ValueError("The post-scroll comparison must keep the first verified wheel fixed")
                paths[order] = dict(baseline_restored=old["recovered"], candidate_restored=new["recovered"],
                                    looks_difference=None if a is None or b is None else b - a,
                                    matching_steps=prefix["matching_steps"],
                                    identical_trace=prefix["identical_trace"],
                                    first_different_step=prefix["first_different_step"],
                                    baseline_first_wheel=prefix["sweep_first_wheel"])
            diverged = prefix["first_different_step"]
            if diverged is None:
                outcome = "The two searches reproduced the same path"
                detail = f"All {prefix['matching_steps']} projected steps matched."
            else:
                outcome = "First different action in the same view"
                detail = f"The searches matched for {prefix['matching_steps']} steps. "
                wheel_step = prefix["sweep_first_wheel"]
                baseline_label = {
                    "wheel-targets": "The viewport sweep",
                    "wheel-reacquisition": "The identified-thumbnail wheel",
                    "wheel-second-column": "The tile-reacquiring wheel",
                }[comparison]
                detail += (f"{baseline_label} first wheeled at step {wheel_step}." if wheel_step is not None
                           else f"{baseline_label} did not wheel.")
            overviews.append(dict(condition=f"{'Adjacent' if order == 'fixed' else 'Farther'} Lighthouse · {placement} captions",
                                  outcome=outcome, explanation=detail, trace=[new_name], step=diverged or new["end_step"]))
        adjacent, distant = paths["fixed"], paths["farther"]
        if comparison == "wheel-targets":
            gain = wheel_decision(adjacent["sweep_restored"], adjacent["identified_restored"],
                                  distant["sweep_restored"], distant["identified_restored"])
            demonstrated = gain and any(w["after"] != w["before"] for w in trials[farther]["wheels"])
            decisions[placement] = dict(gained_farther_and_preserved_adjacent=demonstrated, orders=paths)
            advice = ("Use the identified-thumbnail wheel for this layout." if demonstrated else
                      "The identified-thumbnail wheel did not demonstrate both the farther gain and adjacent preservation.")
        elif comparison == "wheel-reacquisition":
            gain = wheel_decision(adjacent["baseline_restored"], adjacent["candidate_restored"],
                                  distant["baseline_restored"], distant["candidate_restored"])
            base_farther = trials[f"farther-{placement}-{baseline_strategy}"]
            cand_farther = trials[farther]
            second_wheel = (len(cand_farther["wheels"]) >= 2
                            and cand_farther["wheels"][1]["after"] > cand_farther["wheels"][1]["before"])
            demonstrated = gain and second_wheel
            decisions[placement] = dict(
                gained_farther_and_preserved_adjacent=demonstrated,
                identified_second_wheel=second_wheel,
                farther_wheel_counts=[len(base_farther["wheels"]), len(cand_farther["wheels"])],
                farther_final_offsets=[base_farther["wheels"][-1]["after"], cand_farther["wheels"][-1]["after"]],
                orders=paths,
            )
            if demonstrated:
                advice = "Use the tile-reacquiring wheel for this layout."
            elif second_wheel:
                advice = "Identified a second wheel target and moved the bin farther, but did not restore the farther image."
            else:
                advice = "The tile-reacquiring wheel did not identify a second wheel target or restore the farther image."
        else:
            gain = wheel_decision(adjacent["baseline_restored"], adjacent["candidate_restored"],
                                  distant["baseline_restored"], distant["candidate_restored"])
            base_farther = trials[f"farther-{placement}-{baseline_strategy}"]
            cand_farther = trials[farther]
            lighthouse_click = next((c for c in cand_farther["clicks"]
                                     if c["role"] == "image" and c["label"] == "Lighthouse"), None)
            opened_farther = lighthouse_click is not None and cand_farther["first_read"] is not None
            looks_at_open = (traces[farther][lighthouse_click["step"] - 1]["view"]["budgets"]["looks_remaining"]
                             if lighthouse_click is not None else None)
            demonstrated = gain and any(w["after"] != w["before"] for w in cand_farther["wheels"])
            decisions[placement] = dict(
                gained_farther_and_preserved_adjacent=demonstrated,
                opened_farther_lighthouse=opened_farther,
                farther_lighthouse_read_step=cand_farther["first_read"],
                farther_lighthouse_looks_after_close=cand_farther["looks_after_close"],
                farther_lighthouse_open_step=lighthouse_click["step"] if lighthouse_click is not None else None,
                farther_looks_left_at_lighthouse_open=looks_at_open,
                farther_wheel_counts=[len(base_farther["wheels"]), len(cand_farther["wheels"])],
                farther_final_offsets=[base_farther["wheels"][-1]["after"], cand_farther["wheels"][-1]["after"]],
                orders=paths,
            )
            if demonstrated:
                advice = "Use the second-column wheel for this layout."
            elif opened_farther:
                advice = "Read and opened the farther Lighthouse, but ran out of looks before native Restore."
            else:
                advice = "The second-column wheel did not read or restore the farther image."
        overviews.append(dict(condition=f"{placement.capitalize()} captions · both orders", outcome=advice,
                              explanation="Each successful path inspected Harbour and restored only Lighthouse.",
                              trace=[farther], step=trials[farther]["end_step"]))
    findings = overviews + [f for name, result in trials.items() for f in _wheel_findings(name, result, traces[name])]
    report = dict(scene_qualification=True, policy_checks_passed=True, browser_version=environment[2],
                  decisions=decisions, trials=trials, findings=findings)
    if write:
        component_names = {
            "wheel-targets": "bin-wheel",
            "wheel-reacquisition": "bin-wheel-reacquisition",
            "wheel-second-column": "bin-wheel-second-column",
        }
        component = output / component_names[comparison]
        component.mkdir()
        save(component / "projected-traces.json", traces)
        save(component / "report.json", report)
        write_report(output, {component.name: report})
    return report
