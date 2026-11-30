"""Characterize the proof checks used when replaying the observed-field edit control."""
import copy
import unittest

from percept.core import Episode
from percept.demo import BASELINE, load_persona
from percept.focused_edit import PROBES, _ControlledEditor, _case_verified, verified


class FocusedEditEvidenceTest(unittest.TestCase):
    def test_select_requires_native_event_range_and_observed_focus(self):
        scene = dict(width=400, height=640, text=[], controls=[dict(disabled=False, focused=True, text_entry=True,
                     bounds=dict(x=120, y=300, width=160, height=36))])

        def request(operation, **_):
            if operation == "capture":
                return scene
            return dict(scene=scene, accepted=True, changed=True)

        episode = Episode(_ControlledEditor(request), load_persona(BASELINE))
        view = episode.view
        action = dict(schema_version="0.1", kind="action", action_id="action-00000002", view_id=view["view_id"],
                      type="key", chord="Control+A")
        before = dict(value="Mrwynx", other="other", observed_node=True, disabled=False, readonly=False,
                      selection=[6, 6], events=[], focus="query")
        state = dict(before, selection=[0, 6],
                     events=[dict(name="keydown", target="query", trusted=True, ctrl=True, key="a")])
        case = dict(before=before, state=state, action=action, view=view, receipt=episode.apply(action))
        self.assertTrue(_case_verified(case, *PROBES[1], 2))
        for field, key, value in (("state", "selection", [5, 6]), ("state", "events", []),
                                  ("before", "observed_node", False), ("view", "focus_ref", None),
                                  ("view", "allowed_key_chords", []), ("action", "chord", "Enter")):
            with self.subTest(field=field, key=key):
                altered = copy.deepcopy(case)
                altered[field][key] = value
                self.assertFalse(_case_verified(altered, *PROBES[1], 2))
        case["state"]["events"][0]["trusted"] = False
        self.assertFalse(_case_verified(case, *PROBES[1], 2))

    def test_replay_rejects_missing_cases_and_unsupported_claims(self):
        self.assertFalse(verified(None))
        proof = dict(qualified=True, disposed=True, browser_version="158.0.8127.37",
                     playwright_version="1.58.0", initial={}, cases={p[0]: {} for p in PROBES})
        self.assertFalse(verified(proof))
        del proof["cases"]["live-focus-moved"]
        self.assertFalse(verified(proof))
