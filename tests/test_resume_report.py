from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.demo import BASELINE, Synthetic, run
from percept.resume_report import PLACEMENTS, SEARCHES, _advice, _difference, write_resume_report


def episode(profile, strategy, condition, restored):
    # The report gets task-author-verified milestones. A short projected trace suffices to
    # exercise public-schema validation, citation addressing and exclusion of raw fields.
    steps = run(Synthetic("near"), BASELINE, full_view=True)["trace"]
    steps[0]["local_diagnostics"] = "private fixture path"
    notice = condition != "uninterrupted"
    return dict(profile=profile, strategy=strategy, condition=condition, qualified=True,
                verified_success=restored, first_read_step=3 if restored else None,
                first_read_looks=0 if restored else None, steps=steps,
                milestones=[dict(label="Original editor restored", verified=restored,
                                 steps=[3] if restored else [])],
                recovery=dict(checkpoint_step=1, modal_step=2 if notice else None,
                              first_resume_step=2 if notice else None, dismiss_step=2 if notice else None,
                              resume_step=3 if notice else 2,
                              phase_looks=dict(through_apply=0, on_notice=0, after_dismiss=0)))


class Anchors(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.ids = []
        self.links = []
        self.feed(raw)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])


class ResumeReportTest(unittest.TestCase):
    def setUp(self):
        self.index = {(*search, condition): episode(*search, condition, search[0] == "full")
                      for search in SEARCHES for condition in PLACEMENTS}
        self.matrix = dict(qualified=True, omitted_placement_rejected=True, episodes=list(self.index.values()),
                           plan=dict(decision_rule="Prefer gaining a verified recovery while preserving others."))
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "report"

    def recover(self, search, condition):
        row = self.index["reference", search, condition]
        row["milestones"][0].update(verified=True, steps=[3])
        row.update(first_read_step=3, first_read_looks=0)
        # The slot-answer verdict remains false, even though the original editor was restored.

    def test_design_uses_gained_and_lost_editor_recovery_by_search(self):
        self.assertIn("Neither reference search", _advice(self.index, True))
        self.recover("coverage", "apply-point")
        self.assertIn("Place Resume at the preceding Apply point", _advice(self.index, True))
        self.recover("top-to-bottom", "interrupted")
        advice = _advice(self.index, True)
        self.assertIn("Resume at Apply preserves recovery for reference outward search", advice)
        self.assertIn("Centered Resume preserves recovery for reference top-to-bottom search", advice)

    def test_equal_recovery_with_reference_pass_keeps_centered(self):
        self.recover("coverage", "interrupted")
        self.assertIn("Moving it loses verified editor recovery", _advice(self.index, True))
        self.recover("coverage", "apply-point")
        self.assertIn("Editor recovery ties", _advice(self.index, True))
        del self.index["full", "coverage", "uninterrupted"]
        self.assertIn("Decision open", _advice(self.index, True))

    def test_one_sided_readings_and_unqualified_placement_limit_advice(self):
        self.assertIn("paired difference unavailable", _difference(None, 1, "Resume", "from notice onset"))
        self.assertIn("22 fewer looks", _difference(23, 1, "Resume", "from notice onset"))
        self.recover("coverage", "apply-point")
        self.matrix["omitted_placement_rejected"] = False
        raw = write_resume_report(self.matrix, self.output).read_text("utf-8")
        self.assertIn("Decision open", raw)
        self.assertIn("omitted-placement check is unverified", raw)
        self.assertNotIn("Resume at Apply used", raw)

    def test_missing_dismissal_links_the_last_step_and_all_citations_travel(self):
        row = self.index["reference", "coverage", "apply-point"]
        row["recovery"].update(first_resume_step=None, dismiss_step=None, resume_step=None)
        page = write_resume_report(self.matrix, self.output)
        moved = page.rename(self.output.parent / "moved.html")
        raw = moved.read_text("utf-8")
        anchors = Anchors(raw)
        self.assertIn("Notice stayed open", raw)
        self.assertIn("on the notice through episode end", raw)
        decision = raw.split('<section id="decisions">')[1].split("</section>")[0]
        self.assertIn("reference outward search dismissed centered Resume", decision)
        self.assertIn('href="#reference-coverage-interrupted-2"', decision)
        self.assertIn('it ended on the notice (<a href="#reference-coverage-apply-point-3"', decision)
        self.assertIn("First Resume reading · paired difference unavailable", raw)
        self.assertNotIn("private fixture path", raw)
        self.assertEqual(len(anchors.ids), len(set(anchors.ids)))
        self.assertTrue(all(href.startswith("#") and href[1:] in anchors.ids for href in anchors.links))
        self.assertIn("#reference-coverage-apply-point-3", anchors.links)

    def test_private_projected_field_and_wrong_citation_cannot_be_exported(self):
        for change in ("private", "citation", "count"):
            with self.subTest(change=change):
                matrix = deepcopy(self.matrix)
                row = matrix["episodes"][0]
                if change == "private":
                    row["steps"][0]["view"]["inner_selector"] = "private"
                elif change == "citation":
                    row["recovery"]["dismiss_step"] = 27
                else:
                    row["recovery"]["phase_looks"]["on_notice"] = 1
                with self.assertRaises(ValueError):
                    write_resume_report(matrix, self.output)
                self.assertFalse(self.output.exists())
