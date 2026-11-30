from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.benchmark import save
from percept.resume import CASES, OMITTED, plan, qualify


class ResumeComparisonTest(unittest.TestCase):
    def assess(self, *, mismatch=False, omitted_rejected=True, stable=True):
        """A policy that never dismisses Resume still has a qualified trial."""
        def episode(_root, case, _manifest, _code, _adapter):
            data = dict(qualified=not case.omit, recovery=dict(checkpoint_step=14, dismiss_step=None),
                        verified_success=False)
            prefix = "b" if mismatch and case.recovery_condition == "apply-point" else "a"
            fixture = dict(history_inputs={"budgets": 40}, original_box={"x": 130},
                           displacement_css_px={"x": 0, "y": 0}, start_sha256="a" * 64,
                           recovery=dict(prefix_sha256=prefix * 64))
            return data, fixture, case == OMITTED and omitted_rejected

        with TemporaryDirectory() as directory, patch("percept.resume._episode", side_effect=episode):
            root = Path(directory)
            sources = {path: "a" * 64 for path in
                       ("percept/resume.py", "percept/recovery_interruption.cjs", "percept/recovery_evidence.py")}
            manifest = dict(input_sha256=sources, toolchain={"python": "test"})
            save(root / "frozen-inputs.json", dict(**manifest, plan=plan()))
            if not stable:
                sources["percept/resume.py"] = "b" * 64
            save(root / "completed-inputs.json", dict(**manifest, returncodes={case.directory: 0 for case in CASES}))
            return qualify(root)

    def test_recovery_miss_qualifies_only_with_matching_prerequisites_and_verified_omission(self):
        report = self.assess()
        self.assertTrue(report["qualified"])
        self.assertEqual(9, len(report["episodes"]))
        self.assertTrue(report["omitted_placement_rejected"])
        for change in ({"mismatch": True}, {"omitted_rejected": False}, {"stable": False}):
            with self.subTest(change=change):
                changed = self.assess(**change)
                self.assertFalse(changed["qualified"])
                self.assertTrue(changed["issues"])


if __name__ == "__main__":
    unittest.main()
