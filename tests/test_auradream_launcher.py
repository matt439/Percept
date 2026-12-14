"""Pinned app sources and fixture-owned paths must not follow the user's worktree."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.auradream import RUNTIME_PATHS, _archive, _environment, _source_digest, argument_parser, run_episode
from percept.auradream_tasks import SCENARIOS
from percept.suite_tasks import plan_cases


class AuraDreamLauncherTests(unittest.TestCase):
    def test_caption_activation_uses_the_same_plain_baseline_at_each_image_order(self):
        designs = ("gallery-caption-action", "gallery-caption-action-reversed")
        cases = plan_cases(designs, catalog=SCENARIOS)
        self.assertCountEqual([(c.task.id, c.profile) for c in cases],
                              [(task, p) for task in designs for p in ("reference", "full")])
        for case in cases:
            self.assertEqual((case.task.baseline, case.candidate, case.rendering, case.strategy),
                             ("caption-below", "caption-action", "default", "coverage"))
        with patch("percept.auradream.run_fixture", return_value=0) as fixture:
            for task, layout in ((designs[0], "caption-below"), ("gallery-captions", "native")):
                args = argument_parser().parse_args(["--auradream", ".", "--output", "unused", "--task", task,
                                                     "--policy", "reference"])
                self.assertEqual(0, run_episode(args))
                self.assertEqual(fixture.call_args.args[0].layout, layout)

    def test_recovery_condition_requires_an_ordinary_gallery_task(self):
        with TemporaryDirectory() as tmp:
            options = ["--auradream", tmp, "--output", str(Path(tmp).with_name("unused-fixture-output")),
                       "--policy", "full", "--recovery-condition", "interrupted"]
            for task_options in (["--task", "setup-recovery"], ["--task", "gallery-restore", "--conformance"]):
                with self.subTest(task_options=task_options):
                    args = argument_parser().parse_args([*options, *task_options])
                    with self.assertRaisesRegex(ValueError, "deterministic gallery-restore"):
                        run_episode(args)

    def test_caption_searches_share_the_same_fixture_tasks_and_layouts_in_both_orders(self):
        names = ("gallery-caption-search", "gallery-caption-search-reversed")
        cases = plan_cases(names, catalog=SCENARIOS)
        expected = {(task, strategy) for task in ("gallery-caption-action", "gallery-caption-action-reversed")
                    for strategy in ("coverage", "caption-row")}
        self.assertCountEqual([(c.task.id, c.strategy) for c in cases], expected)
        with patch("percept.auradream.run_fixture", return_value=0):
            for case in cases:
                self.assertEqual((case.profile, case.rendering, case.task.baseline, case.candidate),
                                 ("reference", "default", "caption-below", "caption-action"))
                args = argument_parser().parse_args(["--auradream", ".", "--output", "unused", "--task",
                                                     case.task.id, "--scan-strategy", case.strategy, "--policy",
                                                     case.profile, "--layout", case.candidate, "--max-looks", "40"])
                self.assertEqual(0, run_episode(args))

    def test_row_placement_reuses_original_layouts_and_keeps_coverage_scenarios_replayable(self):
        names = ("gallery-caption-row-placement", "gallery-caption-row-placement-reversed")
        original = ("gallery-captions", "gallery-captions-reversed")
        cases = plan_cases(names, catalog=SCENARIOS)
        self.assertEqual([(c.task.id, c.task.baseline, c.candidate, c.strategy, c.profile, c.rendering)
                          for c in cases], [(task, "native", "caption-below", "caption-row", "reference", "default")
                                           for task in original])
        self.assertCountEqual([(c.task.id, c.strategy, c.profile) for c in plan_cases(original, catalog=SCENARIOS)],
                              [(task, "coverage", profile) for task in original for profile in ("reference", "full")])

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
