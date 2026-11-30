import json
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.benchmark_report import write_report
from percept.core import ROOT


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if "id" in attrs:
            self.targets.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])


class BenchmarkReportTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "initial"
        self.component = self.out / "focus"
        self.component.mkdir(parents=True)
        samples = ROOT / "contracts" / "examples"

        def load(name):
            return json.loads((samples / f"{name}.illustrative.json").read_bytes())

        self.first = dict(view=load("view"), action=load("action"), receipt=load("action-result"))
        self.second = dict(view=load("view-next"), action=load("action-stop"), receipt=load("action-result"))
        self.second["action"].update(action_id="action-00000002", view_id=self.second["view"]["view_id"], evidence=[])
        self.second["receipt"].update(action_id=self.second["action"]["action_id"],
                                      view_id=self.second["view"]["view_id"], new_view_id=None)
        self.finding = dict(condition="baseline", outcome="restored", explanation="focus returned",
                            trace=["baseline", "keyboard"], step=2)
        self.report = dict(scene_qualification=True, policy_checks_passed=True, browser_version="123",
                           findings=[self.finding], trusted_selector="#secret-fixture-state")

    def render(self, suite=None):
        (self.component / "projected-traces.json").write_text(json.dumps(
            {"baseline": {"keyboard": [self.first, self.second], "not-cited": ["secret capture"]}}),
            encoding="utf-8")
        return write_report(self.out, {"focus": self.report}, suite=suite)

    def test_portable_links_and_projection_boundary(self):
        self.report["findings"].append({**self.finding, "condition": "reversal", "step": 1})
        self.first["view"]["observed_regions"][0]["observed_text_chunks"] = ["</pre><script>inert</script>"]
        self.first["trusted_selector"] = self.report["trusted_selector"]
        self.finding["explanation"] = '<iframe src="https://example.invalid">'
        moved = self.render().rename(self.out.parent / "standalone.html")
        raw = moved.read_text(encoding="utf-8")
        parser = Anchors()
        parser.feed(raw)
        self.assertNotIn("script", parser.tags)
        self.assertNotIn("iframe", parser.tags)
        self.assertIn("&lt;script&gt;inert&lt;/script&gt;", raw)
        self.assertNotIn(self.report["trusted_selector"], raw)
        self.assertNotIn("secret capture", raw)
        self.assertIn("Independent policy checks <strong>passed</strong>", raw)
        self.assertEqual(len(parser.targets), len(set(parser.targets)))
        self.assertGreaterEqual(len(parser.links), 6)
        self.assertTrue(all(link.startswith("#") and link[1:] in parser.targets for link in parser.links))
        self.assertIn('<a href="#component-1-run-1-2">Next step</a>', raw)
        self.assertIn('<a href="#component-1-run-1-1">Previous step</a>', raw)

    def test_unqualified_findings_are_inconclusive_even_when_policy_checks_pass(self):
        self.report.update(scene_qualification=False, findings=[])
        page = self.render().read_text(encoding="utf-8")
        self.assertIn("Inconclusive. The fixture did not qualify.", page)
        self.assertIn("Independent policy checks <strong>passed</strong>", page)

    def test_citations_cannot_resolve_to_invalid_or_absent_steps(self):
        for reference in ({"trace": []}, {"trace": ["unavailable"]}, {"step": True}, {"step": 3}):
            with self.subTest(reference=reference):
                self.report["findings"] = [{**self.finding, **reference}]
                with self.assertRaisesRegex(ValueError, "Cannot export focus"):
                    self.render()
                self.assertFalse((self.out / "index.html").exists())

    def test_private_receipt_or_discontinuous_view_fails_export(self):
        self.second["receipt"]["oracle"] = True
        with self.assertRaisesRegex(ValueError, "Invalid or discontinuous"):
            self.render()
        del self.second["receipt"]["oracle"]
        self.first["receipt"]["new_view_id"] = self.first["view"]["view_id"]
        with self.assertRaisesRegex(ValueError, "Invalid or discontinuous"):
            self.render()

    def test_summary_links_to_measurements_and_suppresses_unqualified_interpretation(self):
        comparison = dict(condition="Reference · keyboard", original="2 tabs", changed="3 tabs", restored="2 tabs",
                          effect="An extra <stop>.", reversal="Original order restored.")
        self.report["comparisons"] = [comparison]
        page = self.render().read_text(encoding="utf-8")
        self.assertLess(page.index("Planted changes"), page.index("Fixture qualification"))
        self.assertIn('<a href="#component-1">focus</a>', page)
        self.assertIn("2 tabs → 3 tabs → 2 tabs", page)
        self.assertIn("An extra &lt;stop&gt;.", page)
        self.assertIn("Original order restored.", page)
        for key in ("scene_qualification", "policy_checks_passed"):
            with self.subTest(key=key):
                self.report[key] = False
                page = self.render().read_text(encoding="utf-8")
                self.assertIn("<td><strong>Inconclusive</strong></td>", page)
                self.assertNotIn("Original order restored.", page)
                self.assertIn("2 tabs → 3 tabs → 2 tabs", page)
                self.report[key] = True

    def test_suite_exposes_unstable_mixed_and_development_runs(self):
        suite = dict(benchmark_verified=True, stable_inputs=True, held_back_status="Measured with frozen inputs",
                     browser_versions=["123"], development_only=False)
        page = self.render(suite).read_text(encoding="utf-8")
        self.assertIn("<h2>Benchmark verified</h2>", page)
        self.assertIn("Held-back variant · Measured with frozen inputs", page)
        self.assertNotIn("Planted changes", page)
        suite.update(benchmark_verified=False, stable_inputs=False, development_only=True,
                     browser_versions=["123", "321"], held_back_status="Skipped")
        page = self.render(suite).read_text(encoding="utf-8")
        self.assertIn("<h2>Benchmark verification incomplete</h2>", page)
        self.assertIn("Development-only run.", page)
        self.assertIn("Mixed browser versions.", page)
        self.assertIn("Benchmark inputs changed during the run.", page)

    def test_search_pair_metrics_stay_separate_from_planted_changes(self):
        self.report["layout_pairs"] = {"search": {"looks_to_first_undo": 2}}
        page = self.render().read_text(encoding="utf-8")
        self.assertNotIn("Planted changes", page)
        self.assertIn("focus returned", page)
