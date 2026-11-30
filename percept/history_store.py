"""Verify suite evidence and retain immutable, portable history baselines."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from .suite_adapters import get_adapter
from .suite_types import SuiteCase


def _json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _digest(value):
    return sha256(_json_bytes(value)).hexdigest()


def _file_digest(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _public_inputs(measured):
    if not measured:
        return {}
    # Application-owned seed data and rendering probes can identify private
    # fixture objects. Compare their identity without exporting their contents.
    public = {key: measured[key] for key in (
        "version", "application_revision", "application_source", "fixture_version",
        "evaluator_version", "policy_version", "projection_version", "toolchain", "budgets",
    )}
    public["fixture"] = _digest(measured["fixture"]) if measured["fixture"] is not None else None
    rendering = measured["rendering"]
    public["rendering"] = {key: rendering[key] for key in ("name", "scale", "viewport", "root_font_css_px")}
    public["rendering"]["fonts"] = {_digest(label): size for label, size in rendering["fonts"].items()}
    return public


def _check_episode_files(root, directory, adapter, used_directories):
    relative = Path(directory)
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root) or path == root or path in used_directories:
        raise ValueError("Expected a distinct episode directory within this suite")
    used_directories.add(path)
    evidence = path / adapter.evidence_dir
    for file in (path / "run.json", evidence / "policy-trace.json", evidence / "summary.json",
                 evidence / "suite-start.json"):
        if not file.resolve().is_relative_to(path):
            raise ValueError("Expected fixture evidence within its episode directory")
    return path


def _frozen_run(root, matrix):
    frozen = _read(root / "frozen-inputs.json")
    required = ("version", "application", "application_revision", "input_sha256", "toolchain", "max_looks")
    if any(_json_bytes(frozen[key]) != _json_bytes(matrix[key]) for key in required):
        raise ValueError("Matrix identity or inputs disagree with the frozen experiment")
    if matrix["kind"] != "percept-suite" or matrix["version"] != 2:
        raise ValueError("History requires a version 2 suite matrix with pinned inputs")
    pairs = matrix["pairs"]
    if not isinstance(pairs, list) or not pairs or len(pairs) != len(frozen["pairs"]):
        raise ValueError("The saved conditions disagree with the frozen experiment")
    if not isinstance(frozen["input_sha256"], dict) or not frozen["input_sha256"] or not all(
        re.fullmatch("[0-9a-f]{64}", digest) for digest in frozen["input_sha256"].values()
    ):
        raise ValueError("Missing frozen implementation hashes")
    return frozen


def _verified_episodes(root, matrix, frozen, *, adapter=None):
    from .suite_matrix import compare, input_hashes, read_episode

    adapter = adapter or get_adapter(matrix["application"])
    if adapter.id != matrix["application"]:
        raise ValueError("The selected application registration disagrees with the saved matrix")
    if adapter.registration:
        measured = {k: v for k, v in frozen["input_sha256"].items() if k.startswith("adapter/")}
        current = {k: v for k, v in input_hashes(adapter).items() if k.startswith("adapter/")}
        if measured != current:
            raise ValueError("The external adapter files differ from the frozen implementation")
    revision, max_looks = frozen["application_revision"], frozen["max_looks"]
    adapter.validate(revision, max_looks, None)
    episodes, used_directories = [], set()
    for ordinal, (pair, plan) in enumerate(zip(matrix["pairs"], frozen["pairs"]), 1):
        spec = SuiteCase(adapter.scenarios[plan["scenario"]], plan["profile"],
                         plan["rendering"], plan["scan_strategy"], recovery_condition=plan.get("recovery_condition"))
        if (plan["task"] != spec.task.id or plan["baseline"] != spec.task.baseline
                or plan["candidate"] != spec.candidate or plan["control"] != spec.control
                or plan.get("route_priority") != spec.scenario.route_priority
                or plan.get("control_for") != spec.scenario.control_for):
            raise ValueError("Frozen comparison disagrees with its task definition")
        rows = []
        for side, field in (("baseline", "baseline"), ("candidate", "candidate_run")):
            saved = pair[field]
            path = _check_episode_files(root, saved["directory"], adapter, used_directories)
            row = read_episode(path, saved["directory"], spec, plan[side], saved["returncode"],
                               adapter=adapter, revision=revision, max_looks=max_looks,
                               input_sha256=frozen["input_sha256"], toolchain=frozen["toolchain"])
            rows.append(row)
            if spec.control:
                continue
            episode = {key: row.get(key) for key in (
                "layout", "fixture_qualified", "policy_valid", "verified_success", "first_read_looks",
                "first_read_step", "evaluation_sha256", "start_sha256", "milestones",
                "displacement_css_px", "original_box",
            )}
            if spec.recovery_condition is not None:
                episode.update(recovery_condition=spec.recovery_condition, recovery=row.get("recovery"))
            episodes.append(dict(episode, ordinal=ordinal, side=side, scenario=spec.scenario.id,
                                 task=spec.task.id, task_title=spec.task.title,
                                 layout_label=spec.task.layouts[row["layout"]], target_label=spec.task.target_label,
                                 profile=spec.profile,
                                 rendering=spec.rendering, scan_strategy=spec.scan_strategy,
                                 comparable=pair["comparable"], history_inputs=_public_inputs(row.get("history_inputs"))))
        rebuilt = compare(spec, *rows, matrix["unchanged_inputs"])
        # JSON canonicalization compares native tuples to their persisted lists and
        # distinguishes booleans from numeric 0/1. This covers both rows and verdicts.
        if _json_bytes(rebuilt) != _json_bytes(pair):
            raise ValueError(f"Pair {ordinal} disagrees with the frozen plan or recorded fixture evidence")
        if not spec.control and any(row["expected_treatment_missing"] for row in rows):
            for episode in episodes[-2:]:
                episode["pair_treatment_missing"] = True
    qualified = matrix["unchanged_inputs"] and all(
        p["control_expectation_met"] if p["control"] else p["comparable"] for p in matrix["pairs"]
    )
    if type(matrix["qualified_suite"]) is not bool or matrix["qualified_suite"] is not qualified:
        raise ValueError("Suite qualification disagrees with the verified comparisons")
    return episodes


def build_snapshot(matrix_path, replay_dir, *, allow_controls_only=False, adapter=None, include_suite_budget=False):
    """Verify private run records locally, exporting hashes and the shared public replay."""
    from .suite_report import write_report

    path = Path(matrix_path).resolve(strict=True)
    try:
        matrix_bytes = path.read_bytes()
        matrix = json.loads(matrix_bytes)
        frozen = _frozen_run(path.parent, matrix)
        episodes = _verified_episodes(path.parent, matrix, frozen, adapter=adapter)
        if not episodes and not allow_controls_only:
            raise ValueError("Select at least one design comparison for history")
        by_location = {(row["ordinal"], row["side"]): row for row in episodes}

        def record_steps(ordinal, side, steps):
            if (ordinal, side) in by_location:
                by_location[ordinal, side]["steps"] = [_digest(step) for step in steps]

        replay = write_report(path, Path(replay_dir), on_episode=record_steps, adapter=adapter)
        if path.read_bytes() != matrix_bytes:
            raise ValueError("The suite matrix changed while building its portable replay")
        if any("steps" not in row for row in episodes):
            raise ValueError("A measured episode is missing from the shared replay")
        snapshot = dict(application=matrix["application"], application_revision=matrix["application_revision"],
                        input_sha256=matrix["input_sha256"], qualified_suite=matrix["qualified_suite"],
                        unchanged_inputs=matrix["unchanged_inputs"], replay_sha256=_file_digest(replay),
                        episodes=episodes)
        if include_suite_budget:
            snapshot["max_looks"] = frozen["max_looks"]
        # Measurements such as font-size pairs use native tuples. Compare their
        # stored JSON representation on both sides of a revision comparison.
        return json.loads(_json_bytes(snapshot))
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("Incomplete version 2 fixture evidence or frozen experiment") from error


def _location(store, name):
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name)
            or name.endswith(".") or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", name.split(".")[0])):
        raise ValueError("Use a portable baseline name with letters, numbers, dots, hyphens or underscores")
    root = Path(store).resolve()
    path = root / name
    if path.resolve() != path:
        raise ValueError("The baseline directory must be inside the history store without a directory link")
    return path


def load_baseline(store, name):
    """Open a named entry after checking both the decision evidence and its replay."""
    directory = _location(store, name)
    manifest = directory / "entry.json"
    snapshot = directory / "snapshot.json"
    replay = directory / "index.html"
    if any(path.resolve() != path for path in (manifest, snapshot, replay)):
        raise ValueError("A saved baseline cannot link outside its entry")
    entry = _read(manifest)
    if (not isinstance(entry, dict) or entry.get("version") != 1 or entry.get("name") != name
            or entry.get("snapshot_sha256") != _file_digest(snapshot)):
        raise ValueError("Saved baseline identity or snapshot integrity check failed")
    data = _read(snapshot)
    if data.get("replay_sha256") != _file_digest(replay):
        raise ValueError("Saved baseline replay integrity check failed")
    return data, replay


def save_baseline(store, name, snapshot, replay_index, *, parent=None, expected=None):
    """Publish one named entry atomically. Accepting a new one preserves its parent."""
    directory = _location(store, name)
    if directory.exists():
        raise ValueError(f"Baseline {name!r} already exists. Choose a new name.")
    directory.parent.mkdir(exist_ok=True, parents=True)
    parent_digest = None
    if parent is not None:
        prior, _ = load_baseline(store, parent)
        parent_digest = _digest(prior)
    with TemporaryDirectory(dir=directory.parent, prefix=".saving-") as temporary:
        staging = Path(temporary) / "entry"
        staging.mkdir()
        replay = staging / "index.html"
        shutil.copyfile(replay_index, replay)
        if snapshot.get("replay_sha256") != _file_digest(replay):
            raise ValueError("Replay does not match the verified snapshot")
        raw = _json_bytes(snapshot)
        (staging / "snapshot.json").write_bytes(raw)
        record = dict(version=1, name=name, parent=parent, parent_snapshot_sha256=parent_digest,
                      expected_change=expected, snapshot_sha256=sha256(raw).hexdigest())
        (staging / "entry.json").write_bytes(_json_bytes(record))
        staging.rename(directory)
    return directory
