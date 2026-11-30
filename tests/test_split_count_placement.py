from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.benchmark import save
from percept.split_count_placement import _compare_placements, _scene_receipt, _verify_wrap
from percept.split_count_scene import COUNTS, MODES, READERS
from percept.decklab import PIN


class SplitCountPlacementTests(unittest.TestCase):
    def test_gate_requires_count_and_apply_on_the_same_constrained_path(self):
        paths = [dict(profile="full", count_steps=[1], apply_steps=[1]),
                 dict(profile="reference", count_steps=[7, 8], apply_steps=[]),
                 dict(profile="narrow", count_steps=[], apply_steps=[14])]
        self.assertFalse(_compare_placements(dict(paths=paths)))
        paths[1]["apply_steps"] = [15]
        self.assertTrue(_compare_placements(dict(paths=paths)))

    def test_native_break_requires_consecutive_words_from_one_source(self):
        def line(words, first_index, y):
            return dict(source_node=4, font_css_px=16, words=[
                dict(text=w, box=dict(y=y), source_index=first_index + i) for i, w in enumerate(words)])
        capture = dict(text=[line(["zone.", "98"], 7, 55), line(["open", "slots"], 9, 77)])
        _verify_wrap(capture, 375)
        with self.assertRaisesRegex(ValueError, "line break"):
            _verify_wrap(capture, 393)
        capture["text"][1]["source_node"] = 5
        with self.assertRaisesRegex(ValueError, "line break"):
            _verify_wrap(capture, 375)
        capture["text"][1]["source_node"] = 4
        capture["text"][1]["words"][0]["source_index"] = 17
        with self.assertRaisesRegex(ValueError, "line break"):
            _verify_wrap(capture, 375)

    def test_gate_checks_scene_declaration_and_rebuilds_saved_outcomes(self):
        settings = dict(inputs_sha256={"percept/split_count_reader.py": "read"}, decklab_dependency_pin=PIN,
                        conditions=COUNTS, profiles=MODES, readers=list(READERS), scan="coverage", max_looks=40,
                        seed=0, start="viewport centre", viewport_css_px=[375, 852], text_scale=1, device_scale_factor=2)
        with TemporaryDirectory() as tmp, patch("percept.split_count_scene.input_hashes", return_value=settings["inputs_sha256"]):
            scene = Path(tmp)
            manifest = scene / "frozen-inputs.json"
            save(manifest, dict(settings, max_looks=80))
            with self.assertRaisesRegex(ValueError, "declaration"):
                _scene_receipt(scene)
            manifest.unlink()
            save(manifest, settings)
            save(scene / "captures.json", {})
            report = dict(scene_qualification=True, policy_checks_passed=True)
            save(scene / "summary.json", dict(report, inputs_unchanged=True, trials={}))
            with patch("percept.split_count_scene.compare", return_value=(dict(report, trials={"split": []}), {})):
                with self.assertRaisesRegex(ValueError, "did not qualify"):
                    _scene_receipt(scene)
