"""The gallery clock must measure the painted affordance at the expiry boundary."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.auradream import argument_parser, run_episode
from percept.recovery_timing_plan import EXPIRY_MS, SCHEDULES
from percept.timing_app import _clock_checks


class TimingAppTests(unittest.TestCase):
    def test_expiry_callback_without_a_painted_change_fails_qualification(self):
        box = {"x": 4, "y": 8, "width": 80, "height": 32}
        cue = dict(label="↶ Restore", bounds=box, actionable=True, visible=True)
        gone = dict(cue, visible=False, actionable=False)
        config = dict(variant="timed", schedule="delayed", expiry_ms=EXPIRY_MS, **SCHEDULES["delayed"])
        look = config["look_ms"]
        timing = dict(config=config, phases=[dict(operation="observation", at_ms=look, **gone)],
                      events=[dict(kind="appeared", at_ms=0, **cue), dict(kind="expired", at_ms=EXPIRY_MS, **gone)],
                      final=dict(at_ms=look, **gone), removed=True)
        self.assertTrue(all(_clock_checks(timing, "delayed", "timed", box).values()))
        for section, index, key in (("events", 1, "visible"), ("phases", 0, "actionable")):
            with self.subTest(section=section):
                leaked = deepcopy(timing)
                leaked[section][index][key] = True
                self.assertFalse(all(_clock_checks(leaked, "delayed", "timed", box).values()))
        timing["events"][1]["at_ms"] = look
        self.assertFalse(_clock_checks(timing, "delayed", "timed", box)["expiry_observed"])

    def test_timing_comparison_requires_frozen_task_and_profile(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp).with_name("unused-percept-timing-fixture")
            for extra in (["--timing-schedule", "before"], ["--recovery-lifetime", "persistent"],
                          ["--recovery-lifetime", "timed", "--timing-schedule", "before", "--policy", "full"],
                          ["--recovery-lifetime", "timed", "--timing-schedule", "delayed", "--viewport-width", "640"]):
                with self.subTest(extra=extra):
                    args = argument_parser().parse_args(["--auradream", tmp, "--output", str(output), "--task",
                                                         "gallery-restore", "--policy", "reference", *extra])
                    with self.assertRaisesRegex(ValueError, "lifetime and timing schedule"):
                        run_episode(args)


if __name__ == "__main__":
    unittest.main()
