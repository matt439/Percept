import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.core import ROOT
from percept.csv_wrap_report import render_report


class CsvWrapReportTest(unittest.TestCase):
    def test_acquired_template_and_missing_answer_link_to_portable_public_evidence(self):
        example = ROOT / "contracts" / "examples"
        step = {key: json.loads((example / f"{name}.illustrative.json").read_bytes())
                for key, name in (("view", "view"), ("action", "action"), ("receipt", "action-result"))}
        geometry = dict(words={word: {"y": 100} for word in ("set", "code", "collector", "number")},
                        guide_lines=1, lines=[{"width": 160, "text": "private guide wording"}],
                        template={"x": 8, "y": 124})
        run = dict(layout="entry-guidance", directory="private-path", fixture_qualified=True,
                   verified_success=False, treatment_reached=True, empty_collection_verified=True,
                   field_wrap=dict(qualified=True, actual=geometry, natural=geometry),
                   field_projection_step=1, milestones=[dict(label="Blank template label acquired",
                                                             verified=True, steps=[1])])
        condition = dict(rendering="default", profile="full", decision="Undecided.", qualified=True,
                         first_template_looks_delta=None, episodes=[run], reasons=[])
        matrix = dict(application_revision="a" * 40, qualified=True, unchanged_inputs=True, conditions=[condition])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            index = render_report(matrix, {run["directory"]: [step]}, root / "brief")
            moved = index.parent.rename(root / "relocated") / "index.html"
            page = moved.read_text(encoding="utf-8")
        self.assertIn('Blank template label acquired · <a href="#condition-1-entry-guidance-1">Step 1</a>', page)
        self.assertIn('id="condition-1-entry-guidance-1"', page)
        self.assertIn("Blank template identified in the answer · Unverified", page)
        self.assertIn("Fixture <strong>qualified</strong> · Independent policy verdict <strong>missed</strong>", page)
        self.assertNotIn("private-path", page)
        self.assertNotIn("private guide wording", page)
