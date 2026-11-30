from contextlib import redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept import count_placement
from percept.benchmark import save
from percept.count_placement_evidence import _editor_captures
from percept.draft_wrap import read
from percept.preview_height import TRIALS


class CountPlacementStudyTests(unittest.TestCase):
    def test_each_placement_launches_the_same_six_searches_with_the_short_apply_label(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "study"
            with (patch("percept.preview_comparison._toolchain", return_value={}),
                  patch("percept.undo_placement.subprocess.run") as launch,
                  patch.object(count_placement, "read_pairs", return_value=[]),
                  patch.object(count_placement, "write_brief"),
                  redirect_stdout(StringIO())):
                launch.return_value.returncode = 0
                count_placement.run(root / "checkout", "fixture-python", out, jobs=1)

            combinations = []
            for call in launch.call_args_list:
                module, *argv = call.args[0][2:]
                self.assertEqual("percept.decklab", module)
                flags = dict(zip(argv[::2], argv[1::2]))
                combinations.append((flags["--count-placement"], flags["--policy"], flags["--scan-strategy"]))
                self.assertEqual("undo-routes", flags["--task"])
                self.assertEqual("native", flags["--layout"])
                self.assertEqual("native", flags["--draft-wrap"])
                self.assertEqual("short", flags["--apply-label"])
                self.assertEqual("word-following", flags["--draft-reader"])
                self.assertEqual("375", flags["--viewport-width"])
                self.assertEqual("enlarged", flags["--rendering"])
                self.assertEqual(out / flags["--count-placement"], Path(flags["--output"]).parent)
            self.assertCountEqual(combinations, product(
                ("current", "beside-actions"), ("reference", "narrow", "full"), ("coverage", "top-to-bottom")))
            self.assertEqual(40, read(out, "frozen-inputs.json")["max_looks"])

    def test_restoration_requires_the_same_editor_as_the_independent_native_click(self):
        native = dict(x=16, y=744, width=90, height=44)
        button = dict(label="Undo", disabled=False, bounds=native)
        word = dict(text="Undo", box=dict(x=36, y=755, width=45, height=20))
        applied = dict(controls=[button], text=[dict(words=[word])])
        restored = dict(controls=[], text=[])
        with TemporaryDirectory() as tmp:
            evidence = Path(tmp)
            save(evidence / "route-proof-native-applied.json", applied)
            save(evidence / "route-proof-native-after-click.json", restored)
            save(evidence / "applied.json", applied)
            verdict = dict(applied=True, restored=False)
            unchanged_reference = _editor_captures(evidence, verdict, native)
            verdict["restored"] = True
            with self.assertRaisesRegex(ValueError, "restored editor"):
                _editor_captures(evidence, verdict, native)
            # A second editor can hide Undo without restoring the original state.
            wrong = dict(restored, text=[dict(words=[dict(word, text="Other")])])
            save(evidence / "restored.json", wrong)
            with self.assertRaisesRegex(ValueError, "restored editor"):
                _editor_captures(evidence, verdict, native)
            (evidence / "restored.json").unlink()
            save(evidence / "restored.json", restored)
            self.assertEqual(unchanged_reference, _editor_captures(evidence, verdict, native))

    def test_paired_cost_needs_two_supported_counts_and_matched_starting_conditions(self):
        codes = {arm: {trial.name: 0 for trial in TRIALS} for arm in ("current", "beside-actions")}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            save(root / "exit-codes.json", codes)
            conditions = {"current": "fixed", "beside-actions": "fixed"}

            def measured(folder, trial, arm, code):
                # The control acquires the count on its first projection. Narrow misses on the current layout.
                looks = 0 if trial.profile == "full" else 12
                if trial.profile == "narrow" and arm == "current":
                    looks = None
                row = dict(looks_to_supported_count=looks, fixed_sha256=conditions[arm],
                           browser_version="b", playwright_version="p")
                return (row, []), {"position": arm}

            with patch("percept.count_placement_evidence._read_arm", side_effect=measured):
                pairs = count_placement.read_pairs(root)
                for pair in pairs:
                    expected = None if pair["profile"] == "narrow" else 0
                    self.assertEqual(expected, pair["difference_in_looks_to_supported_count"])
                conditions["beside-actions"] = "different"
                with self.assertRaisesRegex(ValueError, "differ"):
                    count_placement.read_pairs(root)
