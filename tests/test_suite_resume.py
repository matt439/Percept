import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.suite_adapters import get_adapter
from percept.suite_matrix import run_suite
from percept.suite_tasks import plan_cases


class SuiteResumeTest(unittest.TestCase):
    """Exercise scheduling and evidence reuse without starting browser processes."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.adapter = get_adapter("auradream")
        self.cases = plan_cases(["gallery-restore"], catalog=self.adapter.scenarios)[:2]
        self.runtime = {"browser": "1", "playwright": "1", "fixture_dependencies": {"python_package": "1"}}
        self.launches = []
        self.interrupt_after = None
        self.inputs = {"fixture.py": "a" * 64}
        for target, args in (
            ("_toolchain", dict(return_value={"node": "1"})),
            ("input_hashes", dict(side_effect=lambda *a, **kw: self.inputs.copy())),
            ("read_episode", dict(side_effect=self.read)),
            ("compare", dict(side_effect=self.compare)),
            ("subprocess.run", dict(side_effect=self.launch)),
        ):
            mock = patch("percept.suite_matrix." + target, **args)
            mock.start()
            self.addCleanup(mock.stop)

    def launch(self, command, **kwargs):
        if self.interrupt_after == len(self.launches):
            raise KeyboardInterrupt
        directory = Path(command[command.index("--output") + 1])
        directory.mkdir(parents=True)
        self.launches.append(directory)
        (directory / "observed.json").write_text(json.dumps(self.runtime), encoding="utf-8")
        return type("Completed", (), {"returncode": 0})()

    @staticmethod
    def read(directory, relative, spec, layout, status, **kwargs):
        measured = json.loads((directory / "observed.json").read_bytes())
        return dict(directory=relative, layout=layout, history_inputs={"toolchain": measured}, returncode=status)

    @staticmethod
    def compare(spec, baseline, candidate, stable):
        return dict(control=None, comparable=stable, baseline=baseline, candidate_run=candidate)

    def run_at(self, name, previous=None, **kwargs):
        return run_suite(self.root / name, self.root / "source", None if previous else self.cases,
                         adapter=self.adapter, resume_from=(self.root / previous) if previous else None, **kwargs)

    def interrupted(self, count):
        self.interrupt_after = count
        with self.assertRaises(KeyboardInterrupt):
            self.run_at("partial")
        self.interrupt_after = None
        self.launches.clear()

    def test_partial_pair_is_never_spliced_and_reuse_preserves_original_episode(self):
        self.interrupted(3)
        self.assertTrue(self.run_at("finished", "partial")["qualified_suite"])
        self.assertEqual([path.parent.name for path in self.launches], ["pair-002-gallery-restore"] * 2)
        audit = json.loads((self.root / "finished/resume.json").read_bytes())
        first, second = audit["pairs"]
        self.assertEqual((first["status"], second["status"]), ("reused", "rerun"))
        for side, item in first["episodes"].items():
            self.assertEqual(Path(item["origin"]), self.root / "partial/pair-001-gallery-restore" / side)
        self.launches.clear()
        self.assertTrue(self.run_at("reused", "finished")["qualified_suite"])
        self.assertFalse(self.launches)
        next_audit = json.loads((self.root / "reused/resume.json").read_bytes())
        self.assertEqual(first["episodes"], next_audit["pairs"][0]["episodes"])

    def test_complete_but_damaged_files_invalidate_both_sides(self):
        self.run_at("original")
        self.launches.clear()
        evidence = self.root / "original/pair-002-gallery-restore/baseline/observed.json"
        evidence.write_bytes(evidence.read_bytes() + b"\n")
        self.assertTrue(self.run_at("repaired", "original")["qualified_suite"])
        self.assertEqual([path.parent.name for path in self.launches], ["pair-002-gallery-restore"] * 2)

    def test_browser_driver_or_fixture_drift_after_interruption_remains_inconclusive(self):
        self.interrupted(2)
        for key in self.runtime:
            with self.subTest(key=key):
                old = self.runtime[key]
                self.runtime[key] = {"python_package": "2"} if isinstance(old, dict) else "2"
                result = self.run_at(key, "partial")
                self.assertFalse(result["unchanged_inputs"])
                self.assertFalse(result["qualified_suite"])
                self.assertTrue(all(not pair["comparable"] for pair in result["pairs"]))
                self.launches.clear()
                self.assertFalse(self.run_at(key + "-again", key)["qualified_suite"])
                self.assertFalse(self.launches)
                self.runtime[key] = old

    def test_valid_alternative_inputs_require_a_new_experiment(self):
        self.interrupted(2)
        for index, change in enumerate((dict(revision="b" * 40), dict(max_looks=1),
                                        dict(browser="different-browser"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_at(str(index), "partial", **change)
            self.assertFalse((self.root / str(index)).exists())
        self.inputs["fixture.py"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "frozen"):
            self.run_at("changed-code", "partial")
        self.assertFalse((self.root / "changed-code").exists())
        self.assertFalse(self.launches)

    def test_queued_work_is_cancelled_on_interrupt(self):
        with patch("percept.suite_matrix.ThreadPoolExecutor") as executor:
            executor.return_value.map.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                self.run_at("parallel", jobs=2)
            executor.return_value.shutdown.assert_called_once_with(wait=True, cancel_futures=True)
        self.assertFalse((self.root / "parallel/matrix.json").exists())
