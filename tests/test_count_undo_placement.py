from contextlib import redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept import count_undo_placement as study
from percept.draft_wrap import read


class CountUndoPlacementTests(unittest.TestCase):
    def test_each_layout_runs_all_six_searches_with_the_same_preview_and_budget(self):
        layouts = ("native", "native-plus-raised", "native-plus-heading")
        paths = tuple(product(("narrow", "reference", "full"), ("coverage", "top-to-bottom")))
        saved_paths = [dict(profile=profile, search=search) for profile, search in paths]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "study"
            with (patch("percept.preview_comparison._toolchain", return_value={}),
                  patch("percept.undo_placement.subprocess.run") as launch,
                  patch.object(study, "read_pairs", return_value=saved_paths) as read_pairs,
                  patch.object(study, "write_brief"),
                  redirect_stdout(StringIO())):
                launch.return_value.returncode = 0
                study.run(root / "decklab", "fixture-python", out, jobs=1)
                conditions = []
                for call in launch.call_args_list:
                    module, *argv = call.args[0][2:]
                    self.assertEqual("percept.decklab", module)
                    flags = dict(zip(argv[::2], argv[1::2]))
                    layout, profile, search = (flags[key] for key in ("--layout", "--policy", "--scan-strategy"))
                    conditions.append((layout, (profile, search)))
                    self.assertEqual(Path(flags["--output"]), out / layout / f"{profile}-{search}-{layout}")
                    for flag, value in (
                            ("--task", "undo-routes"), ("--draft-reader", "word-following"),
                            ("--draft-wrap", "native"), ("--apply-label", "short"), ("--count-placement", "beside-actions"),
                            ("--viewport-width", "375"), ("--rendering", "enlarged")):
                        self.assertEqual(value, flags[flag])
                self.assertCountEqual(conditions, product(layouts, paths))
                frozen = read(out, "frozen-inputs.json")
                self.assertEqual(40, frozen["max_looks"])
                codes = read(out, "exit-codes.json")
                self.assertEqual({layout: sorted(group) for layout, group in codes.items()},
                                 {layout: sorted(names) for layout, names in frozen["trials"].items()})
                self.assertEqual(18, read(out, "measurement.json")["qualified_episodes"])
                study.replay(out, root / "rebuilt")
                read_pairs.return_value = saved_paths[:-1]
                with self.assertRaisesRegex(ValueError, "differs from the verified episode evidence"):
                    study.replay(out, root / "changed")
