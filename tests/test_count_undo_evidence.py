from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.benchmark import save
from percept.count_placement_evidence import _editor_captures, read_count_trial
from percept.count_undo_evidence import LAYOUTS, _compare_search, decision
from percept.decklab import SUITE
from percept.preview_height import TRIALS


class CountUndoEvidenceTests(unittest.TestCase):
    def test_wider_trial_rejects_the_narrower_viewports_starting_fixation(self):
        with TemporaryDirectory() as tmp:
            block = Path(tmp)
            trial = TRIALS[0]
            evidence = block / trial.name / SUITE
            evidence.mkdir(parents=True)
            for name in ("preview.json", "suite-start.json", "summary.json"):
                save(evidence / name, {})
            with (patch("percept.count_placement_evidence._read_trial",
                        return_value=({"fixture_qualified": True}, [])) as read_trial,
                  patch("percept.count_placement_evidence.geometry"),
                  patch("percept.count_placement_evidence.preview_readings",
                        return_value={"initial_fixation": {"x": 187.5, "y": 426}}),
                  self.assertRaisesRegex(ValueError, "initial fixation")):
                read_count_trial(block, trial, "beside-actions", 0, width=393)
            read_trial.assert_called_once_with(block, trial, 393, "enlarged", 0,
                                               reader="word-following", wrap="native")

    def test_whole_positioned_preview_must_be_the_hashed_fixture_start(self):
        with TemporaryDirectory() as tmp:
            block = Path(tmp)
            trial = TRIALS[0]
            evidence = block / trial.name / SUITE
            evidence.mkdir(parents=True)
            save(evidence / "preview.json", {"text": ["98 open slots", "other text"]})
            save(evidence / "suite-start.json", {"text": ["98 open slots"]})
            with (patch("percept.count_placement_evidence._read_trial", return_value=({}, [])),
                  self.assertRaisesRegex(ValueError, "hashed fixture start")):
                read_count_trial(block, trial, "beside-actions", 0)

    def test_match_the_projected_prefix_and_citations_before_comparing_discovery_cost(self):
        row = dict(start_sha256="same", original_box={"y": 744}, count_citations=[{"step": 1}],
                   label_evidence={"click": {"step": 2}}, milestones=[{}, {"steps": [2]}], first_read_looks=21)
        steps = [dict(view=1, action="look", receipt=2), dict(view=2, action="apply", receipt=3)]
        before = row, steps
        right, after = deepcopy(before)
        after[1]["receipt"] = 4  # The first changed view can appear in the Apply receipt.
        self.assertEqual(3, _compare_search(before, (dict(right, first_read_looks=24), after)))
        self.assertIsNone(_compare_search(before, (dict(right, first_read_looks=None), after)))
        self.assertIsNone(_compare_search((dict(row, first_read_looks=None), steps), (right, after)))
        for field in ("start_sha256", "count_citations", "label_evidence", "original_box"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "differs"):
                _compare_search(before, (dict(right, **{field: "different"}), after))
        after[0]["receipt"] = 9
        with self.assertRaisesRegex(ValueError, "through Apply"):
            _compare_search(before, (right, after))

    def test_restore_capture_must_match_the_button_that_received_the_policy_click(self):
        boxes = [dict(x=10, y=y, width=90, height=44) for y in (744, 444)]
        words = [dict(x=30, y=box["y"] + 10, width=45, height=24) for box in boxes]
        applied = dict(controls=[dict(label="Undo", disabled=False, bounds=b) for b in boxes],
                       text=[dict(words=[dict(text="Undo", box=w)]) for w in words])
        native_final = dict(controls=[], text=["native click position"])
        secondary_final = dict(controls=[], text=["secondary click position"])
        verdict = dict(applied=True, restored=True)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for route, restored in (("native", native_final), ("secondary", secondary_final)):
                save(folder / f"route-proof-{route}-applied.json", applied)
                save(folder / f"route-proof-{route}-after-click.json", restored)
            save(folder / "applied.json", applied)
            save(folder / "restored.json", secondary_final)
            _, undo_words = _editor_captures(folder, verdict, boxes[0], secondary=boxes[1], route="secondary")
            self.assertEqual({"native": words[0], "secondary": words[1]}, undo_words)
            with self.assertRaisesRegex(ValueError, "restored editor"):
                _editor_captures(folder, verdict, boxes[0], secondary=boxes[1], route="native")
            (folder / "route-proof-secondary-applied.json").unlink()
            save(folder / "route-proof-secondary-applied.json", dict(applied, controls=applied["controls"][:1]))
            with self.assertRaisesRegex(ValueError, "different drafts or layouts"):
                _editor_captures(folder, verdict, boxes[0], secondary=boxes[1], route="secondary")

    def test_missing_save_menu_rejects_an_otherwise_matching_applied_editor(self):
        native = dict(x=16, y=744, width=88, height=44)
        undo = dict(label="Undo", disabled=False, bounds=native)
        word = dict(text="Undo", box=dict(x=40, y=756, width=39, height=18))
        create = dict(label="Create", disabled=False, bounds=dict(x=289, y=744, width=88, height=44))
        early = dict(controls=[undo, create], text=[dict(words=[word])])
        settled = dict(early, controls=[undo, dict(create, bounds=dict(create["bounds"], x=249)),
                                        dict(label="▾", disabled=False, bounds=dict(x=337, y=744, width=40, height=44))])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            save(folder / "route-proof-native-applied.json", settled)
            save(folder / "route-proof-native-after-click.json", dict(controls=[], text=[]))
            save(folder / "applied.json", early)
            with self.assertRaisesRegex(ValueError, "applied editor"):
                _editor_captures(folder, dict(applied=True, restored=False), native)

    def test_qualification_requires_both_full_controls_and_all_four_constrained_recoveries(self):
        paths = []
        for trial in TRIALS:
            path = dict(profile=trial.profile, search=trial.search)
            for layout in LAYOUTS:
                path[layout] = dict(count_citations=[1], label_evidence=dict(draft_changed=True),
                                    recovered=True, policy_passed=True)
            paths.append(path)
        self.assertEqual(decision(paths)["recommended_layouts"], ["native"])
        paths[0]["native"]["recovered"] = False
        self.assertEqual(decision(paths)["eligible_layouts"], list(LAYOUTS[1:]))
        self.assertEqual(decision(paths)["recommended_layouts"], ["native-plus-raised"])
        next(p for p in paths if p["profile"] == "full")["native-plus-raised"]["policy_passed"] = False
        self.assertEqual(decision(paths)["recommended_layouts"], ["native-plus-heading"])
        paths[1]["native-plus-heading"]["recovered"] = False
        self.assertEqual(decision(paths)["status"], "unmet")
