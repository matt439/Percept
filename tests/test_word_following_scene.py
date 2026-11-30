from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.word_following_scene import COUNTS, RECEIPT_FILES, _manifest, compare, qualified_scene, qualify


def record(condition):
    separate = condition == "unrelated-labels"
    tokens = [(str(COUNTS[condition]), 120, 22), ("open", 155, 45), ("slots", 214, 40)]
    if condition == "missing-open":
        tokens = [tokens[0], ("slots", 155, 40)]
    words, rows = [], []
    for i, (text, x, width) in enumerate(tokens):
        source = int(separate and i == 2)
        index = 0 if source else i
        box = dict(x=x, y=411, width=width, height=27)
        words.append(dict(text=text, source=source, index=index, box=box))
        if source == len(rows):
            rows.append(dict(source_node=10 + source, font_css_px=20, words=[]))
        rows[source]["words"].append(dict(text=text, source_index=index, box=box.copy()))
    return dict(geometry=dict(default_root_css_px=16, root_font_css_px=20, sources=len(rows), words=words),
                capture=dict(width=375, height=852, dpr=2, controls=[], text=rows))


class WordFollowingSceneTests(unittest.TestCase):
    def test_measures_field_and_private_source_positions(self):
        mixed = record("unrelated-labels")
        self.assertTrue(all(qualify(mixed, "unrelated-labels")[0].values()))
        self.assertFalse(qualify(mixed, "intact")[0]["measured_sources"])
        altered = deepcopy(mixed)
        altered["capture"]["text"][1]["words"][0]["source_index"] = 2
        self.assertFalse(qualify(altered, "unrelated-labels")[0]["capture_matches_ranges"])
        mixed["geometry"]["words"][1]["box"]["x"] = 145
        checks, widths = qualify(mixed, "unrelated-labels")
        self.assertFalse(checks["separate_looks"])
        self.assertEqual(widths["adjacent_word_spans"][0], 70)

    def test_gate_replays_projected_steps_and_checks_submitted_claims(self):
        captures = dict(scenes={c: record(c) for c in COUNTS}, closed_contexts=list(COUNTS),
                        browser_closed=True, browser_version="fixture", playwright_core="test")
        report, traces = compare(captures)
        self.assertTrue(report["narrow_verified_both_counts"])
        self.assertTrue(report["narrow_wrong_source_rejected"])
        self.assertFalse(any(r["condition"] != "unrelated-labels" for r in report["rejected_claims"]))
        self.assertEqual(report["trials"]["missing-open"]["narrow"]["word-following"]["evaluation"]["answer_verdict"],
                         "unanswered")
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            data = (_manifest("test"), captures, dict(report, inputs_unchanged=True), traces)
            for name, value in zip(RECEIPT_FILES, data):
                path = directory / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(json.dumps(value), encoding="utf-8")
            self.assertIn("traces_sha256", qualified_scene(directory))
            trace = traces["unrelated-labels"]["narrow"]["word-following"]
            trace[-1]["action"]["answer_items"][0]["value"] = 47
            (directory / RECEIPT_FILES[3]).write_text(json.dumps(traces), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "reproducible scene evidence"):
                qualified_scene(directory)


if __name__ == "__main__":
    unittest.main()
