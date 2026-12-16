import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept import auradream
from percept.bin_caption_placement import cases, evidence_hashes, plan, replay
from percept.bin_return import trial_name


class BinCaptionPlacementTests(unittest.TestCase):
    def test_wheel_comparison_matches_strategies_per_layout_and_preserves_distinct_repeats(self):
        planned = cases("wheel-targets")
        names = [trial_name(case) for case in planned]
        self.assertEqual(len(set(names)), 10)
        for order in ("fixed", "farther"):
            for placement in ("overlay", "below"):
                pair = [c for c in planned if c["order"] == order and c["placement"] == placement and not c["repeat"]]
                self.assertCountEqual([c["strategy"] for c in pair], ["viewport-sweep-captions", "identified-thumbnail-wheel"])
                self.assertEqual({(c["comparison"], c["profile"], c["layout"]) for c in pair},
                                 {("wheel-targets", "reference", "previous")})
        self.assertCountEqual([trial_name(c) for c in planned if c["repeat"]],
                              [f"farther-{placement}-identified-thumbnail-wheel-repeat" for placement in ("overlay", "below")])

    def test_wheel_reacquisition_matches_strategies_per_layout_and_preserves_distinct_repeats(self):
        planned = cases("wheel-reacquisition")
        names = [trial_name(case) for case in planned]
        self.assertEqual(len(set(names)), 10)
        for order in ("fixed", "farther"):
            for placement in ("overlay", "below"):
                pair = [c for c in planned if c["order"] == order and c["placement"] == placement and not c["repeat"]]
                self.assertCountEqual([c["strategy"] for c in pair],
                                      ["identified-thumbnail-wheel", "reacquire-thumbnail-wheel"])
                self.assertEqual({(c["comparison"], c["profile"], c["layout"]) for c in pair},
                                 {("wheel-reacquisition", "reference", "previous")})
        self.assertCountEqual([trial_name(c) for c in planned if c["repeat"]],
                              [f"farther-{placement}-reacquire-thumbnail-wheel-repeat" for placement in ("overlay", "below")])
        self.assertEqual(plan("wheel-reacquisition")["comparison"], "wheel-reacquisition")

    def test_wheel_second_column_matches_strategies_per_layout_and_preserves_distinct_repeats(self):
        planned = cases("wheel-second-column")
        names = [trial_name(case) for case in planned]
        self.assertEqual(len(set(names)), 10)
        for order in ("fixed", "farther"):
            for placement in ("overlay", "below"):
                pair = [c for c in planned if c["order"] == order and c["placement"] == placement and not c["repeat"]]
                self.assertCountEqual([c["strategy"] for c in pair],
                                      ["reacquire-thumbnail-wheel", "second-column-wheel"])
                self.assertEqual({(c["comparison"], c["profile"], c["layout"]) for c in pair},
                                 {("wheel-second-column", "reference", "previous")})
        self.assertCountEqual([trial_name(c) for c in planned if c["repeat"]],
                              [f"farther-{placement}-second-column-wheel-repeat" for placement in ("overlay", "below")])
        self.assertEqual(plan("wheel-second-column")["comparison"], "wheel-second-column")

    def test_both_layouts_share_the_same_return_and_sweep(self):
        planned = cases()
        self.assertEqual({(c["layout"], c["profile"], c["strategy"]) for c in planned},
                         {("previous", "reference", "viewport-sweep-captions")})
        self.assertEqual([trial_name(case) for case in planned],
                         ["fixed-overlay", "fixed-below", "farther-overlay", "farther-below",
                          "fixed-overlay-repeat", "farther-overlay-repeat"])

    def test_offline_replay_rejects_a_changed_episode_before_export(self):
        with TemporaryDirectory() as temp:
            study = Path(temp)
            (study / "plan.json").write_text(json.dumps(plan()), encoding="utf-8")
            for case in cases():
                episode = study / "episodes" / trial_name(case)
                raw = episode / auradream.SUITE
                raw.mkdir(parents=True)
                for path in (episode / "run.json", raw / "suite-start.json", raw / "summary.json", raw / "policy-trace.json"):
                    path.write_text("{}", encoding="utf-8")
            (study / "evidence-sha256.json").write_text(json.dumps(evidence_hashes(study)), encoding="utf-8")
            (study / "episodes" / "farther-below" / auradream.SUITE / "summary.json").write_text('{"changed": true}')
            with self.assertRaisesRegex(ValueError, "raw episode evidence"):
                replay(study, study / "rebuilt")
            self.assertFalse((study / "rebuilt").exists())
