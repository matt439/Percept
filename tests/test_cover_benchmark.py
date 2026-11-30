import unittest
from copy import deepcopy

from percept.cover_benchmark import PROBE, cover_comparisons, coverage, dispatched, qualify


def rectangle(x, y, w, h):
    return dict(x=x, y=y, width=w, height=h)


def fixture(variant):
    on = variant == "covered"
    geometry = dict(button=rectangle(128, 276, 144, 48), strip=rectangle(188, 276, 100, 48),
                    words=[dict(text="Undo", bounds=rectangle(148, 290, 35, 19)),
                           dict(text="change", bounds=rectangle(192, 290, 53, 19))],
                    sticky_position="sticky", strip_visible=on, strip_background="rgb(69, 69, 69)",
                    scroll_y=40, hit_at_probe="strip" if on else "recover")
    planted = dict(geometry, strip_visible=variant != "intact")
    original = ["Original item"]
    current = [*original, "Temporary edit"]
    record = dict(geometry=geometry, original=original, current=current, before_removal=planted,
                  before_scroll=dict(planted, scroll_y=0, button=rectangle(128, 316, 144, 48)),
                  capture=dict(width=400, height=600, dpr=2,
                               text=[dict(words=[dict(text=w["text"], box=w["bounds"], source_index=i)
                                                 for i, w in enumerate(geometry["words"]) if not on or i == 0])],
                               controls=[] if on else [dict(bounds=geometry["button"])]))
    probe = dict(requested=PROBE.copy(), before=current, after=current if on else original,
                 events=[dict(x=200, y=300, trusted=True, recipient=geometry["hit_at_probe"])])
    return record, probe


class CoverBenchmarkTests(unittest.TestCase):
    def test_physical_treatment_and_actual_probe_are_required(self):
        for variant in ("intact", "covered", "restored"):
            with self.subTest(variant=variant):
                record, probe = fixture(variant)
                self.assertTrue(all(qualify(variant, record, probe).values()))
        record, probe = fixture("covered")
        for corruption in (dict(trusted=False), dict(x=201), dict(recipient="recover")):
            other = deepcopy(probe)
            other["events"][0].update(corruption)
            self.assertFalse(qualify("covered", record, other)["point_hit"])
        after = dict(probe, after=record["original"])
        self.assertFalse(qualify("covered", record, after)["probe_recovery"])

    def test_a_hidden_strip_alone_is_not_a_reversal(self):
        record, probe = fixture("restored")
        record["before_removal"]["strip_visible"] = False
        self.assertFalse(qualify("restored", record, probe)["initial_treatment"])

    def test_missing_sticky_attachment_disqualifies_measurement(self):
        record, probe = fixture("covered")
        record["before_scroll"]["strip"] = rectangle(188, 316, 100, 48)
        self.assertFalse(qualify("covered", record, probe)["sticky_during_scroll"])

    def test_preexisting_loss_of_label_or_action_cannot_qualify(self):
        record, probe = fixture("intact")
        record["capture"]["text"][0]["words"].pop()
        self.assertFalse(qualify("intact", record, probe)["range_and_control_capture"])
        record, probe = fixture("intact")
        record["capture"]["controls"].clear()
        self.assertFalse(qualify("intact", record, probe)["range_and_control_capture"])

    def test_coverage_is_measured_separately_for_whole_control_and_each_word(self):
        record, _ = fixture("covered")
        rect = record["geometry"]
        rect["strip"] = rectangle(236, 276, 100, 48)
        ratios = coverage(rect)
        self.assertEqual(ratios["words"]["Undo"], 0)
        self.assertAlmostEqual(ratios["words"]["change"], 9 / 53)
        self.assertAlmostEqual(ratios["button"], 36 / 144)

    def test_independent_click_cannot_be_an_untrusted_or_duplicate_event(self):
        _, probe = fixture("intact")
        self.assertTrue(dispatched(probe, "recover"))
        probe["events"] *= 2
        self.assertFalse(dispatched(probe, "recover"))

    def test_preserved_recovery_can_still_detect_or_miss_the_cover(self):
        variants = ("intact", "covered", "restored")
        modes = ("reference", "narrow", "full-structured")
        row = dict(read_undo=True, read_change=True, checks={"paid": True}, evaluation={"verified_success": True})
        trials = {v: {m: deepcopy(row) for m in modes} for v in variants}
        trials["covered"]["reference"]["read_change"] = False
        qualification = {v: {"checks": {"geometry": True}} for v in variants}
        reversal = dict.fromkeys(modes, True)
        rows = cover_comparisons(variants, trials, qualification, reversal)
        self.assertIn("change in readable words", rows[0]["effect"])
        self.assertIn("missed", rows[1]["effect"])
        qualification["covered"]["checks"]["geometry"] = False
        rows = cover_comparisons(variants, trials, qualification, reversal)
        self.assertTrue(all("Inconclusive" in row["effect"] for row in rows))
        self.assertTrue(all("unverified" in row["reversal"] for row in rows))


if __name__ == "__main__":
    unittest.main()
