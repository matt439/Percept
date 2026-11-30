import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from examples.manual_course.selective import _bounds_at_steps, selective_fixture


BOX = dict(x=10, y=10, width=80, height=20)


def state(*items):
    return dict(checked=list(items), stored=list(items), total=13, count=f"{len(items)} OF 13 TICKED")


def probe(which, retained):
    right = which == "radio"
    return dict(before=state("shoes", "radio"), after=state(retained), reloaded=state(retained),
                click=dict(recipient=which, x=30, y=20, bounds=BOX),
                evaluation=dict(item_unticked=right, storage_preserved=right, count_one=True,
                                reload_preserved=right, verified_success=right))


class SelectiveChecklistTests(TestCase):
    def test_fixture_verifies_identity_and_storage_on_both_sides_of_reload(self):
        right, wrong = probe("radio", "shoes"), probe("shoes", "radio")
        summary = dict(checklist=dict(before=state("shoes", "radio"), restored=state("shoes", "radio"),
                                      probe_after=state(), probe_click=dict(x=30, y=20, recipient="clearChecks"),
                                      after=state("shoes")),
                       treatment=dict(after=BOX),
                       selective=dict(right=right, wrong=wrong, after=state("shoes"), reloaded=state("shoes")),
                       input_witnesses={"item_unticked": dict(right["click"], pointer_index=1)},
                       policy=dict(evaluation=right["evaluation"]))
        with TemporaryDirectory() as folder, patch("examples.manual_course.selective.verify_typography", return_value=True):
            directory = Path(folder)
            evidence = directory / "percept-qualification"
            evidence.mkdir()
            for name in ("suite-start.json", "suite-treated.json"):
                (evidence / name).write_text(json.dumps({}))
            self.assertTrue(selective_fixture(summary, directory))
            for key in ("wrong", "right", "after", "reloaded", "recipient"):
                with self.subTest(key=key):
                    bad = deepcopy(summary)
                    if key == "wrong":
                        bad["selective"]["wrong"]["evaluation"]["verified_success"] = True
                    elif key == "right":
                        bad["selective"]["right"]["reloaded"] = state("radio")
                    elif key == "after":
                        bad["selective"]["after"]["stored"] = ["radio"]
                    elif key == "reloaded":
                        bad["selective"]["reloaded"] = state("radio")
                    else:
                        bad["input_witnesses"]["item_unticked"]["recipient"] = "shoes"
                    self.assertFalse(selective_fixture(bad, directory))

    def test_only_an_applied_scroll_moves_target_evidence(self):
        def step(number, action, status="applied"):
            action_id, view_id = f"a{number}", f"v{number}"
            return dict(view=dict(view_id=view_id, viewport_css_px=dict(width=120, height=60)),
                        action=dict(action_id=action_id, view_id=view_id, type=action),
                        receipt=dict(action_id=action_id, view_id=view_id, status=status))

        steps = [step(1, "scroll", "no_effect"), step(2, "scroll"), step(3, "look")]
        positions = [dict(scroll_index=0, scroll_y=200, bounds=None),
                     dict(scroll_index=1, scroll_y=100, bounds=BOX)]
        measured = _bounds_at_steps(steps, positions)
        self.assertIsNone(measured[1])
        self.assertIsNone(measured[2])
        self.assertEqual(BOX, vars(measured[3]))
        for invalid in (positions[::-1], positions[:1], [*positions, dict(scroll_index=2, scroll_y=0, bounds=BOX)]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _bounds_at_steps(steps, invalid)
