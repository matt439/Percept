"""Verify the count, Apply and native Undo evidence in each matched DeckLab preview."""
from .apply_label_evidence import _label_evidence, _starting_budgets
from .count_placement_geometry import geometry
from .decklab import SUITE
from .draft_wrap import read
from .matrix import measured_box
from .preview_height import TRIALS
from .preview_height_evidence import preview_readings
from .step_evidence import _looks_before
from .suite_matrix import _digest
from .undo_evidence import _undo_target
from .undo_placement import _read_trial


ARMS = {"current": "Current count", "beside-actions": "Count above Apply"}


def _editor_captures(evidence, evaluation, native):
    """Match each policy state change to the same editor in the independent native route."""
    applied = read(evidence, "route-proof-native-applied.json")
    restored = read(evidence, "route-proof-native-after-click.json")
    if (not all(_undo_target(applied, measured_box(native)))
            or any(c["label"] == "Undo" and not c["disabled"] for c in restored["controls"])):
        raise ValueError("The native Undo must appear in the changed editor and retire on restoration")
    for state, capture in (("applied", applied), ("restored", restored)):
        filename = state + ".json"
        if evaluation[state] != (evidence / filename).is_file() or (
                evaluation[state] and read(evidence, filename) != capture):
            raise ValueError(f"The policy's {state} editor disagrees with its independent capture")
    return _digest([applied, restored])


def _read_arm(folder, trial, arm, code):
    row, steps = _read_trial(folder / arm, trial, 375, "enlarged", code, reader="word-following", wrap="native")
    directory = folder / arm / trial.name
    evidence = directory / SUITE
    preview = read(evidence, "preview.json")
    summary = read(evidence, "summary.json")
    measured = geometry(evidence, summary, preview, row, arm)
    row.update(preview_readings(preview, trial.profile, row, steps))
    if not row["fixture_qualified"] or row["initial_fixation"] != {"x": 187.5, "y": 426}:
        raise ValueError(f"{directory}: the fixture or initial fixation differs from the study")
    evaluation = summary["policy"]["evaluation"]
    if evaluation["applied"] and not row["count_citations"]:
        raise ValueError("The applied draft lacks a source-verified count in its preview")
    row["label_evidence"] = _label_evidence(steps, trial.profile, summary["apply_label"],
                                            evaluation["applied"], row["apply_step"])
    citations = row["count_citations"]
    row["looks_to_supported_count"] = _looks_before(steps, max(c["step"] for c in citations)) if citations else None
    editors = _editor_captures(evidence, evaluation, measured["native_undo"])
    envelope = read(directory, "run.json")
    if envelope["headless"] is not True or envelope["desktop_input"] is not False or envelope["results"][SUITE] != summary:
        raise ValueError("The headless fixture run and saved browser evidence disagree")
    row["fixed_sha256"] = _digest(dict(
        original_preview=measured["original_preview_sha256"], editors=editors, fixture=summary["fixture"],
        native_undo=measured["native_undo"], source=envelope["source"]["digest"],
        fixture_dependencies=envelope.get("toolchain", {}), browser=row["browser_version"], playwright=row["playwright_version"],
        profile=trial.profile, search=trial.search, seed=row["seed"], fixation=row["initial_fixation"],
        budgets=_starting_budgets(steps[0]["view"], trial.profile)))
    return (row, steps), measured


def read_pairs(folder):
    codes = read(folder, "exit-codes.json")
    if (codes != {arm: {t.name: 0 for t in TRIALS} for arm in ARMS}
            or any(type(code) is not int for group in codes.values() for code in group.values())):
        raise ValueError("Expected twelve successful count placement fixtures")
    pairs, versions = [], set()
    for trial in TRIALS:
        pair = dict(profile=trial.profile, search=trial.search, geometry={})
        for arm in ARMS:
            pair[arm], pair["geometry"][arm] = _read_arm(folder, trial, arm, codes[arm][trial.name])
            row = pair[arm][0]
            versions.add((row["browser_version"], row["playwright_version"]))
        current, beside = (pair[arm][0] for arm in ARMS)
        if current["fixed_sha256"] != beside["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the source preview, editor, policy or starting budgets differ")
        before, after = (row["looks_to_supported_count"] for row in (current, beside))
        pair["difference_in_looks_to_supported_count"] = after - before if None not in (before, after) else None
        pairs.append(pair)
    if len(versions) != 1 or any(p["geometry"] != pairs[0]["geometry"] for p in pairs[1:]):
        raise ValueError("The browser, count placement or control bounds changed between searches")
    return pairs
