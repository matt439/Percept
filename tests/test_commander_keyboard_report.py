import unittest

from percept.commander_keyboard import _decision, _keyboard_path, _negative
from percept.commander_keyboard_policy import BUILD, FIND, SEARCH


def step(chord, label, *, focused=True):
    region = dict(ref="target", visible_cues=["focus_ring"] if focused else [],
                  perceived_affordance="text_field_like" if label == SEARCH else "button_like",
                  can_type_if_focused=label == SEARCH, observed_text_chunks=[label])
    return dict(action=dict(type="key", chord=chord) if chord else dict(type="stop"),
                view=dict(observed_regions=[region], focus_ref="target" if focused else None,
                          allowed_key_chords=["Enter"] if focused else []),
                receipt=dict(status="applied"))


def delivered(chord, target):
    events = [dict(type="keydown", key=chord, target=target, shift=False, trusted=True)]
    if chord == "Enter":
        events.append(dict(type="click", target=target, detail=0, trusted=True))
    return dict(dispatched=True, chord=chord, before=dict(focus=target), events=events)


class CommanderKeyboardReportTest(unittest.TestCase):
    def test_recovery_requires_projected_focus_and_native_keyboard_recipient(self):
        steps = [step("Enter", BUILD), step("Tab", FIND), step("Enter", FIND),
                 step("Escape", SEARCH), step(None, BUILD)]
        native = dict(steps=[delivered("Enter", "build"), delivered("Tab", "head-close"),
                             delivered("Enter", "find-commanders"), delivered("Escape", "search")],
                      final=dict(original_build_focused=True, dialog=None))
        matched, completed, citations, tabs = _keyboard_path(steps, native)
        self.assertTrue(matched and completed)
        self.assertEqual({"build": 1, "find": 3, "search": 4, "return": 5}, citations)
        self.assertEqual(1, tabs)
        native["steps"][2]["events"][1]["detail"] = 1  # Pointer input could also open this sheet.
        self.assertEqual((False, False), _keyboard_path(steps, native)[:2])
        native["steps"][2]["events"][1]["detail"] = 0
        steps[2] = step("Enter", FIND, focused=False)
        self.assertEqual((False, False), _keyboard_path(steps, native)[:2])

    def test_negative_requires_a_read_label_rejection_and_no_dispatch(self):
        proposal = step("Enter", BUILD, focused=False)
        proposal["receipt"]["status"] = "rejected"
        witness = dict(initial=dict(focus="build"), final=dict(focus="build", dialog=None), steps=[])
        self.assertEqual((True, 1), _negative([proposal], witness))
        witness["steps"] = [delivered("Enter", "build")]
        self.assertEqual((False, 1), _negative([proposal], witness))
        witness["steps"] = []
        proposal["view"]["observed_regions"][0]["observed_text_chunks"] = None
        self.assertEqual((False, 1), _negative([proposal], witness))

    def test_stale_key_is_accounted_for_without_acting_on_outdated_focus(self):
        stale = step("Enter", BUILD)
        stale["receipt"]["status"] = "stale"
        steps = [stale, step("Enter", BUILD), step(None, FIND)]
        blocked = dict(chord="Enter", dispatched=False, events=[])
        native = dict(steps=[blocked, delivered("Enter", "build")], final=dict(original_build_focused=False, dialog="options"))
        matched, recovered, citations, _ = _keyboard_path(steps, native)
        self.assertTrue(matched)
        self.assertFalse(recovered)
        self.assertEqual({"build": 2}, citations)
        blocked["events"].append(dict(type="keydown", trusted=True))
        self.assertFalse(_keyboard_path(steps, native)[0])

    def test_missing_recovery_or_comparability_does_not_produce_a_tab_advantage(self):
        original = dict(policy_checked=True, verified_success=True, tabs_to_search=3)
        changed = dict(policy_checked=True, verified_success=True, tabs_to_search=2)
        self.assertIn("Focus search on entry", _decision(original, changed, True))
        self.assertIn("inconclusive", _decision(original, changed, False))
        changed.update(verified_success=False, tabs_to_search=None)
        self.assertIn("Only the native route", _decision(original, changed, True))


if __name__ == "__main__":
    unittest.main()
