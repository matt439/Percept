from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from percept.benchmark import save
from percept.decklab import SUITE
from percept.heldback_search import _check_fresh_execution, _cross_case_reasons, _verified_freeze, freeze, main


class FrozenAppSearchTest(unittest.TestCase):
    def test_changed_pre_treatment_capture_or_invalid_original_limits_the_variant(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pairs = []
            for case in ("baseline", "fixation"):
                pair = dict(task="marwyn", scan_strategy="coverage", case=case, comparable=True)
                for side in ("baseline", "candidate_run"):
                    directory = f"{case}/{side}"
                    folder = root / directory / SUITE
                    folder.mkdir(parents=True)
                    (folder / "suite-start.json").write_bytes(b"same original capture")
                    pair[side] = dict(directory=directory, original_box={"x": 0}, displacement_css_px={"x": 0},
                                      history_inputs={"fixture": "same"})
                pairs.append(pair)
            self.assertEqual(list(_cross_case_reasons(root, pairs)), [[], []])
            for row in (pairs[1]["baseline"], pairs[1]["candidate_run"]):
                (root / row["directory"] / SUITE / "suite-start.json").write_bytes(b"unexpected extra word")
            self.assertIn("pre-treatment capture", list(_cross_case_reasons(root, pairs))[1][0])
            pairs[0]["comparable"] = False
            self.assertIn("qualified original search", list(_cross_case_reasons(root, pairs))[1][0])

    def test_frozen_policy_edit_is_detected_before_any_fixture_starts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "experiment"
            with redirect_stdout(StringIO()):
                freeze(root)
            policy = root / "harness" / "percept" / "heldback_policy.py"
            with policy.open("a", encoding="utf-8") as output:
                output.write("\n# changed policy\n")
            with self.assertRaisesRegex(ValueError, "executable inputs"):
                _verified_freeze(root)
            self.assertFalse((root / "started.json").exists())

    def test_duplicate_run_preserves_the_sealed_experiment_and_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "experiment"
            with redirect_stdout(StringIO()):
                freeze(root)
            for filename in ("started.json", "experiment.json"):
                (root / filename).write_bytes(b"original evidence")
            with patch("percept.heldback_search.subprocess.run") as launch, redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    main(["run", str(root), "--decklab", temp])
            self.assertEqual(raised.exception.code, 2)
            launch.assert_not_called()
            self.assertEqual((root / "experiment.json").read_bytes(), b"original evidence")
            self.assertFalse((root / "replay").exists())

    def test_simultaneous_callers_can_claim_only_one_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _check_fresh_execution(root)
            def claim(i):
                try:
                    save(root / "started.json", i)
                    return i
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=4) as workers:
                wins = [i for i in workers.map(claim, range(4)) if i is not None]
            self.assertEqual(len(wins), 1)
            self.assertEqual(int((root / "started.json").read_text()), wins[0])
            with self.assertRaisesRegex(ValueError, "already contains"):
                _check_fresh_execution(root)
