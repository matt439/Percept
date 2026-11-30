"""Pinned app sources and fixture-owned paths must not follow the user's worktree."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.auradream import RUNTIME_PATHS, _archive, _environment, _source_digest, argument_parser, run_episode


class AuraDreamLauncherTests(unittest.TestCase):
    def test_recovery_condition_requires_an_ordinary_gallery_task(self):
        with TemporaryDirectory() as tmp:
            options = ["--auradream", tmp, "--output", str(Path(tmp).with_name("unused-fixture-output")),
                       "--policy", "full", "--recovery-condition", "interrupted"]
            for task_options in (["--task", "setup-recovery"], ["--task", "gallery-restore", "--conformance"]):
                with self.subTest(task_options=task_options):
                    args = argument_parser().parse_args([*options, *task_options])
                    with self.assertRaisesRegex(ValueError, "deterministic gallery-restore"):
                        run_episode(args)

    def test_archive_uses_pinned_bytes_and_measures_changes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, scratch = root / "repo", root / "scratch"
            repo.mkdir()
            scratch.mkdir()
            git = ["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid"]
            subprocess.run([*git, "init", "--quiet"], check=True)
            for name in RUNTIME_PATHS:
                path = repo / name
                if name in ("web", "backend"):
                    path = path / "fixture.txt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture", encoding="utf-8")
            tracked = repo / "web" / "style.css"
            tracked.write_text("body {}", encoding="utf-8")
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "--quiet", "-m", "fixture"], check=True)
            commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
            tree = subprocess.check_output([*git, "rev-parse", "HEAD^{tree}"], text=True).strip()
            tracked.write_text("unsaved owner edit", encoding="utf-8")
            (repo / "auradream.db").write_bytes(b"outside fixture")
            snapshot, pinned_tree = _archive(repo, commit, scratch)
            self.assertEqual(pinned_tree, tree)
            self.assertEqual((snapshot / "web" / "style.css").read_text(encoding="utf-8"), "body {}")
            self.assertFalse((snapshot / "auradream.db").exists())
            before = _source_digest(snapshot)
            (snapshot / "web" / "style.css").write_text("different", encoding="utf-8")
            self.assertNotEqual(before, _source_digest(snapshot))
            self.assertEqual(tracked.read_text(encoding="utf-8"), "unsaved owner edit")
            with self.assertRaisesRegex(ValueError, "full lowercase"):
                _archive(repo, "HEAD", scratch)

    def test_live_data_credentials_and_cache_environment_is_not_inherited(self):
        with TemporaryDirectory() as tmp, patch.object(os, "environ", {**os.environ,
                "AURADREAM_DB_PATH": "live.db", "AURADREAM_BUNDLES_DIR": "live",
                "AURADREAM_PASSCODE": "test-only", "HF_HOME": "real-models", "PYTHONPATH": "other"}):
            env = _environment(Path(tmp))
            for key in ("AURADREAM_DB_PATH", "AURADREAM_BUNDLES_DIR", "AURADREAM_PASSCODE", "HF_HOME", "PYTHONPATH"):
                self.assertNotIn(key, env)
            self.assertEqual(env["HF_HUB_OFFLINE"], "1")
            for key in ("HOME", "USERPROFILE", "TEMP", "TMPDIR", "LOCALAPPDATA"):
                self.assertTrue(Path(env[key]).resolve().is_relative_to(Path(tmp).resolve()))


if __name__ == "__main__":
    unittest.main()
