import unittest

from examples.form_correction.compare import looks_difference, reload_finding
from examples.form_correction.evidence import _native_steps, _placement, _reloaded, _save_path, expected_values


class FormEvidenceTests(unittest.TestCase):
    def test_only_the_persisting_submission_can_cite_the_post_edit_save(self):
        bounds = dict(x=10, y=10, width=80, height=32)
        point = dict(x=50.5, y=26.25)
        trace = []
        for i in (1, 2):
            view_id, ref, action_id = f"view-{i}", f"button-{i}", f"action-{i}"
            region = dict(ref=ref, bounds_css_px=bounds, perceived_affordance="button_like",
                          pointer_permission="click_and_hover", observed_text_chunks=["Save"])
            view = dict(view_id=view_id, observed_regions=[region], geometry_grid_css_px=1,
                        viewport_css_px=dict(width=100, height=100))
            action = dict(type="pointer", operation="click", perceived_ref=ref, point_css_px=point,
                          action_id=action_id, view_id=view_id)
            receipt = dict(status="applied", view_id=view_id, action_id=action_id)
            trace.append(dict(view=view, action=action, receipt=receipt))
        click = dict(type="click", target="save", trusted=True, x=50, y=26)
        events, geometry = [click, click], dict(save=bounds)
        clicks, _ = _native_steps(events, trace, geometry)
        result = _save_path(trace, events, clicks, geometry, dict(event_index=1), after=1, persisted=True)
        self.assertEqual((2, 2), (result.reading.step, result.action_step))
        with self.assertRaises(ValueError):
            _save_path(trace, events, clicks, geometry, dict(event_index=0), after=1, persisted=True)
        rejected = _save_path(trace, events, clicks, geometry, dict(event_index=1), after=1, persisted=False)
        self.assertEqual((2, None), (rejected.reading.step, rejected.action_step))

    def test_input_must_reach_the_admitted_form_control(self):
        bounds = dict(x=10, y=20, width=80, height=32)
        region = dict(ref="save", bounds_css_px=bounds, observed_text_chunks=["Save"])
        trace = [dict(view=dict(observed_regions=[region]), receipt=dict(status="applied"),
                      action=dict(type="pointer", operation="click", perceived_ref="save", point_css_px=dict(x=40, y=36)))]
        geometry = dict(save=bounds, bay=dict(x=10, y=70, width=120, height=32))
        event = dict(type="click", target="save", trusted=True, x=40, y=36)
        self.assertEqual(({0: 1}, []), _native_steps([event], trace, geometry))
        for broken in ([], [{**event, "target": "bay"}], [{**event, "x": 49}], [{**event, "trusted": False}]):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                _native_steps(broken, trace, geometry)

    def test_beside_must_follow_the_actual_invalid_field(self):
        def box(x, y, width, height):
            return dict(x=x, y=y, width=width, height=height)
        geometry = dict(bay=box(60, 90, 120, 34), zone=box(60, 140, 120, 34),
                        save=box(60, 194, 80, 34), form=box(20, 82, 300, 150),
                        labels={"bay": box(24, 95, 28, 20), "zone": box(22, 145, 30, 20)},
                        message=box(188, 97, 100, 20))
        self.assertTrue(_placement(geometry, "beside", "bay"))
        self.assertFalse(_placement(geometry, "beside", "zone"))
        self.assertTrue(_placement({**geometry, "message": box(20, 54, 100, 20)}, "above", "zone"))

    def test_reload_requires_both_saved_values_and_a_fresh_page(self):
        expected = expected_values("bay")
        state = dict(values=expected, stored=expected, events=[], submits=[])
        self.assertTrue(_reloaded(state, expected))
        self.assertFalse(_reloaded({**state, "values": {"bay": "B2", "zone": "Z1"}}, expected))
        self.assertFalse(_reloaded({**state, "events": ["old input"]}, expected))

    def test_unexpected_reload_reports_witnessed_values_and_withholds_failed_pair_cost(self):
        state = dict(values={"bay": "B2", "zone": "Z8"}, stored={"bay": "B2", "zone": "Z8"})
        self.assertIn("Bay B2 and Zone Z8", reload_finding(state))
        self.assertIn("Storage held Bay B2 and Zone Z9", reload_finding({**state, "stored": expected_values("bay")}))
        valid = dict(looks_to_reason=4, checked=True)
        self.assertIsNone(looks_difference(valid, dict(looks_to_reason=1, checked=False)))
        self.assertEqual(-3, looks_difference(valid, dict(looks_to_reason=1, checked=True)))
