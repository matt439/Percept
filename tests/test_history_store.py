from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from percept.history_store import build_snapshot, load_baseline, save_baseline


class HistoryStoreTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = self.root / "history"
        self.replay = self.root / "index.html"
        self.replay.write_text("<main>one</main>", encoding="utf-8")
        self.snapshot = {"application": "example", "replay_sha256": sha256(self.replay.read_bytes()).hexdigest()}

    def test_saving_a_child_leaves_parent_snapshot_and_replay_intact(self):
        initial = save_baseline(self.store, "initial", self.snapshot, self.replay)
        child_snapshot = dict(self.snapshot, application_revision="2" * 40)
        child = save_baseline(self.store, "next", child_snapshot, self.replay,
                              parent="initial", expected="application-revision")
        self.assertEqual(self.snapshot, load_baseline(self.store, "initial")[0])
        self.assertEqual(child_snapshot, load_baseline(self.store, "next")[0])
        record = json.loads((child / "entry.json").read_bytes())
        self.assertEqual("initial", record["parent"])
        self.assertEqual(sha256((initial / "snapshot.json").read_bytes()).hexdigest(), record["parent_snapshot_sha256"])
        self.assertEqual(self.replay.read_bytes(), load_baseline(self.store, "next")[1].read_bytes())

    def test_tampering_or_moving_one_replay_is_detected(self):
        saved = save_baseline(self.store, "stable", self.snapshot, self.replay)
        (saved / "index.html").write_text("<main>two</main>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "replay integrity"):
            load_baseline(self.store, "stable")
        (saved / "snapshot.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "snapshot integrity"):
            load_baseline(self.store, "stable")

    def test_fresh_native_measurements_compare_equal_to_a_reloaded_snapshot(self):
        matrix = dict(kind="percept-suite", version=2, application="example", application_revision="a" * 40,
                      toolchain={}, max_looks=7, input_sha256={"percept/core.py": "f" * 64},
                      pairs=[{}], qualified_suite=True, unchanged_inputs=True)
        path = self.root / "matrix.json"
        path.write_text(json.dumps(matrix), encoding="utf-8")
        (self.root / "frozen-inputs.json").write_text(json.dumps(matrix), encoding="utf-8")

        registration = object()

        def measured(root, matrix, frozen, *, adapter):
            self.assertIs(adapter, registration)
            return [dict(ordinal=1, side="baseline", history_inputs={"rendering": {"fonts": {"label": (16, 20)}}})]

        def replay(path, output, *, on_episode, adapter):
            self.assertIs(adapter, registration)
            on_episode(1, "baseline", [])
            return self.replay

        with (patch("percept.history_store._verified_episodes", side_effect=measured),
              patch("percept.suite_report.write_report", side_effect=replay)):
            save_baseline(self.store, "stable", build_snapshot(path, self.root / "first", adapter=registration), self.replay)
            current = build_snapshot(path, self.root / "repeat", adapter=registration)
            choice = build_snapshot(path, self.root / "choice", adapter=registration, include_suite_budget=True)
        self.assertEqual(load_baseline(self.store, "stable")[0], current)
        self.assertNotIn("max_looks", current)
        self.assertEqual(dict(current, max_looks=7), choice)

    def test_refuses_another_replay_without_publishing_a_partial_baseline(self):
        self.replay.write_text("new replay", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Replay"):
            save_baseline(self.store, "broken", self.snapshot, self.replay)
        self.assertEqual([], list(self.store.iterdir()))

    def test_concurrent_saves_publish_only_one_named_entry(self):
        def save(number):
            try:
                save_baseline(self.store, "same", dict(self.snapshot, writer=number), self.replay)
                return number
            except (OSError, ValueError):
                return None
        with ThreadPoolExecutor(max_workers=3) as executor:
            successes = [n for n in executor.map(save, range(3)) if n is not None]
        self.assertEqual([load_baseline(self.store, "same")[0]["writer"]], successes)
        self.assertEqual(["same"], [p.name for p in self.store.iterdir()])

    def test_rejects_paths_and_windows_device_names(self):
        for name in ("../other", "next/entry", "nul.json", ".hidden", "parent.", "COM1", "file:name"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                save_baseline(self.store, name, self.snapshot, self.replay)
        self.assertFalse(self.store.exists())

    def test_changed_frozen_application_revision_rejected_before_export(self):
        matrix = dict(kind="percept-suite", version=2, application="decklab", application_revision="a" * 40,
                      input_sha256={"percept/core.py": "f" * 64})
        matrix_path = self.root / "matrix.json"
        matrix_path.write_text(json.dumps(matrix), encoding="utf-8")
        frozen = dict(matrix, application_revision="b" * 40)
        (self.root / "frozen-inputs.json").write_text(json.dumps(frozen), encoding="utf-8")
        replay_dir = self.root / "new-replay"
        with self.assertRaisesRegex(ValueError, "frozen experiment"):
            build_snapshot(matrix_path, replay_dir)
        self.assertFalse(replay_dir.exists())

    def test_interrupted_fixtures_have_no_citations_and_cannot_be_promoted_by_editing_the_matrix(self):
        from percept.suite_adapters import get_adapter
        from percept.suite_matrix import compare, input_hashes, read_episode
        from percept.suite_types import SuiteCase

        adapter = get_adapter("decklab")
        case = SuiteCase(adapter.scenarios["csv-guidance"], "full", "default", "coverage")
        plan = dict(scenario=case.scenario.id, task=case.task.id, baseline=case.task.baseline,
                    candidate=case.candidate, profile=case.profile, scan_strategy=case.strategy,
                    rendering=case.rendering, control=case.control)
        header = dict(version=2, application=adapter.id, application_revision=adapter.pin,
                      input_sha256=input_hashes(adapter), toolchain={"python": "offline test"}, max_looks=None)
        (self.root / "frozen-inputs.json").write_text(json.dumps(dict(header, pairs=[plan])), encoding="utf-8")
        rows = [read_episode(self.root / side, side, case, plan[side], 2, adapter=adapter,
                             revision=adapter.pin, input_sha256=header["input_sha256"], toolchain=header["toolchain"])
                for side in ("baseline", "candidate")]
        matrix = dict(header, kind="percept-suite", qualified_suite=False, unchanged_inputs=True,
                      pairs=[compare(case, *rows, True)])
        path = self.root / "matrix.json"
        path.write_text(json.dumps(matrix), encoding="utf-8")
        snapshot = build_snapshot(path, self.root / "replay")
        self.assertFalse(snapshot["qualified_suite"])
        self.assertEqual([[], []], [row["steps"] for row in snapshot["episodes"]])
        self.assertEqual([False, False], [row["fixture_qualified"] for row in snapshot["episodes"]])

        rows[0]["fixture_qualified"] = True
        path.write_text(json.dumps(matrix), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "recorded fixture evidence"):
            build_snapshot(path, self.root / "another-replay")

    def test_recovery_condition_must_match_the_frozen_plan(self):
        from percept.history_store import _verified_episodes
        from percept.suite_adapters import get_adapter
        from percept.suite_matrix import compare, input_hashes, read_episode
        from percept.suite_types import SuiteCase

        adapter = get_adapter("auradream")
        case = SuiteCase(adapter.scenarios["gallery-restore"], "reference", "default", "coverage",
                         recovery_condition="interrupted")
        plan = dict(scenario=case.scenario.id, task=case.task.id, baseline=case.task.baseline,
                    candidate=case.candidate, profile=case.profile, rendering=case.rendering,
                    scan_strategy=case.strategy, control=None, recovery_condition=case.recovery_condition)
        header = dict(application=adapter.id, application_revision=adapter.pin, max_looks=None,
                      toolchain={}, input_sha256=input_hashes(adapter))
        rows = [read_episode(self.root / side, side, case, plan[side], 1, adapter=adapter)
                for side in ("baseline", "candidate")]
        matrix = dict(header, pairs=[compare(case, *rows, True)], unchanged_inputs=True, qualified_suite=False)
        frozen = dict(header, pairs=[plan])
        episodes = _verified_episodes(self.root, matrix, frozen)
        self.assertEqual(["interrupted", "interrupted"], [row["recovery_condition"] for row in episodes])
        plan["recovery_condition"] = "uninterrupted"
        with self.assertRaisesRegex(ValueError, "frozen plan"):
            _verified_episodes(self.root, matrix, frozen)

    def test_route_priority_and_control_membership_cannot_change_after_freezing(self):
        from percept.history_store import _verified_episodes
        from percept.suite_adapters import get_adapter

        adapter = get_adapter("auradream")
        header = dict(application=adapter.id, application_revision=adapter.pin, max_looks=None)
        tampered = (("gallery-routes", "route_priority", "recovery"),
                    ("gallery-routes-broken", "control_for", "other-study"))
        for scenario_id, field, replacement in tampered:
            scenario = adapter.scenarios[scenario_id]
            plan = dict(scenario=scenario.id, task=scenario.task.id, baseline=scenario.task.baseline,
                        candidate=scenario.candidate, profile="full", rendering="default",
                        scan_strategy="coverage", control=scenario.control,
                        route_priority=scenario.route_priority, control_for=scenario.control_for)
            plan[field] = replacement
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Frozen comparison"):
                _verified_episodes(self.root, dict(header, pairs=[{}]), dict(header, pairs=[plan]))


if __name__ == "__main__":
    unittest.main()
