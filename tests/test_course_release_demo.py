import unittest
from unittest.mock import patch

from percept.course_release_demo import choose_treatment
from percept.course_release_report import required_paths


class CourseReleaseTreatmentTests(unittest.TestCase):
    def test_follow_the_recommended_stylesheet_change(self):
        choice = dict(status="recommend", selected=["raised"], missed={"native": ["reset"], "raised": [], "native-12": ["edit"]})
        self.assertEqual("raised", choose_treatment(choice))

    def test_choose_a_measured_alternative_when_native_wins_or_all_miss(self):
        missed = {"native": [], "native-12": ["reset", "edit"], "raised": ["edit"]}
        self.assertEqual("raised", choose_treatment(dict(status="recommend", selected=["native"], missed=missed)))
        missed["native"] = ["reset"]
        self.assertEqual("raised", choose_treatment(dict(status="unmet", selected=[], missed=missed)))
        missed["native-12"] = ["reset"]
        self.assertEqual("native-12", choose_treatment(dict(status="unmet", selected=[], missed=missed)))

    def test_inconclusive_choice_cannot_support_a_treatment(self):
        with self.assertRaisesRegex(ValueError, "comparable evidence"):
            choose_treatment(dict(status="inconclusive", selected=[], missed={"native-12": []}))

    def test_release_preserves_unestablished_priority_when_exercising_an_alternative(self):
        option = dict(name="Independent completion", scenario="clear-source", task="clear-source",
                      layout="source", side="baseline", profile="reference", rendering="default",
                      scan_strategy="coverage")
        choice = dict(conditions=[dict(required=True, condition="clear-design/default/reference/coverage",
                                       layouts={"raised": dict(met=False, first_read_looks=None)})])
        missed = dict(path=option, id="2-baseline:complete", established=False)
        with patch("percept.course_release_report.catalog", return_value=[missed]):
            document = required_paths({"application": "manual-course"}, choice, "raised")
        path, = document["paths"]
        self.assertEqual(path, dict(option, name="Clear all ticks (reference)"))
