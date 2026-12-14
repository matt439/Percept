import unittest
from io import BytesIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from percept import library_preview as study


class LibraryPreviewRunnerTests(unittest.TestCase):
    def test_each_pair_shares_the_same_task_cues_and_all_three_profile_conditions(self):
        cases = []
        public = []
        for plan in study.plans().values():
            scene, = plan["scenarios"]
            info = scene["library_preview"]
            public.append((scene["task"], scene["route"], scene["ready"], tuple(scene["target"]), info["title"]))
            self.assertEqual(scene["widths"], [1280])
            for profile in plan["conditions"]:
                cases.append((info["layout"], plan["text_scale"], info["policy"], profile))
        self.assertCountEqual(cases, product(("original", "named"), (100, 125), ("label", "row"),
                                             ("full", "reference", "narrow")))
        self.assertEqual(len(set(public)), 1)

    def test_named_snapshot_overlays_only_the_frozen_library_assets(self):
        with TemporaryDirectory() as tmp:
            scratch = Path(tmp)
            snapshot = scratch / "source"
            (snapshot / "decklab/ui_review").mkdir(parents=True)
            (snapshot / "decklab/web").mkdir()
            (snapshot / "decklab/web/keep.js").write_text("original")
            data = BytesIO()
            with ZipFile(data, "w") as zipped:
                for name in study.ASSETS:
                    (snapshot / name).write_text("original")
                    zipped.writestr(name, name)
                zipped.writestr("decklab/web/keep.js", "unrelated change")
            with (patch.object(study.review, "_archive", return_value=snapshot),
                  patch.object(study.subprocess, "check_output", return_value=data.getvalue()) as git):
                snapshots, hashes = study._prepare(Path("checkout"), scratch)
            command = git.call_args.args[0]
            self.assertEqual(command[command.index(study.NAMED_REVISION) + 1:], list(study.ASSETS))
            for name in study.ASSETS:
                self.assertEqual((snapshots["original"] / name).read_text(), "original")
                self.assertEqual((snapshots["named"] / name).read_text(), name)
                self.assertNotEqual(hashes["original"][name], hashes["named"][name])
            for image in snapshots.values():
                self.assertEqual((image / "decklab/web/keep.js").read_text(), "original")

    def test_raw_evidence_must_prove_the_frozen_layout_and_same_other_sources(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            frozen = {"plans": study.plans(), "assets": {
                layout: dict.fromkeys(study.ASSETS, layout) for layout in study.LAYOUTS}}
            for batch, plan in frozen["plans"].items():
                folder = root / "discovery" / batch / "attempt-01"
                summary = folder / study.review.SUITE / "summary.json"
                summary.parent.mkdir(parents=True)
                layout = plan["scenarios"][0]["library_preview"]["layout"]
                files = {**frozen["assets"][layout], "decklab/web/else.js": "common"}
                worker = {"headless": True, "synthetic": True, "no_native_input": True}
                envelope = dict(headless=True, desktop_input=False, completed=True, source_changed_during_run=False,
                                results={study.review.SUITE: worker}, source={"files": files},
                                cleanup=dict(complete=True, browsers_closed=True, runtime_removed=True,
                                             fixture_temporary_data_removed=True))
                study.review.write_json(summary, worker)
                study.review.write_json(folder / "run.json", envelope)
            original = study._receipt(root, frozen)
            self.assertEqual(len(original["raw_sha256"]), 16)
            path = root / "discovery/named-125-row/attempt-01/run.json"
            run = study.review.read_json(path)
            for key, expected in ((study.ASSETS[0], "declared Library sources"),
                                  ("decklab/web/else.js", "beyond the two Library files")):
                with self.subTest(source=key):
                    files = run["source"]["files"]
                    saved, files[key] = files[key], "another asset"
                    study.review.write_json(path, run, replace=True)
                    with self.assertRaisesRegex(ValueError, expected):
                        study._receipt(root, frozen)
                    files[key] = saved
