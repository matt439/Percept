from copy import deepcopy
from hashlib import sha256
from html.parser import HTMLParser
import unittest

from percept.history import compare_snapshots
from percept.history_report import render
from percept.release_review import review_paths, validate_requirements


BASE_REVISION = "a" * 40


def digest(text):
    return sha256(text.encode("ascii")).hexdigest()


def episode():
    """A four-step worked workflow; the target is first acquired on step 3."""
    return dict(
        scenario="recovery", task="restore", task_title="Restore edit", target_label="Recovery button", layout="native",
        layout_label="In the toolbar", side="baseline", profile="reference", rendering="default",
        scan_strategy="coverage", ordinal=1, fixture_qualified=True, policy_valid=True,
        comparable=True, verified_success=True,
        history_inputs=dict(
            version=1, application_revision=BASE_REVISION, application_source=digest("application"),
            fixture_version=digest("fixture"), evaluator_version=digest("evaluator"),
            policy_version=digest("policy"), projection_version=digest("projection"),
            toolchain=dict(browser="158", playwright="1.65", python="3.12", node="24"),
            rendering=dict(name="default", scale=1, viewport=dict(width=400, height=640, dpr=1),
                           root_font_css_px=16, fonts={"label": [16, 16]}),
            budgets=dict(actions_remaining=60, looks_remaining=40),
            fixture=digest("synthetic contents")),
        steps=[digest(action) for action in ("start", "apply", "read recovery", "stop")],
        evaluation_sha256=digest("verified recovery"), start_sha256=digest("matched start"),
        milestones=[
            dict(label="Edit applied", verified=True, steps=[2], citation_required=True),
            dict(label="Recovery read", verified=True, steps=[3], citation_required=True),
            dict(label="Edit restored", verified=True, steps=[4], citation_required=True),
        ],
        first_read_looks=2, first_read_step=3,
        displacement_css_px=dict(x=0, y=0), original_box=dict(x=40, y=80, width=70, height=30))


def snapshot(*episodes):
    return dict(application="sample", application_revision=BASE_REVISION,
                input_sha256={"percept/policy.py": digest("policy")},
                qualified_suite=True, unchanged_inputs=True, episodes=list(episodes))


def revision(old, sha, tree):
    updated = deepcopy(old)
    updated["application_revision"] = sha
    for row in updated["episodes"]:
        row["history_inputs"].update(application_revision=sha, application_source=digest(tree))
    return updated


def lose_recovery(row):
    row.update(verified_success=False, first_read_step=None, first_read_looks=None,
               evaluation_sha256=digest("never recovered"))
    row["steps"][2:] = [digest("searched to budget")]
    for milestone in row["milestones"][1:]:
        milestone.update(verified=False, steps=[])


class Brief(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.words = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs)["href"])

    def handle_data(self, data):
        self.words.append(data.strip())


class RegressionComparisonTest(unittest.TestCase):
    def setUp(self):
        self.baseline = snapshot(episode())

    def test_deterministic_repeat_preserves_full_trace_and_reading_count(self):
        result = compare_snapshots(self.baseline, deepcopy(self.baseline), "unchanged")
        [condition] = result["conditions"]
        self.assertTrue(condition["stable_repeat"])
        self.assertEqual([], condition["gained"])
        self.assertEqual([], condition["lost"])
        self.assertEqual([], condition["incompatibilities"])
        self.assertIsNone(condition["first_divergence"])
        self.assertEqual(0, condition["first_read_looks_delta"])

    def test_trace_drift_on_unchanged_revision_cannot_count_as_stable(self):
        repeat = deepcopy(self.baseline)
        repeat["episodes"][0]["steps"][2] = digest("different projected action")
        [condition] = compare_snapshots(self.baseline, repeat, "unchanged")["conditions"]
        self.assertFalse(condition["stable_repeat"])
        self.assertTrue(condition["first_divergence"]["baseline_href"].endswith("#pair-1-baseline-3"))
        self.assertTrue(condition["first_divergence"]["current_href"].endswith("#pair-1-baseline-3"))

    def test_recovery_condition_distinguishes_episodes_and_legacy_runs(self):
        interrupted = dict(episode(), recovery_condition="interrupted", ordinal=2)
        uninterrupted = dict(episode(), recovery_condition="uninterrupted", ordinal=3)
        old = snapshot(episode(), interrupted, uninterrupted)
        updated = revision(old, "b" * 40, "shifted recovery")
        del updated["episodes"][0]
        lose_recovery(updated["episodes"][0])
        result = compare_snapshots(old, updated, "application-revision")
        outcomes = {row.get("recovery_condition"): row["status"] for row in result["conditions"]}
        self.assertEqual({None: "inconclusive", "interrupted": "regression", "uninterrupted": "unchanged"}, outcomes)
        self.assertIn("coverage · interrupted", " ".join(Brief(render(result)).words))

    def test_lost_then_restored_milestones_have_cited_divergence_and_no_imputed_look_delta(self):
        broken = revision(self.baseline, "b" * 40, "shifted recovery")
        lose_recovery(broken["episodes"][0])
        restored = revision(self.baseline, "c" * 40, "application")

        lost = compare_snapshots(self.baseline, broken, "application-revision")["conditions"][0]
        self.assertEqual(["Recovery read", "Edit restored"], lost["lost"])
        self.assertEqual([], lost["gained"])
        self.assertIsNone(lost["first_read_looks_delta"])
        self.assertTrue(lost["first_divergence"]["baseline_href"].endswith("#pair-1-baseline-3"))
        self.assertTrue(lost["first_divergence"]["current_href"].endswith("#pair-1-baseline-3"))

        gained = compare_snapshots(broken, restored, "application-revision")["conditions"][0]
        self.assertEqual(lost["lost"], gained["gained"])
        self.assertEqual([], gained["lost"])
        self.assertIsNone(gained["first_read_looks_delta"])

    def test_shorter_episode_links_to_its_last_available_step(self):
        broken = revision(self.baseline, "b" * 40, "shorter workflow")
        lose_recovery(broken["episodes"][0])
        del broken["episodes"][0]["steps"][2:]
        [condition] = compare_snapshots(self.baseline, broken, "application-revision")["conditions"]
        divergence = condition["first_divergence"]
        self.assertTrue(divergence["baseline_href"].endswith("#pair-1-baseline-3"))
        self.assertTrue(divergence["current_href"].endswith("#pair-1-baseline-2"))

    def test_revision_change_does_not_excuse_policy_display_or_fixture_input_drift(self):
        changes = dict(
            evaluator_version=digest("new evaluator"), policy_version=digest("new policy"),
            projection_version=digest("new projection"), fixture_version=digest("changed fixture"),
            toolchain={"browser": "159"}, budgets={"actions_remaining": 60, "looks_remaining": 20},
            rendering={"name": "default", "scale": 1.25}, fixture=digest("different contents"),
        )
        for key, value in changes.items():
            with self.subTest(key=key):
                broken = revision(self.baseline, "b" * 40, "shifted recovery")
                row = broken["episodes"][0]
                row["history_inputs"][key] = value
                lose_recovery(row)
                [condition] = compare_snapshots(self.baseline, broken, "application-revision")["conditions"]
                self.assertTrue(condition["incompatibilities"], key)
                self.assertEqual([], condition["lost"])
                self.assertIsNone(condition["first_read_looks_delta"])

    def test_same_git_revision_with_unexplained_source_changes_is_incompatible(self):
        modified = revision(self.baseline, BASE_REVISION, "different source")
        [condition] = compare_snapshots(self.baseline, modified, "unchanged")["conditions"]
        self.assertTrue(condition["incompatibilities"])
        self.assertIsNone(condition["first_read_looks_delta"])

    def test_changed_harness_hash_prevents_attributing_a_loss_to_layout(self):
        modified = revision(self.baseline, "d" * 40, "new design")
        modified["input_sha256"]["percept/policy.py"] = digest("changed harness")
        lose_recovery(modified["episodes"][0])
        [condition] = compare_snapshots(self.baseline, modified, "application-revision")["conditions"]
        self.assertTrue(condition["incompatibilities"])
        self.assertEqual([], condition["lost"])

    def test_rerun_order_preserves_condition_identity_and_uses_each_replays_ordinal(self):
        first = episode()
        second = deepcopy(first)
        second.update(ordinal=2, profile="narrow")
        old = snapshot(first, second)
        updated = revision(old, "b" * 40, "shifted recovery")
        updated["episodes"].reverse()
        for ordinal, row in enumerate(updated["episodes"], 1):
            row["ordinal"] = ordinal
        lose_recovery(updated["episodes"][0])
        result = compare_snapshots(old, updated, "application-revision")
        changed = next(row for row in result["conditions"] if row["lost"])
        self.assertTrue(changed["first_divergence"]["baseline_href"].endswith("#pair-2-baseline-3"))
        self.assertTrue(changed["first_divergence"]["current_href"].endswith("#pair-1-baseline-3"))

    def test_different_design_wins_across_conditions_require_a_trade_off(self):
        narrow = episode()
        narrow.update(ordinal=2, profile="narrow")
        old = snapshot(episode(), narrow)
        updated = revision(old, "b" * 40, "moved recovery")
        lose_recovery(old["episodes"][1])
        lose_recovery(updated["episodes"][0])
        result = compare_snapshots(old, updated, "application-revision")
        self.assertEqual("trade-off", result["verdict"])
        self.assertEqual({"narrow": "improvement", "reference": "regression"},
                         {item["profile"]: item["status"] for item in result["conditions"]})

    def test_missing_condition_preserves_the_measured_loss_but_precludes_overall_advice(self):
        narrow = episode()
        narrow.update(ordinal=2, profile="narrow")
        old = snapshot(episode(), narrow)
        updated = revision(old, "b" * 40, "moved recovery")
        lose_recovery(updated["episodes"][0])
        del updated["episodes"][1]
        result = compare_snapshots(old, updated, "application-revision")
        self.assertEqual("inconclusive", result["verdict"])
        by_profile = {row["profile"]: row for row in result["conditions"]}
        self.assertEqual("regression", by_profile["reference"]["status"])
        self.assertEqual("inconclusive", by_profile["narrow"]["status"])
        self.assertTrue(by_profile["narrow"]["incompatibilities"])

    def test_unchanged_projections_can_have_a_supported_private_evaluator_difference(self):
        broken = revision(self.baseline, "b" * 40, "different recovery behavior")
        row = broken["episodes"][0]
        row.update(verified_success=False, evaluation_sha256=digest("edit still applied"))
        row["milestones"][-1].update(verified=False, steps=[])
        [condition] = compare_snapshots(self.baseline, broken, "application-revision")["conditions"]
        self.assertEqual("regression", condition["status"])
        self.assertEqual(["Edit restored"], condition["lost"])
        self.assertIn("evaluator", condition["first_divergence"]["description"].lower())
        self.assertTrue(condition["first_divergence"]["baseline_href"].endswith("#pair-1-baseline-4"))
        self.assertTrue(condition["first_divergence"]["current_href"].endswith("#pair-1-baseline-4"))

    def test_reading_cost_can_change_with_no_lost_task_or_milestone(self):
        moved = revision(self.baseline, "b" * 40, "moved recovery")
        row = moved["episodes"][0]
        row["steps"].insert(2, digest("one extra look"))
        row.update(first_read_step=4, first_read_looks=3)
        row["milestones"][1]["steps"] = [4]
        row["milestones"][2]["steps"] = [5]
        result = compare_snapshots(self.baseline, moved, "application-revision")
        [condition] = result["conditions"]
        self.assertEqual("unchanged", result["verdict"])
        self.assertEqual(1, condition["first_read_looks_delta"])
        self.assertEqual([], condition["lost"])
        self.assertEqual([], condition["gained"])

    def test_unqualified_fixture_is_separate_from_its_independent_policy_outcome(self):
        broken = revision(self.baseline, "b" * 40, "new revision")
        broken["qualified_suite"] = False
        broken["episodes"][0].update(fixture_qualified=False, comparable=False)
        [condition] = compare_snapshots(self.baseline, broken, "application-revision")["conditions"]
        self.assertTrue(condition["fixture_issues"])
        self.assertEqual([], condition["lost"])
        self.assertEqual([], condition["gained"])
        self.assertIsNone(condition["first_read_looks_delta"])

    def test_portable_brief_names_the_choice_condition_reversal_and_first_lost_evidence(self):
        broken = revision(self.baseline, "b" * 40, "moved recovery")
        row = broken["episodes"][0]
        row["original_box"]["y"] = 830
        lose_recovery(row)
        brief = Brief(render(compare_snapshots(self.baseline, broken, "application-revision")))
        text = " ".join(brief.words)
        for expected in ("Keep revision " + BASE_REVISION[:12], "Restore edit", "reference", "Recovery read",
                         "alternative", "Baseline", "Current", "Episode end", "unavailable",
                         "Recovery button", "(40, 80) CSS px, inside", "(40, 830) CSS px, below"):
            self.assertIn(expected, text)
        self.assertIn("baseline/index.html#pair-1-baseline-3", brief.links)
        self.assertIn("current/index.html#pair-1-baseline-3", brief.links)
        self.assertIn("baseline/index.html#pair-1-baseline-4", brief.links)
        for link in brief.links:
            self.assertTrue(link.startswith(("baseline/index.html", "current/index.html", "history.json")), link)

    def test_budget_control_visibly_explains_why_the_layout_choice_is_open(self):
        amended = deepcopy(self.baseline)
        amended["episodes"][0]["history_inputs"]["budgets"]["looks_remaining"] = 12
        report = compare_snapshots(self.baseline, amended, "unchanged")
        self.assertEqual("inconclusive", report["verdict"])
        words = " ".join(Brief(render(report)).words).lower()
        self.assertIn("budget", words)
        self.assertIn("changed", words)
        self.assertIn("choice open", words)
        self.assertNotIn("keep revision", words)


class RequiredPathsTest(unittest.TestCase):
    def setUp(self):
        self.original = snapshot(episode())
        self.path = dict(name="Recover in toolbar", scenario="recovery", task="restore", layout="native",
                         side="baseline", profile="reference", rendering="default", scan_strategy="coverage",
                         milestone="Edit restored")
        self.requirements = dict(name="Editing release", application="sample", paths=[self.path])

    def review(self, current, expected="application-revision"):
        return review_paths(self.original, current, expected, self.requirements)

    def test_preserved_path_reports_verified_citations_on_both_sides(self):
        review = self.review(self.original, "unchanged")
        self.assertEqual(("preserved", 0), (review["verdict"], review["exit_code"]))
        [row] = review["paths"]
        self.assertIsNone(row["first_divergence"])
        [witness] = row["driving_milestones"]
        self.assertEqual("baseline/index.html#pair-1-baseline-4", witness["baseline_href"])
        self.assertEqual("current/index.html#pair-1-baseline-4", witness["current_href"])
        self.assertEqual("preserved", witness["change"])

    def test_pure_trace_difference_is_visible_without_losing_the_release_path(self):
        changed = deepcopy(self.original)
        changed["episodes"][0]["steps"][0] = digest("different projected label")
        review = self.review(changed, "unchanged")
        self.assertEqual(("trace-changed", 0), (review["verdict"], review["exit_code"]))
        [row] = review["paths"]
        self.assertTrue(row["first_divergence"]["current_href"].endswith("-1"))
        self.assertTrue(row["driving_milestones"][0]["current_href"].endswith("-4"))
        changed["episodes"][0]["evaluation_sha256"] = digest("different evaluator record")
        review = self.review(changed, "unchanged")
        self.assertEqual(("inconclusive", 2), (review["verdict"], review["exit_code"]))

    def test_release_loss_is_scoped_to_required_outcome(self):
        changed = revision(self.original, "b" * 40, "regression")
        current = changed["episodes"][0]
        lose_recovery(current)
        current["steps"][0] = digest("different projected label")
        self.requirements["paths"].append(dict(self.path, name="Required on another route", layout="missing"))
        review = self.review(changed)
        self.assertEqual(("lost", 1), (review["verdict"], review["exit_code"]))
        loss, missing = review["paths"]
        self.assertTrue(loss["first_divergence"]["baseline_href"].endswith("-1"))
        [witness] = loss["driving_milestones"]
        self.assertTrue(witness["baseline_href"].endswith("-4"))
        self.assertTrue(witness["current_href"].endswith("-3"))
        self.assertFalse(witness["current_verified"])
        self.assertIn("missing-condition", missing["reason_codes"])
        self.requirements["paths"] = [dict(self.path, milestone="Edit applied")]
        self.assertEqual("trace-changed", self.review(changed)["verdict"])

    def test_unqualified_pair_and_changed_toolchain_cannot_establish_a_loss(self):
        changed = revision(self.original, "b" * 40, "regression")
        current = changed["episodes"][0]
        lose_recovery(current)
        current.update(comparable=False, pair_treatment_missing=True)
        review = self.review(changed)
        self.assertEqual(("inconclusive", 2), (review["verdict"], review["exit_code"]))
        self.assertIn("broken-fixture", review["paths"][0]["reason_codes"])
        self.assertIn("omitted the requested placement", " ".join(review["paths"][0]["issues"]))
        current.update(comparable=True, pair_treatment_missing=False)
        current["history_inputs"]["toolchain"]["node"] = "different"
        self.assertIn("incompatible-inputs", self.review(changed)["paths"][0]["reason_codes"])

    def test_policy_can_verify_completion_in_an_unqualified_fixture(self):
        changed = revision(self.original, "b" * 40, "omitted requested placement")
        changed["episodes"][0].update(fixture_qualified=False, comparable=False, pair_treatment_missing=True)
        [row] = self.review(changed)["paths"]
        self.assertEqual("inconclusive", row["status"])
        self.assertFalse(row["current_fixture_qualified"])
        self.assertTrue(row["current_verified_success"])
        self.assertTrue(row["driving_milestones"][0]["current_verified"])

    def test_unknown_milestone_absent_task_and_unestablished_baseline_remain_inconclusive(self):
        unknown = dict(self.path, milestone="Unknown milestone")
        other = dict(self.path, name="Other task", task="absent")
        self.requirements["paths"] = [unknown, other]
        review = self.review(self.original)
        self.assertEqual(["missing-milestone"], review["paths"][0]["reason_codes"])
        self.assertEqual(["missing-condition"], review["paths"][1]["reason_codes"])
        self.assertEqual("inconclusive", review["verdict"])
        self.requirements["paths"] = [self.path]
        restored = revision(self.original, "d" * 40, "restored")
        lose_recovery(self.original["episodes"][0])
        self.assertIn("baseline-unverified", self.review(restored)["paths"][0]["reason_codes"])
        restored["episodes"] = []
        self.assertIn("missing-condition", self.review(restored)["paths"][0]["reason_codes"])

    def test_requirements_refuse_empty_ambiguous_and_mistyped_selectors(self):
        for paths in ([], [self.path, self.path], [dict(self.path, strategey="other")],
                      [dict(self.path, name="  ")], [dict(self.path, side="other")],
                      [{k: v for k, v in self.path.items() if k != "task"}]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                validate_requirements(dict(self.requirements, paths=paths))

    def test_independent_completion_uses_final_step_when_no_milestone_is_named(self):
        self.path.pop("milestone")
        changed = revision(self.original, "e" * 40, "completion lost")
        changed["episodes"][0]["verified_success"] = False
        [row] = self.review(changed)["paths"]
        self.assertEqual("lost", row["status"])
        [outcome] = row["driving_milestones"]
        self.assertEqual("Independent completion", outcome["label"])
        self.assertTrue(outcome["current_href"].endswith("-4"))


if __name__ == "__main__":
    unittest.main()
