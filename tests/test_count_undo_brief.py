from unittest import TestCase
from unittest.mock import patch

from percept.count_undo_brief import _decisive_paths, _public_path, _reading_costs, _recovery
from percept.count_undo_evidence import LAYOUTS


def episode(layout, first_read, fixated=False):
    recovered = first_read is not None
    routes = {"native": dict(first_read_step=None, first_read_looks=None)}
    route = "native" if layout == "native" else "secondary"
    routes[route] = dict(first_read_step=first_read, first_read_looks=first_read - 2 if recovered else None)
    step = first_read if recovered else 42
    return dict(layout=layout, fixture_qualified=True, fixture_intact=True, policy_valid=True,
                assessed=True, routes=routes, recovered=recovered, actual_route=route if recovered else None,
                outcome=f"Restored via {route} Undo" if recovered else "Undo unread", decisive_step=step,
                unread_secondary_fixation=26 if fixated else None, end_step=step, looks_remaining_at_stop=0,
                first_read_looks=routes[route]["first_read_looks"], count_citations=[], label_evidence={})


class CountUndoBriefTests(TestCase):
    def public_path(self, heading):
        pair = dict(profile="narrow", search="top-to-bottom", difference_in_looks_to_first_undo={})
        for layout, step in zip(LAYOUTS, (None, 41, heading)):
            pair[layout] = (episode(layout, step, fixated=layout == "native-plus-heading" and step is None), [])
        with patch("percept.count_undo_brief._episode", side_effect=lambda row, _, replay: dict(row, replay=replay)), \
                patch("percept.count_undo_brief._replay"):
            return _public_path(None, pair)

    def test_cites_fixating_an_unread_control_separately_from_its_final_stop(self):
        path = self.public_path(None)
        self.assertIsNone(path["heading_minus_raised_looks"])
        self.assertEqual(_reading_costs([path]), "")
        findings = _decisive_paths([path])
        self.assertIn('native-plus-heading.html#step-26', findings)
        self.assertIn('native-plus-heading.html#step-42', findings)
        self.assertIn('native-plus-raised.html#step-41', findings)
        self.assertIn("Fixation inside the unread heading button", findings)
        raised = _recovery(path["native-plus-raised"], "native-plus-raised")
        self.assertIn("Native unread", raised)
        self.assertIn("Clicked raised Undo at step 41", raised)

    def test_direct_cost_between_two_secondary_layouts_uses_both_first_readings(self):
        path = self.public_path(28)
        self.assertEqual(path["heading_minus_raised_looks"], -13)
        costs = _reading_costs([path])
        self.assertIn("heading layout saved 13 paid looks", costs)
        self.assertIn('native-plus-raised.html#step-41', costs)
        self.assertIn('native-plus-heading.html#step-28', costs)
        self.assertEqual(_decisive_paths([path]), "")
