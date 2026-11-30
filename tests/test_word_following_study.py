from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, call

from percept.benchmark import save
from percept.preview_height import TRIALS
from percept.undo_placement import trials
from percept.word_following_study import BLOCK, CURRENT, PROPOSED, _check_exits, _placements, run


class WordFollowingStudyTests(unittest.TestCase):
    def test_open_gate_adds_only_unmeasured_trials_and_writes_each_final_ledger_once(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            scene, out = folder / "scene", folder / "study"
            scene.mkdir()
            (scene / "test-source.json").write_text("{}")

            def mock_launch(block, trial, *args, reader, wrap):
                self.assertEqual((block, wrap), (out / reader / BLOCK, "native"))
                return int(trial.control == "broken")

            with (patch("percept.word_following_scene.RECEIPT_FILES", ("test-source.json",)),
                  patch("percept.word_following_scene.qualified_scene", return_value={}),
                  patch("percept.word_following_study._toolchain", return_value={}),
                  patch("percept.word_following_study._manifest", return_value={"scene": {}}),
                  patch("percept.word_following_study._launch", side_effect=mock_launch) as launched,
                  patch("percept.word_following_study.placement_eligible", return_value=True),
                  patch("percept.word_following_study._pairs", return_value=[]),
                  patch("percept.word_following_study._analyze", return_value={"pairs": []}),
                  patch("percept.word_following_study.replay") as review,
                  patch("builtins.print")):
                run(folder / "checkout", "python", scene, out, jobs=1)
            self.assertEqual(len(TRIALS) + len(trials()), launched.call_count)
            invocations = [(c.kwargs["reader"], c.args[1]) for c in launched.call_args_list]
            self.assertCountEqual(invocations, [(CURRENT, t) for t in TRIALS] + [(PROPOSED, t) for t in trials()])
            self.assertEqual([call(out, out / "brief")], review.call_args_list)
            for reader in (CURRENT, PROPOSED):
                block = out / reader / BLOCK
                _check_exits(block, TRIALS, "native-exit-codes.json")
                _check_exits(block, TRIALS if reader == CURRENT else trials())

    def test_saved_placements_must_agree_with_the_native_apply_evidence(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            native_codes = {trial.name: 0 for trial in TRIALS}
            for reader in (CURRENT, PROPOSED):
                block = folder / reader / BLOCK
                block.mkdir(parents=True)
                save(block / "exit-codes.json", native_codes)
            for eligible in (False, True):
                with self.subTest(eligible=eligible), patch(
                        "percept.word_following_study.placement_eligible", return_value=eligible):
                    if eligible:
                        with self.assertRaisesRegex(ValueError, "declared trials"):
                            _placements(folder, [])
                    else:
                        self.assertIsNone(_placements(folder, []))
            extended = {trial.name: int(trial.control == "broken") for trial in trials()}
            (folder / PROPOSED / BLOCK / "exit-codes.json").unlink()
            save(folder / PROPOSED / BLOCK / "exit-codes.json", extended)
            with patch("percept.word_following_study.placement_eligible", return_value=False):
                with self.assertRaisesRegex(ValueError, "declared trials"):
                    _placements(folder, [])


if __name__ == "__main__":
    unittest.main()
