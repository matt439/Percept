import unittest

from percept.status_contrast_report import evaluate_pair


def record(shade, ratio):
    # Rounded from the pinned enlarged preview. Keep the leading words in the
    # same source node so this also exercises checking paint on both lines.
    def row(words, start, y):
        return dict(source_node=5, font_css_px=20, fg=f"rgb({shade}, {shade}, {shade})",
                    own_bg="rgb(255, 255, 255)", contrast_background="rgb(255, 255, 255)",
                    resolved_contrast=ratio, words=[dict(text=text, source_index=start + i,
                    box=dict(x=x, y=y, width=width, height=24)) for i, (text, x, width) in enumerate(words)])

    status = [row([("1", 16, 8), ("of", 30, 16), ("99", 52, 22), ("cards", 80, 48), ("outside", 134, 67),
                   ("the", 207, 27), ("command", 240, 88)], 0, 526),
              row([("zone.", 16, 48), ("98", 69, 24), ("open", 97, 46), ("slots", 148, 42), ("(38", 195, 30),
                   ("lands,", 230, 51), ("60", 286, 24), ("spells).", 315, 61)], 7, 556)]
    return dict(capture=dict(width=393, height=852, dpr=2, scope="open dialog", text=status, controls=[]),
                qualified=True, browser="test-browser")


class StatusContrastReportTests(unittest.TestCase):
    def setUp(self):
        self.records = {"muted-status": record(170, 2.323123), "strong-status": record(68, 9.739769)}

    def test_citations_and_scope(self):
        report, traces = evaluate_pair(self.records)
        self.assertTrue(report["scene_qualification"], report["qualification"])
        self.assertTrue(report["policy_checks_passed"], report["trials"])
        self.assertIsNone(report["first_read_looks_delta"])
        self.assertEqual(set(report["trials"]), set(traces))
        self.assertEqual([3, 2, 3], [f["step"] for f in report["findings"]])
        self.assertEqual(report["trials"]["strong-status"]["evaluation"]["answer"], 98)
        self.assertIsNone(report["trials"]["muted-status"]["evaluation"]["answer"])

    def test_missing_ratio_cannot_qualify_a_successful_reading(self):
        self.records["strong-status"]["capture"]["text"][1]["resolved_contrast"] = None
        report, _ = evaluate_pair(self.records)
        self.assertEqual(report["trials"]["strong-status"]["evaluation"]["answer"], 98)
        self.assertFalse(report["scene_qualification"])
        self.assertEqual(report["findings"], [])

    def test_changed_word_geometry_invalidates_pair(self):
        self.records["muted-status"]["capture"]["text"][0]["words"][0]["box"]["x"] += 1
        report, _ = evaluate_pair(self.records)
        self.assertFalse(report["qualification"]["only_status_foreground_changed"])

    def test_unsuccessful_fixture_keeps_policy_verdict(self):
        self.records["strong-status"]["qualified"] = False
        report, _ = evaluate_pair(self.records)
        self.assertFalse(report["scene_qualification"])
        self.assertEqual("verified", report["trials"]["strong-status"]["evaluation"]["answer_verdict"])
