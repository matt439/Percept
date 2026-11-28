from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.decklab import SUITE
from percept.demo import BASELINE, Synthetic, run
from percept.replay import (
    FINDINGS_KIND, VERSION, build_bundle, render_viewer, replay_run_id, replay_step_href, viewer_run_ids,
)
from percept.undo_evidence import UndoPair, UndoRun


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.matrix = self.folder / "matrix.json"
        self.matrix.write_text(json.dumps(dict(scan_strategy="coverage")), encoding="utf-8")
        self.trace = run(Synthetic("near"), BASELINE, full_view=True)
        self.native = self.folder / "native-full" / SUITE / "policy-trace.json"
        self.raised = self.folder / "raised-undo-full" / SUITE / "policy-trace.json"
        self.pair = UndoPair("deterministic", "coverage", "full", UndoRun("native"), UndoRun("raised-undo"),
                             ("No trusted fixture checks in this test",), None, -300, None, None)

    def write_trace(self, path, trace):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(trace), encoding="utf-8")

    def bundle(self, *, modified_native=None):
        self.write_trace(self.native, self.trace if modified_native is None else modified_native)
        self.write_trace(self.raised, self.trace)
        with patch("percept.replay.load_matrix", return_value=(self.pair,)):
            return build_bundle([self.matrix])

    def test_identical_traces_have_distinct_layout_ids_and_portable_findings(self):
        self.trace["trace"][0]["view"]["observed_regions"][0]["observed_text_chunks"] = ["</script><script>text</script>"]
        self.trace["external"] = {"endpoint": "private model endpoint"}
        self.trace["trace"][0]["trusted_selector"] = "private capture selector"
        bundle = self.bundle()
        native_id = replay_run_id(self.matrix, "native", "full")
        raised_id = replay_run_id(self.matrix, "raised-undo", "full")
        self.assertNotEqual(native_id, raised_id)
        self.assertEqual(bundle["runs"][native_id]["steps"], bundle["runs"][raised_id]["steps"])
        self.assertEqual(bundle["runs"][native_id]["steps"][0]["view"], self.trace["trace"][0]["view"])

        pair_id = next(iter(bundle["pairs"]))
        findings = dict(kind=FINDINGS_KIND, version=VERSION, findings=[
            dict(note="Consider both runs", pair=pair_id, steps=[dict(run=run_id, step=1)
                                                               for run_id in (native_id, raised_id)])
        ])
        self.assertEqual(f"replay.html#run={native_id}&step=1", replay_step_href("replay.html", native_id, 1))
        html = render_viewer(bundle, findings)
        self.assertNotIn("private model endpoint", html)
        self.assertNotIn("private capture selector", html)
        self.assertNotIn(str(self.folder), html)
        self.assertNotIn("</script><script>text", html)
        self.assertIn(r"\u003c/script>\u003cscript>text", html)
        moved = self.folder / "moved"
        moved.mkdir()
        viewer = moved / "replay.html"
        viewer.write_text(html, encoding="utf-8")
        self.assertEqual(viewer_run_ids(viewer), {native_id, raised_id})
        self.assertIn("Consider both runs", viewer.read_text(encoding="utf-8"))

        findings["findings"][0]["steps"][0]["step"] = len(self.trace["trace"]) + 1
        with self.assertRaisesRegex(ValueError, "unavailable step"):
            render_viewer(bundle, findings)

    def test_invalid_proposals_are_omitted_and_stale_actions_keep_their_receipts(self):
        trace = deepcopy(self.trace)
        first, second = trace["trace"][:2]
        first["action"] = {"private_unvalidated_value": "raw proposal"}
        first["receipt"].update(status="rejected", feedback_code="invalid_action")
        second["action"]["view_id"] = "view-deadbeef"
        second["receipt"].update(view_id="view-deadbeef", status="stale", feedback_code="stale_view")
        bundle = self.bundle(modified_native=trace)
        exported = bundle["runs"][replay_run_id(self.matrix, "native", "full")]["steps"]
        self.assertIsNone(exported[0]["action"])
        self.assertEqual(exported[0]["receipt"]["status"], "rejected")
        self.assertEqual(exported[1], second)
        self.assertNotIn("raw proposal", render_viewer(bundle))

    def test_private_or_malformed_views_cannot_be_exported(self):
        for view in (None, dict(self.trace["trace"][0]["view"], selector="#private")):
            with self.subTest(view_type=type(view)):
                trace = deepcopy(self.trace)
                trace["trace"][0]["view"] = view
                with self.assertRaisesRegex(ValueError, "projected trace"):
                    self.bundle(modified_native=trace)


if __name__ == "__main__":
    unittest.main()
