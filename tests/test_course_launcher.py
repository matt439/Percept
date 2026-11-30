from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from examples.manual_course.launcher import RUNTIME_FILES, snapshot
from percept.auradream import _source_digest


class CourseArchiveTests(unittest.TestCase):
    def test_explicit_commit_selects_archived_assets_independently_of_checkout(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "course"
            repo.mkdir()
            git = ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
            subprocess.run([*git, "init", "--quiet"], check=True)
            for name in RUNTIME_FILES:
                asset = repo / name
                if name in ("css", "fonts", "js"):
                    asset.mkdir()
                    asset = asset / "asset.txt"
                asset.write_text("course", encoding="utf-8")
            style = repo / "css" / "checklist.css"
            revisions = []
            for size in (11, 12):
                style.write_text(f"button {{font-size: {size}px}}", encoding="utf-8")
                subprocess.run([*git, "add", "."], check=True)
                subprocess.run([*git, "commit", "--quiet", "-m", str(size)], check=True)
                revisions.append(subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip())
            style.write_text("owner edit", encoding="utf-8")
            (repo / "css" / "untracked.css").write_text("local", encoding="utf-8")
            digests = []
            for revision, size in zip(revisions, (11, 12)):
                scratch = root / str(size)
                scratch.mkdir()
                archived = snapshot(repo, scratch, revision)
                self.assertEqual((archived / "css" / style.name).read_text(), f"button {{font-size: {size}px}}")
                self.assertFalse((archived / "css" / "untracked.css").exists())
                digests.append(_source_digest(archived))
            self.assertNotEqual(*digests)
            self.assertEqual(style.read_text(), "owner edit")
            tree = subprocess.check_output([*git, "rev-parse", "HEAD^{tree}"], text=True).strip()
            for invalid in ("HEAD", revisions[0][:12], tree, "0" * 40):
                with self.subTest(revision=invalid), self.assertRaises(ValueError):
                    snapshot(repo, root, invalid)
