from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from percept.suite import main


class SuiteCommandsTest(TestCase):
    def output(self, *args):
        result = StringIO()
        with redirect_stdout(result):
            self.assertEqual(main(args), 0)
        return result.getvalue()

    def test_single_pair_preview_needs_no_checkout(self):
        preview = self.output("preview", "--scenario", "csv-guidance", "--profile", "reference",
                              "--rendering", "default", "--strategy", "coverage")
        self.assertIn("2 fresh fixtures", preview)
        self.assertIn("native / entry-guidance", preview)
        self.assertIn("reference", preview)

    def test_second_application_catalog_and_selection(self):
        catalog = self.output("list", "--app", "auradream")
        self.assertIn("gallery-restore", catalog)
        self.assertIn("setup-recovery", catalog)
        self.assertNotIn("Commander", catalog)
        preview = self.output("preview", "--app", "auradream", "--scenario", "gallery-restore",
                              "--profile", "reference")
        self.assertIn("2 fresh fixtures", preview)
        self.assertIn("native / restore-first", preview)

    def test_selecting_a_control_twice_only_plans_two_episodes(self):
        preview = self.output("preview", "--scenario", "unchanged-control", "--scenario", "unchanged-control")
        self.assertIn("2 fresh fixtures", preview)
        self.assertEqual(preview.count("native / native"), 1)

    def test_gallery_caption_controls_are_scoped_to_their_experiment(self):
        preview = self.output("preview", "--app", "auradream", "--scenario", "gallery-captions",
                              "--scenario", "gallery-captions-reversed", "--controls")
        self.assertIn("6 matched pairs, 12 fresh fixtures", preview)
        self.assertIn("gallery-captions-unchanged", preview)
        self.assertNotIn("gallery-captions-broken",
                         self.output("preview", "--app", "auradream", "--scenario", "gallery-restore", "--controls"))

    def test_each_recovery_comparison_selects_its_own_controls(self):
        for app, scenario, count in (("decklab", "undo-routes", 14), ("auradream", "gallery-routes", 4),
                                     ("auradream", "gallery-routes-640", 6)):
            preview = self.output("preview", "--app", app, "--scenario", scenario, "--controls")
            self.assertIn(f"{count} matched pairs, {2 * count} fresh fixtures", preview)
            self.assertIn(f"{scenario}-unchanged", preview)
            self.assertIn(f"{scenario}-broken", preview)
            self.assertNotIn("unchanged-control", preview)
            self.assertNotIn(f"{scenario}-broken", self.output("preview", "--app", app, "--controls"))

    def test_replay_uses_only_the_saved_matrix(self):
        with patch("percept.suite_report.write_report", return_value="moved/index.html") as export:
            self.assertIn("moved/index.html", self.output("replay", "saved/matrix.json", "--output", "moved"))
        matrix, destination = export.call_args.args
        self.assertEqual(matrix.as_posix(), "saved/matrix.json")
        self.assertEqual(destination.as_posix(), "moved")
