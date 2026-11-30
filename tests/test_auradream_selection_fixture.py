import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from percept.auradream_selection_fixture import selection_fixture_evidence


def box(x, y, width, height):
    return dict(x=x, y=y, width=width, height=height)


def controls():
    other, target = dict(id=1, seed=1), dict(id=2, seed=2)
    restore = box(84, 50, 40, 24)
    center = dict(x=104, y=62)
    captions = [dict(id=row["id"], caption=label, image=box(x, 100, 120, 80), word=box(x+5, 105, 70, 16),
                     word_in_capture=True, clickable_image_in_capture=True)
                for row, label, x in ((other, "Harbour", 10), (target, "Lighthouse", 140))]
    return dict(requested_seed=2, other_seed=1, visible_captions=captions, covered_caption_excluded=True,
                native_restore=restore, treated_restore=restore.copy(), restore_receives_input=True,
                correct_click=center, wrong_click=center.copy(), wrong_after=dict(active=[other], bin=[target]),
                correct_after=dict(active=[target], bin=[other]),
                wrong_outcome=dict(bin_opened=True, requested_opened=True,
                                   requested_restored=False, other_stayed_binned=False),
                correct_outcome=dict(bin_opened=True, requested_opened=True,
                                     requested_restored=True, other_stayed_binned=True))


class GallerySelectionFixtureTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.evidence = self.root / "percept-qualification"
        self.evidence.mkdir()
        before, heading, view = box(400, 140, 45, 26), box(40, 50, 48, 20), box(100, 47, 64, 26)
        self.treatment = dict(layout="bin-beside-heading", before=before, after=box(96, 47, 45, 26),
                              heading=heading, view_before=view, view_after=box(153, 47, 64, 26),
                              label="Bin 2", viewport=dict(width=960, height=720),
                              expected_anchor=dict(x=96, y=47), qualified=True,
                              view_receives_input=True, center_receives_input=True)
        self.summary = dict(layout="bin-beside-heading", treatment=self.treatment, input_witnesses={},
                            selection_probe=controls())
        self.summary["selection_probe"]["disk_free_mb"] = 512 * 1024
        words = ((1, "Gallery", heading), (2, "View", box(110, 51, 28, 16)),
                 (3, "Bin", box(403, 144, 17, 16)), (4, "2", box(422, 144, 7, 16)))
        self.start = dict(width=960, height=720, scope="main", target_sources=[3, 4],
                          controls=[dict(disabled=False, bounds=b) for b in (before, view)],
                          text=[dict(source_node=i, words=[dict(text=t, box=b)]) for i, t, b in words])
        self.start["text"].append(dict(source_node=5, words=[
            dict(text=word, box=box(20+i*50,10,40,16)) for i, word in enumerate(("512.0", "GiB", "free"))]))
        self.start_path = self.evidence / "suite-start.json"
        self.start_path.write_text(json.dumps(self.start), encoding="utf-8")

    def qualifies(self):
        return selection_fixture_evidence(self.summary, self.root)

    def test_host_free_space_cannot_drift_between_matched_gallery_starts(self):
        self.start["text"][-1]["words"][0]["text"] = "511.9"
        self.start_path.write_text(json.dumps(self.start), encoding="utf-8")
        self.assertFalse(self.qualifies())

    def test_treatment_must_fit_the_declared_anchor_and_leave_view_reachable(self):
        self.assertTrue(self.qualifies())
        self.treatment["after"]["x"] += 100
        self.assertFalse(self.qualifies())
        self.treatment["after"]["x"] -= 100
        self.treatment["view_receives_input"] = False
        self.assertFalse(self.qualifies())
        self.treatment["view_receives_input"] = True
        self.treatment["view_after"] = self.treatment["view_before"]
        self.assertFalse(self.qualifies())

    def test_native_geometry_and_missing_start_capture(self):
        self.summary["layout"] = self.treatment["layout"] = "native"
        self.treatment.update(after=self.treatment["before"], view_after=self.treatment["view_before"],
                              expected_anchor=None)
        self.assertTrue(self.qualifies())
        self.start_path.unlink()
        self.assertFalse(self.qualifies())

    def test_native_button_and_heading_must_match_the_capture(self):
        self.start["target_sources"] = [3]
        self.start_path.write_text(json.dumps(self.start), encoding="utf-8")
        self.assertFalse(self.qualifies())
        self.start["target_sources"] = [3, 4]
        self.start["text"][0]["words"][0]["text"] = "Different heading"
        self.start_path.write_text(json.dumps(self.start), encoding="utf-8")
        self.assertFalse(self.qualifies())

    def test_ordinary_clicked_bin_must_land_on_the_measured_button(self):
        self.summary["input_witnesses"]["bin_opened"] = dict(pointer_index=1, x=115, y=60)
        self.assertTrue(self.qualifies())
        self.summary["input_witnesses"]["bin_opened"]["x"] = 405
        self.assertFalse(self.qualifies())

    def test_missing_or_invalid_policy_trace_leaves_fixture_qualification_intact(self):
        self.summary.pop("input_witnesses")
        path = self.evidence / "policy-trace.json"
        self.assertFalse(path.exists())
        self.assertTrue(self.qualifies())
        path.write_text("invalid JSON", encoding="utf-8")
        self.assertTrue(self.qualifies())
        self.summary["input_witnesses"] = {"bin_opened": dict(pointer_index=1, x=115, y=60)}
        self.assertTrue(self.qualifies())

    def test_unverified_preflight_fails_fixture_qualification(self):
        self.summary["selection_probe"]["covered_caption_excluded"] = False
        self.assertFalse(self.qualifies())
