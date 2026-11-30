import unittest

from percept.release_report import render


class ReleaseBriefTest(unittest.TestCase):
    def test_reports_first_divergence_and_later_required_outcome_separately(self):
        review = dict(
            name="Gallery <release>", application="sample", expected="application-revision",
            baseline_revision="a" * 40, current_revision="b" * 40, verdict="lost", exit_code=1, issues=[],
            paths=[dict(
                name="Restore the drawing", scenario="gallery", task="restore", layout="native",
                side="baseline", profile="reference", rendering="default", scan_strategy="coverage",
                status="lost", milestone="Drawing restored", issues=[],
                baseline_fixture_qualified=True, baseline_verified_success=True,
                current_fixture_qualified=True, current_verified_success=False,
                first_divergence=dict(description="First differing projected view, action or receipt.",
                                      baseline_href="baseline/index.html#pair-2-baseline-1",
                                      current_href="current/index.html#pair-1-baseline-1"),
                driving_milestones=[dict(label="Drawing restored", change="lost",
                                         baseline_href="baseline/index.html#pair-2-baseline-12",
                                         current_href="current/index.html#pair-1-baseline-41",
                                         baseline_verified=True, current_verified=False)],
            )],
        )
        html = render(review)
        self.assertIn("Gallery &lt;release&gt;", html)
        self.assertIn("Current</strong> · Fixture qualified · Independent policy verdict missed", html)
        divergence = html.split("<h3>First divergence</h3>")[1].split("<h3>Evidence for the required outcome</h3>")[0]
        self.assertIn('href="baseline/index.html#pair-2-baseline-1">Baseline step 1</a>', divergence)
        self.assertIn('href="current/index.html#pair-1-baseline-1">Current step 1</a>', divergence)
        evidence = html.split("<h3>Evidence for the required outcome</h3>")[1]
        self.assertIn('href="baseline/index.html#pair-2-baseline-12">Baseline step 12</a> (verified)', evidence)
        self.assertIn('href="current/index.html#pair-1-baseline-41">Current step 41</a> (unverified at episode end)',
                      evidence)
        self.assertIn('href="review.json"', html)

        review.update(verdict="inconclusive", issues=["Current suite qualification is incomplete."], exit_code=2)
        review["paths"][0].update(status="inconclusive", first_divergence=None, driving_milestones=[],
                                  current_fixture_qualified=False, current_verified_success=True,
                                  issues=["Current fixture did not qualify."])
        html = render(review)
        self.assertIn("Current fixture did not qualify.", html)
        self.assertIn("Current suite qualification is incomplete.", html)
        self.assertIn("Current</strong> · Fixture unqualified · Independent policy verdict passed", html)
        self.assertIn("Baseline</strong> · Fixture qualified · Independent policy verdict passed", html)
        self.assertNotIn("First divergence", html)
        self.assertNotIn("Required outcome lost", html)


if __name__ == "__main__":
    unittest.main()
