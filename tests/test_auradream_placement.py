"""Check qualification against actual CSS-pixel geometry reported by the browser worker."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from percept.auradream_tasks import SCENARIOS
from percept.core import ROOT
from percept.suite_matrix import _fixture_intact
from percept.suite_tasks import plan_cases


class PromptPlacementFixtureTests(unittest.TestCase):
    def test_reset_fallback_cannot_qualify_either_side_of_the_prompt_comparison(self):
        spec = plan_cases(["setup-prompt-undo"], catalog=SCENARIOS)[0]
        revision = "a" * 40
        envelope = dict(completed=True, interrupted=False, source_changed_during_run=False,
                        source=dict(pinned_archive_commit=revision, digest="b" * 64),
                        cleanup=dict(complete=True, browsers_closed=True, fixture_temporary_data_removed=True))
        summary = dict(completed=True, cleanup=dict(browser_closed=True, contexts_closed=True, controls_restored=True),
                       milestones=dict(no_persistent_write_requested=True, isolated_start_verified=True))
        with TemporaryDirectory() as tmp:
            for layout in (spec.task.baseline, spec.candidate):
                with self.subTest(layout=layout):
                    summary["layout"] = layout
                    summary["milestones"]["ordinary_undo_verified"] = False
                    self.assertFalse(_fixture_intact(envelope, summary, Path(tmp), spec, revision))
                    summary["milestones"]["ordinary_undo_verified"] = True
                    self.assertTrue(_fixture_intact(envelope, summary, Path(tmp), spec, revision))


@unittest.skipUnless(shutil.which("node"), "requires Node.js for the trusted worker")
class AuraDreamPlacementTests(unittest.TestCase):
    def qualified(self, inputs):
        script = """
const {placementProof} = require('./percept/auradream_capture.cjs');
const cases = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(args => placementProof(...args).qualified)));
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, input=json.dumps(inputs),
                                text=True, capture_output=True, check=True, timeout=10)
        return json.loads(result.stdout)

    def test_only_the_declared_location_and_size_qualify(self):
        viewport = dict(width=960, height=720)
        native = dict(x=662, y=620, width=280, height=37)
        upper_left = dict(native, x=153.59375, y=129.59375)
        offscreen = dict(native, y=1556)
        cases = [
            ("restore-first", native, upper_left, True, True),
            ("restore-first", native, dict(upper_left, y=1065.59375), False, False),
            ("restore-first", native, dict(upper_left, x=300), True, False),
            ("restore-first", native, dict(upper_left, width=270), True, False),
            ("restore-first", native, upper_left, False, False),
            ("restore-first", native, native, True, False),
            ("restore-first", offscreen, upper_left, True, True),
            ("native", offscreen, offscreen, False, True),
        ]
        inputs = [[layout, before, after, viewport, hit] for layout, before, after, hit, _ in cases]
        self.assertEqual(self.qualified(inputs), [expected for *_, expected in cases])

    def test_beside_prompt_qualifies_only_at_the_changed_fields_edge(self):
        viewport = dict(width=960, height=720)
        field = dict(x=20, y=80, width=310, height=100)
        native = dict(x=270, y=95, width=40, height=20)
        beside = dict(native, x=338, y=120)
        cases = [
            (beside, field, True, True),
            (native, field, True, False),
            (beside, dict(field, x=55), True, False),
            (dict(beside, y=80), field, True, False),
            (dict(beside, width=44), field, True, False),
            (beside, field, False, False),
            (beside, None, True, False),
        ]
        inputs = [["undo-beside-prompt", native, box, viewport, hit, anchor] for box, anchor, hit, _ in cases]
        self.assertEqual(self.qualified(inputs), [expected for *_, expected in cases])

    def test_both_thumbnail_captions_must_move_below_their_own_unchanged_images(self):
        script = """
const {proof} = require('./percept/auradream_captions.cjs');
const cases = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(args => proof(...args).qualified)));
"""
        order = ["Lighthouse", "Harbour"]
        before = [dict(id=i, caption=label, image=dict(x=x, y=100, width=160, height=160),
                       word=dict(x=x+12, y=110, width=72, height=17),
                       word_in_capture=True, clickable_image_in_capture=True)
                  for i, label, x in ((2, "Lighthouse", 20), (1, "Harbour", 196))]
        below = [dict(row, word=dict(row["word"], y=263)) for row in before]
        cases = [
            ("native", order, before, before),
            ("caption-below", order, before, below),
            ("caption-below", order, before, before),
            ("caption-below", order, before, [below[0], before[1]]),
            ("caption-below", order[::-1], before, below),
            ("caption-below", order, before, [below[0], dict(below[1], word=dict(below[1]["word"], x=35))]),
            ("caption-below", order, before, [below[0], dict(below[1], word_in_capture=False)]),
        ]
        result = subprocess.run(["node", "-e", script], cwd=ROOT, input=json.dumps(cases),
                                text=True, capture_output=True, check=True, timeout=10)
        self.assertEqual(json.loads(result.stdout), [True, True, False, False, False, False, False])
