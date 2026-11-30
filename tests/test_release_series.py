from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.history_store import save_baseline
from percept.release_series import write_series


def snapshot(commit, *, lost=(), unqualified=()):
    episodes = []
    for ordinal, profile in enumerate(("reference", "full"), 1):
        success = profile not in lost
        qualified = profile not in unqualified
        episodes.append(dict(
            scenario="edit", task="restore", task_title="Restore edit", target_label="Restore",
            layout="native", layout_label="In the toolbar", side="baseline",
            profile=profile, rendering="default", scan_strategy="coverage", ordinal=ordinal,
            fixture_qualified=qualified, comparable=qualified, policy_valid=True,
            verified_success=success, first_read_step=1 if success else None,
            first_read_looks=0 if success else None, milestones=[], original_box=None,
            displacement_css_px=None, start_sha256="initial state", evaluation_sha256=str(success),
            steps=["read", "restored"] if success else ["searched", "stopped"],
            history_inputs=dict(version=1, application_revision=commit, application_source=commit,
                                fixture_version="fixed", evaluator_version="fixed", policy_version="fixed",
                                projection_version="fixed", toolchain="fixed", rendering="default",
                                budgets={"looks_remaining": 40}, fixture="initial state")))
    return dict(application="example", application_revision=commit, qualified_suite=not unqualified,
                input_sha256={"policy": "a" * 64}, unchanged_inputs=True, episodes=episodes)


class OrderedReleaseReviewTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / "baselines"
        self.output = self.root / "brief"
        self.replay = "".join(f'<p id="pair-{pair}-baseline-{step}">Projected step {step}</p>'
                              for pair in (1, 2) for step in (1, 2, 3))
        self.saved = {}
        self.entries = []
        self.requirements = dict(name="Preserve recovery", application="example", paths=[
            dict(name=profile, scenario="edit", task="restore", layout="native", side="baseline",
                 profile=profile, rendering="default", scan_strategy="coverage")
            for profile in ("reference", "full")])

    def baseline(self, **conditions):
        source = self.root / "baseline.html"
        source.write_text(self.replay, encoding="utf-8")
        data = snapshot("a" * 40, **conditions)
        data["replay_sha256"] = sha256(source.read_bytes()).hexdigest()
        return save_baseline(self.store, "accepted", data, source)

    def measure(self, digit, *, measured_digit=None, **conditions):
        path = self.root / digit / "matrix.json"
        path.parent.mkdir()
        data = snapshot((measured_digit or digit) * 40, **conditions)
        path.write_text(json.dumps(data), encoding="utf-8")
        self.saved[path] = data
        self.entries.append(dict(label=f"Build <{digit}>", revision=digit * 40,
                                 matrix=path.relative_to(self.root).as_posix()))

    def review(self):
        manifest = self.root / "revisions.json"
        manifest.write_text(json.dumps(dict(revisions=self.entries)), encoding="utf-8")

        def build(path, output, **kwargs):
            output.mkdir(parents=True, exist_ok=True)
            (output / "index.html").write_text(self.replay, encoding="utf-8")
            return self.saved[Path(path).resolve()]

        with patch("percept.release_series.build_snapshot", side_effect=build):
            return write_series(manifest, self.store, "accepted", self.requirements, self.output)

    def test_loss_recovery_relapse_bound_their_own_gaps_and_link_to_movable_evidence(self):
        entry = self.baseline()
        originals = {p.name: p.read_bytes() for p in entry.iterdir()}
        self.measure("8")
        self.entries.append(dict(revision="7" * 40, matrix=None))
        self.measure("6", lost=["reference"])
        self.measure("5", lost=["reference"])
        self.measure("4")
        self.measure("3", lost=["reference"], unqualified=["reference"])
        self.measure("2", lost=["reference"])
        report = self.review()
        paths = {path["name"]: path for path in report["paths"]}
        reference = paths["reference"]
        self.assertEqual(("lost", 1), (report["verdict"], report["exit_code"]))
        self.assertEqual(["a", "8", "7", "6", "5", "4", "3", "2"],
                         [row["revision"][0] for row in reference["observations"]])
        self.assertEqual([
            ("loss", "8", "6", ["7"]), ("recovery", "5", "4", []), ("relapse", "4", "2", ["3"]),
        ], [(row["kind"], row["from_revision"][0], row["to_revision"][0],
             [pin[0] for pin in row["unmeasured_revisions"]]) for row in reference["transitions"]])
        self.assertEqual([], paths["full"]["transitions"])
        self.assertEqual("preserved", paths["full"]["observations"][-2]["status"])
        full_gaps = paths["full"]["unmeasured_intervals"]
        self.assertEqual([dict(after_revision="8" * 40, before_revision="6" * 40, revisions=["7" * 40])],
                         full_gaps)
        self.assertEqual(originals, {p.name: p.read_bytes() for p in entry.iterdir()})

        moved = self.output.rename(self.root / "relocated brief")
        html = (moved / "index.html").read_text(encoding="utf-8")
        self.assertIn("Build &lt;6&gt;", html)
        self.assertNotIn(str(self.root), html)
        for row in reference["observations"]:
            if row["status"] in ("preserved", "lost"):
                self.assertTrue(row["evidence"], row)
                for witness in row["evidence"]:
                    file, anchor = witness["href"].split("#")
                    target = (moved / file).resolve()
                    self.assertTrue(target.is_relative_to(moved.resolve()))
                    self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf-8"))

    def test_never_established_baseline_path_cannot_gain_or_lose_release_readiness(self):
        self.baseline(lost=["reference"])
        self.measure("1")
        self.measure("2", lost=["reference"])
        report = self.review()
        reference = next(path for path in report["paths"] if path["name"] == "reference")
        self.assertEqual(("inconclusive", 2), (report["verdict"], report["exit_code"]))
        self.assertEqual([], reference["transitions"])
        self.assertTrue(all(row["status"] == "inconclusive" for row in reference["observations"]))
        self.assertEqual([dict(after_revision=None, before_revision=None,
                               revisions=["a" * 40, "1" * 40, "2" * 40])], reference["unmeasured_intervals"])

    def test_matrix_for_different_commit_is_a_gap_and_an_unmeasured_tail_stays_inconclusive(self):
        self.baseline()
        self.measure("1", measured_digit="f", lost=["reference"])
        self.measure("2", lost=["reference"])
        self.entries.append(dict(revision="3" * 40, matrix=None))
        report = self.review()
        reference = next(path for path in report["paths"] if path["name"] == "reference")
        self.assertEqual(("inconclusive", 2), (report["verdict"], report["exit_code"]))
        first = reference["observations"][1]
        self.assertEqual("inconclusive", first["status"])
        self.assertTrue(first["issues"])
        self.assertFalse(first["evidence"])
        [loss] = reference["transitions"]
        self.assertEqual(("loss", "a" * 40, "2" * 40, ["1" * 40]),
                         (loss["kind"], loss["from_revision"], loss["to_revision"], loss["unmeasured_revisions"]))

    def test_cost_only_loss_links_the_late_reading_and_independent_completion(self):
        self.baseline()
        self.requirements["paths"][0]["max_first_read_looks"] = 0
        self.measure("1")
        row = self.saved[self.root / "1/matrix.json"]["episodes"][0]
        row.update(steps=["look", "read", "restored"], first_read_step=2, first_read_looks=1)
        report = self.review()
        reference = next(path for path in report["paths"] if path["name"] == "reference")
        self.assertEqual(("lost", 1), (report["verdict"], report["exit_code"]))
        self.assertEqual(["loss"], [t["kind"] for t in reference["transitions"]])
        last = reference["observations"][-1]
        self.assertEqual("lost", last["status"])
        cited_steps = {w["href"].split("#")[1] for w in last["evidence"]}
        self.assertTrue({"pair-1-baseline-2", "pair-1-baseline-3"} <= cited_steps)


if __name__ == "__main__":
    unittest.main()
