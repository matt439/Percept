from copy import deepcopy
import unittest

from percept.timing_scene import (APPEARED, EDITED, EXPIRED, EXPIRY_MS, ORIGINAL,
                                  PROBE, inspect_observation, inspect_probe, restored)


def state(ms, available):
    return dict(ms=ms, visible=available, label="Undo", recipient="recover" if available else "main",
                items=EDITED, events=[APPEARED] if available else [APPEARED, EXPIRED], clicks=[])


def click_at_expiry(available):
    before = state(EXPIRY_MS, available)
    after = dict(before, visible=False, items=ORIGINAL if available else EDITED,
                 clicks=[dict(PROBE, ms=EXPIRY_MS, recipient=before["recipient"], trusted=True)])
    if available:
        after["events"] = [APPEARED, {"name": "used", "ms": EXPIRY_MS}]
    return {"requested": dict(PROBE), "before": before, "after": after}


class TimingSceneTests(unittest.TestCase):
    def test_delayed_observation_requires_callback_at_the_boundary(self):
        ms = EXPIRY_MS + 1
        observed = dict(state=state(ms, False), capture={"controls": [], "text": []})
        self.assertTrue(inspect_observation(observed, ms, "timed"))
        observed["state"]["events"] = [APPEARED, {"name": "expired", "ms": ms}]
        self.assertFalse(inspect_observation(observed, ms, "timed"))

    def test_probe_requires_real_dispatch_at_scheduled_time_and_correct_state(self):
        click = click_at_expiry(False)
        self.assertTrue(inspect_probe("timed", EXPIRY_MS, click))
        for changed in (dict(ms=EXPIRY_MS - 1), dict(trusted=False), dict(x=201), dict(recipient="recover")):
            modified = deepcopy(click)
            modified["after"]["clicks"][0].update(changed)
            self.assertFalse(inspect_probe("timed", EXPIRY_MS, modified))
        click["after"]["items"] = ORIGINAL
        self.assertFalse(inspect_probe("timed", EXPIRY_MS, click))

    def test_recovery_needs_item_restoration_and_its_witnessed_input(self):
        click = click_at_expiry(True)
        self.assertTrue(inspect_probe("persistent", EXPIRY_MS, click))
        self.assertTrue(restored(ORIGINAL, [click], click["after"]))
        self.assertFalse(restored(ORIGINAL, [], click["after"]))
        self.assertFalse(restored(ORIGINAL, [click], dict(click["after"], items=EDITED)))
        click["after"]["clicks"][0]["recipient"] = "main"
        self.assertFalse(restored(ORIGINAL, [click], click["after"]))


if __name__ == "__main__":
    unittest.main()
