from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.history_demo import REGRESSION_CSS, STYLESHEET, git, make_revisions


class PinnedHistoryDemoTest(unittest.TestCase):
    def test_repeatable_commits_and_bundle_preserve_owner_edits_and_restore_original_tree(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            sheet = source / STYLESHEET
            sheet.parent.mkdir(parents=True)
            initial = b".lightbox { display: flex; }\n"
            sheet.write_bytes(initial)
            git(source, "init", "--quiet")
            git(source, "add", STYLESHEET)
            git(source, "-c", "user.name=Fixture", "-c", "user.email=test@percept.invalid",
                "commit", "--quiet", "-m", "Pin lightbox controls")
            pin = git(source, "rev-parse", "HEAD").decode().strip()
            owner_edit = initial + b"/* an uncommitted change in the source checkout */\n"
            sheet.write_bytes(owner_edit)

            bundle = root / "first.bundle"
            first = make_revisions(source, root / "first", pin, bundle)
            second = make_revisions(source, root / "second", pin, root / "second.bundle")
            self.assertEqual(first["regression"], second["regression"])
            self.assertEqual(first["revert"], second["revert"])
            self.assertEqual(owner_edit, sheet.read_bytes())
            self.assertEqual(pin, git(source, "rev-parse", "HEAD").decode().strip())

            receiver = root / "receiver"
            receiver.mkdir()
            git(receiver, "init", "--quiet")
            git(receiver, "fetch", "--quiet", str(source), pin)
            git(receiver, "fetch", "--quiet", str(bundle), "refs/heads/percept-regression-demo")
            self.assertEqual(initial + REGRESSION_CSS,
                             git(receiver, "show", f"{first['regression']}:{STYLESHEET}"))
            self.assertEqual(git(receiver, "rev-parse", pin + "^{tree}"),
                             git(receiver, "rev-parse", first["revert"] + "^{tree}"))
