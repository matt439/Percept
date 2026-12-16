from copy import deepcopy
import unittest

from percept.bin_wheel_evidence import _prefix, _wheel_control, _wheel_record, wheel_decision


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def step(number, kind, regions, fixation, point, looks):
    view_id, action_id = f"v{number}", f"a{number}"
    view = dict(view_id=view_id, fixation_css_px=fixation, observed_regions=regions,
                geometry_grid_css_px=4, budgets=dict(looks_remaining=looks))
    action = dict(type=kind, view_id=view_id, action_id=action_id)
    if kind == "look":
        action.update(point_css_px=point, dwell_ms=250)
    else:
        action.update(at_css_px=point, delta_x_css_px=0, delta_y_css_px=144)
    receipt = dict(view_id=view_id, action_id=action_id, new_view_id=f"v{number + 1}", status="applied")
    return dict(view=view, action=action, receipt=receipt)


def wheel_path(placement="overlay", *, reacquired=False):
    image = box(160, 100, 120, 80)
    word = box(190, 132 if placement == "overlay" else 183, 60, 16)
    geometry = dict(rows=[dict(id=1, caption="Meadow", image=image, word=word)],
                    grid=box(100, 10, 400, 400), start=100, maximum=1000)
    centre, away = dict(x=220, y=140), dict(x=495, y=60)
    name_point = dict(x=220, y=word["y"] + 8)
    wheel = dict(trusted=True, x=centre["x"], y=centre["y"],
                 client_x=centre["x"], client_y=centre["y"], dx=0, dy=144,
                 before=100, after=244, grid_y_before=10, grid_y_after=10,
                 recipient=dict(role="image", id=1), target_bounds=image.copy())

    def regions(view_number):
        overlay = placement == "overlay"
        image_region = dict(ref=f"thumbnail-{view_number}", bounds_css_px=image.copy(), geometry_quality="rounded",
                            perceived_affordance="button_like", pointer_permission="click_and_hover",
                            observed_text_chunks=["Meadow"] if overlay else None)
        if overlay:
            return [image_region]
        return [image_region, dict(ref=f"name-{view_number}", bounds_css_px=word.copy(),
                                   geometry_quality="rounded", perceived_affordance="text_block",
                                   pointer_permission="none", observed_text_chunks=["Meadow"])]

    steps = [step(1, "look", [], away, name_point, 40)]
    if reacquired:
        steps.extend((step(2, "look", regions(2), name_point, away, 39),
                      step(3, "look", [], away, name_point, 38)))
    number = len(steps) + 1
    steps.append(step(number, "scroll", regions(number), name_point, centre, 41 - number))
    return steps, wheel, geometry


class BinWheelEvidenceTests(unittest.TestCase):
    def test_wheel_at_identified_image_cites_the_latest_paid_acquisition(self):
        for placement in ("overlay", "below"):
            for reacquired in (False, True):
                with self.subTest(placement=placement, reacquired=reacquired):
                    steps, wheel, geometry = wheel_path(placement, reacquired=reacquired)
                    evidence = _wheel_record(steps, len(steps) - 1, wheel, geometry, identified=True)
                    self.assertEqual(evidence["target_label"], "Meadow")
                    self.assertEqual(evidence["acquisition_step"], len(steps) - 1)
                    self.assertEqual(evidence["step"], len(steps))
                    self.assertEqual((evidence["before"], evidence["after"]), (100, 244))

    def test_wheel_needs_current_name_native_identity_and_measured_image(self):
        for corrupt in ("current label", "recipient", "native bounds", "paid look", "word location", "event point"):
            with self.subTest(corrupt=corrupt):
                steps, wheel, geometry = wheel_path(reacquired=True)
                if corrupt == "current label":
                    steps[-1]["view"]["observed_regions"][0]["observed_text_chunks"] = []
                elif corrupt == "recipient":
                    wheel["recipient"]["id"] = 2
                elif corrupt == "native bounds":
                    wheel["target_bounds"]["x"] += 14
                elif corrupt == "paid look":
                    steps[-1]["view"]["budgets"]["looks_remaining"] += 1
                elif corrupt == "word location":
                    geometry["rows"][0]["word"]["x"] = 350
                else:
                    wheel["client_x"] += 40
                with self.assertRaises(ValueError):
                    _wheel_record(steps, len(steps) - 1, wheel, geometry, identified=True)

    def test_current_thumbnail_geometry_tracks_the_measured_bin_offset(self):
        steps, wheel, geometry = wheel_path("below")
        for key in ("image", "word"):
            geometry["rows"][0][key]["y"] += 144
        wheel.update(before=244, after=388)
        evidence = _wheel_record(steps, 1, wheel, geometry, identified=True)
        self.assertEqual((evidence["target_label"], evidence["before"], evidence["after"]), ("Meadow", 244, 388))
        wheel["before"] = 100
        with self.assertRaises(ValueError):
            _wheel_record(steps, 1, wheel, geometry, identified=True)

    def test_baseline_button_wheel_reports_stationary_offset(self):
        steps, wheel, geometry = wheel_path()
        bounds = box(10, 100, 60, 40)
        point = dict(x=40, y=120)
        wheel.update(**point, client_x=point["x"], client_y=point["y"],
                     after=wheel["before"], recipient=dict(role="button", id="btn-generate"),
                     target_bounds=bounds)
        button = steps[-1]["view"]["observed_regions"][0]
        button.update(bounds_css_px=bounds, observed_text_chunks=["Generate"])
        steps[-1]["action"]["at_css_px"] = point
        steps[-1]["receipt"]["status"] = "no_effect"
        evidence = _wheel_record(steps, 1, wheel, geometry, identified=False)
        self.assertEqual(evidence["target_label"], "Generate")
        self.assertEqual(evidence["before"], evidence["after"])
        with self.assertRaises(ValueError):
            _wheel_record(steps, 1, wheel, geometry, identified=True)

    def test_strategy_gain_requires_new_farther_recovery_and_keeps_adjacent_recovery(self):
        self.assertTrue(wheel_decision(True, True, False, True))
        for conditions in ((True, False, False, True), (True, True, True, True), (True, True, False, False)):
            with self.subTest(conditions=conditions):
                self.assertFalse(wheel_decision(*conditions))

    def test_prefix_cites_only_a_changed_action_in_a_matched_view(self):
        sweep, _, _ = wheel_path()
        candidate = deepcopy(sweep)
        self.assertEqual(_prefix(sweep, candidate),
                         dict(matching_steps=2, identical_trace=True, first_different_step=None, sweep_first_wheel=2))
        candidate[1]["action"]["at_css_px"]["x"] += 30
        self.assertEqual(_prefix(sweep, candidate),
                         dict(matching_steps=1, identical_trace=False, first_different_step=2, sweep_first_wheel=2))
        candidate[1]["view"]["fixation_css_px"] = dict(x=220, y=150)
        with self.assertRaisesRegex(ValueError, "projected view"):
            _prefix(sweep, candidate)
        for invalid in (sweep[:-1], [sweep[0], dict(sweep[1], receipt=dict(status="no_effect"))]):
            with self.assertRaises(ValueError):
                _prefix(sweep, invalid)

    def test_positive_wheel_control_requires_newly_visible_caption_and_return_to_origin(self):
        _, wheel, geometry = wheel_path()
        geometry["rows"][0]["caption"] = "Harbour"
        geometry["rows"].append(dict(id=2, caption="Garden", word=box(200, 430, 54, 16)))
        wheel.update(dy=288, after=388)
        probe = dict(thumbnail=wheel, newly_visible=dict(id=2, caption="Garden", word=box(200, 142, 54, 16)),
                     returned_offset=100)
        summary = dict(geometry=geometry, treatment=dict(wheel_control=probe))
        _wheel_control(summary)
        for corrupt in ("unverified word", "wrong origin"):
            modified = deepcopy(summary)
            control = modified["treatment"]["wheel_control"]
            if corrupt == "unverified word":
                control["newly_visible"]["word"]["y"] += 10
            else:
                control["returned_offset"] += 1
            with self.assertRaises(ValueError):
                _wheel_control(modified)

    def test_paid_acquisition_rejects_text_retained_across_a_scroll(self):
        steps, wheel, geometry = wheel_path("overlay", reacquired=False)
        # Insert an applied scroll between the initial paid look and the final scroll
        # while unlawfully keeping the same label without a new charged look.
        mid_scroll = deepcopy(steps[1])
        mid_scroll["view"]["view_id"] = "v2"
        mid_scroll["action"]["view_id"] = "v2"
        mid_scroll["action"]["action_id"] = "a2"
        mid_scroll["receipt"].update(view_id="v2", action_id="a2", new_view_id="v3")
        final_scroll = deepcopy(steps[1])
        final_scroll["view"]["view_id"] = "v3"
        final_scroll["action"]["view_id"] = "v3"
        final_scroll["action"]["action_id"] = "a3"
        final_scroll["receipt"].update(view_id="v3", action_id="a3", new_view_id="v4")
        tampered = [steps[0], mid_scroll, final_scroll]
        with self.assertRaisesRegex(ValueError, "charged look"):
            _wheel_record(tampered, 2, wheel, geometry, identified=True)

    def test_reacquisition_summary_enforces_fixed_first_wheel_and_reports_second_wheel(self):
        from unittest.mock import patch
        from percept.bin_caption_placement import cases
        from percept.bin_wheel_evidence import IDENTIFIED, REACQUIRE, summarize

        def make_steps(count, *, diverged_at=None, second_wheel=False):
            out = []
            for idx in range(1, count + 1):
                action = dict(type="look", view_id=f"v{idx}", action_id=f"a{idx}",
                              point_css_px=dict(x=500, y=300), dwell_ms=250)
                if idx == 2:
                    action = dict(type="scroll", view_id="v2", action_id="a2",
                                  at_css_px=dict(x=500, y=300), delta_x_css_px=0, delta_y_css_px=144)
                elif second_wheel and idx == 4:
                    action = dict(type="scroll", view_id="v4", action_id="a4",
                                  at_css_px=dict(x=500, y=360), delta_x_css_px=0, delta_y_css_px=144)
                elif diverged_at == idx:
                    action["point_css_px"] = dict(x=500, y=360)
                out.append(dict(
                    view=dict(view_id=f"v{idx}", fixation_css_px=dict(x=500, y=300),
                              observed_regions=[], budgets=dict(looks_remaining=40 - idx)),
                    action=action,
                    receipt=dict(view_id=f"v{idx}", action_id=f"a{idx}",
                                 new_view_id=f"v{idx + 1}", status="applied"),
                ))
            return out

        def make_measurements(*, break_first_wheel=False):
            run_meta = dict(source=dict(pin="p"), toolchain=dict(py="3"))
            summary = dict(original_geometry={}, geometry={}, original={}, treatment={},
                           browser_version="158", playwright_core_version="1.65")
            rows = []
            for case in cases("wheel-reacquisition"):
                farther = case["order"] == "farther"
                cand = case["strategy"] == REACQUIRE
                if not farther:
                    steps = make_steps(3)
                elif not cand:
                    steps = make_steps(4)
                else:
                    steps = make_steps(5, diverged_at=1 if break_first_wheel else 3, second_wheel=True)
                rows.append((case, run_meta, summary, steps))
            return rows

        def fake_measure(case, summary, steps):
            farther = case["order"] == "farther"
            cand = case["strategy"] == REACQUIRE
            w1 = dict(step=2, target_label="Orchard", target_ref="r1", native_role="image", native_id=10,
                      acquisition_step=1, x=500, y=300, dy=144, before=859, after=1003, maximum=1430)
            w2 = dict(step=4, target_label="Garden", target_ref="r2", native_role="image", native_id=12,
                      acquisition_step=3, x=500, y=360, dy=144, before=1003, after=1147, maximum=1430)
            wheels = [] if not farther else ([w1, w2] if cand else [w1])
            return dict(case=case, recovered=not farther, clicks=[], close_step=1,
                        first_read=2 if not farther else None, looks_after_close=9 if not farther else None,
                        offsets=dict(after_close=859), end_step=len(steps), remaining_binned=17 if not farther else 18,
                        harbour_read=1, outside_wheels=[], gallery=["Lighthouse"] if not farther else [],
                        bin=[], total_looks=10, wheels=wheels, looks_left=0 if farther else 20)

        with patch("percept.bin_wheel_evidence._measure", side_effect=fake_measure):
            report = summarize(None, make_measurements(), comparison="wheel-reacquisition", write=False)
            for placement in ("overlay", "below"):
                dec = report["decisions"][placement]
                self.assertTrue(dec["identified_second_wheel"])
                self.assertFalse(dec["gained_farther_and_preserved_adjacent"])
                self.assertEqual(dec["farther_wheel_counts"], [1, 2])
                self.assertEqual(dec["farther_final_offsets"], [1003, 1147])
                self.assertIsNone(dec["orders"]["farther"]["looks_difference"])
                self.assertEqual(dec["orders"]["fixed"]["looks_difference"], 0)
            with self.assertRaisesRegex(ValueError, "first verified wheel fixed"):
                summarize(None, make_measurements(break_first_wheel=True), comparison="wheel-reacquisition", write=False)

    def test_second_column_summary_records_farther_lighthouse_open_and_enforces_first_wheel(self):
        from unittest.mock import patch
        from percept.bin_caption_placement import cases
        from percept.bin_wheel_evidence import SECOND_COLUMN, summarize

        def make_steps(count, *, diverged_at=None):
            out = []
            for idx in range(1, count + 1):
                action = dict(type="look", view_id=f"v{idx}", action_id=f"a{idx}",
                              point_css_px=dict(x=500, y=300), dwell_ms=250)
                if idx == 2:
                    action = dict(type="scroll", view_id="v2", action_id="a2",
                                  at_css_px=dict(x=500, y=300), delta_x_css_px=0, delta_y_css_px=144)
                elif diverged_at == idx:
                    action["point_css_px"] = dict(x=785, y=360)
                out.append(dict(
                    view=dict(view_id=f"v{idx}", fixation_css_px=dict(x=500, y=300),
                              observed_regions=[], budgets=dict(looks_remaining=40 - idx)),
                    action=action,
                    receipt=dict(view_id=f"v{idx}", action_id=f"a{idx}",
                                 new_view_id=f"v{idx + 1}", status="applied"),
                ))
            return out

        def make_measurements(*, break_first_wheel=False):
            run_meta = dict(source=dict(pin="p"), toolchain=dict(py="3"))
            summary = dict(original_geometry={}, geometry={}, original={}, treatment={},
                           browser_version="159", playwright_core_version="1.65")
            rows = []
            for case in cases("wheel-second-column"):
                farther = case["order"] == "farther"
                cand = case["strategy"] == SECOND_COLUMN
                if not farther:
                    steps = make_steps(3)
                elif not cand:
                    steps = make_steps(4)
                else:
                    steps = make_steps(5, diverged_at=1 if break_first_wheel else 3)
                rows.append((case, run_meta, summary, steps))
            return rows

        def fake_measure(case, summary, steps):
            farther = case["order"] == "farther"
            cand = case["strategy"] == SECOND_COLUMN
            w1 = dict(step=2, target_label="Orchard", target_ref="r1", native_role="image", native_id=10,
                      acquisition_step=1, x=500, y=300, dy=144, before=859, after=1003, maximum=1430)
            wheels = [] if not farther else [w1]
            clicks = [dict(role="image", identity=2, label="Lighthouse", step=4)] if (farther and cand) else []
            return dict(case=case, recovered=not farther, clicks=clicks, close_step=1,
                        first_read=2 if not farther else (4 if cand else None),
                        looks_after_close=9 if not farther else (23 if cand else None),
                        offsets=dict(after_close=859), end_step=len(steps), remaining_binned=17 if not farther else 18,
                        harbour_read=1, outside_wheels=[], gallery=["Lighthouse"] if not farther else [],
                        bin=[], total_looks=10, wheels=wheels, looks_left=0 if farther else 20)

        with patch("percept.bin_wheel_evidence._measure", side_effect=fake_measure):
            report = summarize(None, make_measurements(), comparison="wheel-second-column", write=False)
            for placement in ("overlay", "below"):
                dec = report["decisions"][placement]
                self.assertTrue(dec["opened_farther_lighthouse"])
                self.assertFalse(dec["gained_farther_and_preserved_adjacent"])
                self.assertEqual(dec["farther_lighthouse_read_step"], 4)
                self.assertEqual(dec["farther_lighthouse_looks_after_close"], 23)
                self.assertEqual(dec["farther_lighthouse_open_step"], 4)
                self.assertEqual(dec["farther_looks_left_at_lighthouse_open"], 36)
                self.assertIsNone(dec["orders"]["farther"]["looks_difference"])
                self.assertEqual(dec["orders"]["fixed"]["looks_difference"], 0)
            with self.assertRaisesRegex(ValueError, "first verified wheel fixed"):
                summarize(None, make_measurements(break_first_wheel=True), comparison="wheel-second-column", write=False)
