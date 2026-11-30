import unittest

from examples.form_correction.compare import looks_difference, reload_finding
from examples.form_correction.evidence import _native_steps, _placement, _reloaded, expected_values


class FormEvidenceTests(unittest.TestCase):
    def test_input_must_reach_the_admitted_form_control(self):
        bounds = dict(x=10, y=20, width=80, height=32)
        region = dict(ref="save", bounds_css_px=bounds, observed_text_chunks=["Save"])
        trace = [dict(view=dict(observed_regions=[region]), receipt=dict(status="applied"),
                      action=dict(type="pointer", perceived_ref="save", point_css_px=dict(x=40, y=36)))]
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
