import unittest
from contextlib import redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from percept import footer_count
from percept.draft_wrap import read


class FooterCountRunnerTests(unittest.TestCase):
    def test_freezes_all_four_conditions_and_rejects_swapped_text_sizes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "study"
            with (patch.object(footer_count, "_toolchain", return_value={}),
                  patch("percept.preview_comparison._toolchain", return_value={}),
                  patch("percept.undo_placement.subprocess.run") as fixture,
                  patch.object(footer_count, "read_pairs", return_value=[{}] * 6),
                  patch.object(footer_count, "write_brief") as brief,
                  redirect_stdout(StringIO())):
                fixture.return_value.returncode = 0
                footer_count.run(root / "decklab", "fixture-python", output, jobs=1)
                measured = []
                for call in fixture.call_args_list:
                    command = call.args[0]
                    flags = dict(zip(command[3::2], command[4::2]))
                    self.assertEqual(flags["--layout"], "native-plus-raised")
                    self.assertEqual(flags["--draft-reader"], "word-following")
                    self.assertEqual(flags["--apply-label"], "short")
                    self.assertEqual(flags["--draft-wrap"], "native")
                    measured.append((int(flags["--viewport-width"]), flags["--rendering"], flags["--count-placement"],
                                     flags["--policy"], flags["--scan-strategy"]))
                self.assertCountEqual(measured, product((375, 393), ("default", "enlarged"),
                                                        ("beside-actions", "beside-actions-together"),
                                                        ("narrow", "reference", "full"), ("coverage", "top-to-bottom")))
                footer_count.replay(output, root / "rebuilt")
                self.assertEqual(set(brief.call_args.args[1]), set(product((375, 393), ("default", "enlarged"))))
                original = output / "w375-default" / "frozen-inputs.json"
                enlarged = output / "w375-enlarged" / "frozen-inputs.json"
                self.assertEqual(read(enlarged.parent, enlarged.name)["text_scale"], 1.25)
                enlarged.write_bytes(original.read_bytes())
                with self.assertRaisesRegex(ValueError, "w375-enlarged"):
                    footer_count.replay(output, root / "mixed")
