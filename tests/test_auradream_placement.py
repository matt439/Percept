"""Check qualification against actual CSS-pixel geometry reported by the browser worker."""
import json
import shutil
import subprocess
import unittest

from percept.core import ROOT


@unittest.skipUnless(shutil.which("node"), "requires Node.js for the trusted worker")
class AuraDreamPlacementTests(unittest.TestCase):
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
        script = """
const {placementProof} = require('./percept/auradream_capture.cjs');
const cases = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(args => placementProof(...args).qualified)));
"""
        inputs = [[layout, before, after, viewport, hit] for layout, before, after, hit, _ in cases]
        result = subprocess.run(["node", "-e", script], cwd=ROOT, input=json.dumps(inputs),
                                text=True, capture_output=True, check=True, timeout=10)
        self.assertEqual(json.loads(result.stdout), [expected for *_, expected in cases])
