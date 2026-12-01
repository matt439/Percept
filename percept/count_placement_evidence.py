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


def _editor_captures(evidence, evaluation, native, *, secondary=None, route=None):
    """Match the changed editor and its restoration to the button the policy clicked."""
    boxes = {"native": native}
    if secondary is not None:
        boxes["secondary"] = secondary
    applied = read(evidence, "route-proof-native-applied.json")
    restored = read(evidence, "route-proof-native-after-click.json")
    words = {name: _undo_target(applied, measured_box(box))[1] for name, box in boxes.items()}
    if (sum(c["label"] == "Undo" and not c["disabled"] for c in applied["controls"]) != len(boxes)
            or not all(words.values())):
        raise ValueError("Each measured Undo control and label must be visible in the changed editor")
    outcomes = {"native": restored}
    if secondary is not None:
        if read(evidence, "route-proof-secondary-applied.json") != applied:
            raise ValueError("The independent Undo probes applied different drafts or layouts")
        outcomes["secondary"] = read(evidence, "route-proof-secondary-after-click.json")
    if any(c["label"] == "Undo" and not c["disabled"] for final in outcomes.values() for c in final["controls"]):
        raise ValueError("Every Undo must retire after each independent restoration")
    # Clicking a different part of the viewport can leave the restored editor at a different scroll position.
    for state, capture in (("applied", applied), ("restored", outcomes[route or "native"])):
        filename = state + ".json"
        if evaluation[state] != (evidence / filename).is_file() or (
                evaluation[state] and read(evidence, filename) != capture):
            raise ValueError(f"The policy's {state} editor disagrees with its independent capture")
    return _digest([applied, *outcomes.values()]), {name: vars(word) for name, word in words.items()}


def read_count_trial(block, trial, arm, code, width=375, *, rendering="enlarged", label_arm="short"):
    """Verify the common word-following preview, Apply click and independent Undo captures."""
    row, steps = _read_trial(block, trial, width, rendering, code, reader="word-following", wrap="native")
    directory = block / trial.name
    evidence = directory / SUITE
    preview = read(evidence, "preview.json")
    # read_episode's start hash covers this whole capture, fixture dependencies, source and policy settings.
    if read(evidence, "suite-start.json") != preview:
        raise ValueError("The hashed fixture start differs from the positioned preview")
    summary = read(evidence, "summary.json")
    measured = geometry(evidence, summary, preview, row, arm, width, rendering=rendering, label_arm=label_arm)
    row.update(preview_readings(preview, trial.profile, row, steps))
    if not row["fixture_qualified"] or row["initial_fixation"] != {"x": width / 2, "y": 426}:
        raise ValueError(f"{directory}: the fixture or initial fixation differs from the study")
    evaluation = summary["policy"]["evaluation"]
    if evaluation["applied"] and not row["count_citations"]:
        raise ValueError("The applied draft lacks a source-verified count in its preview")
    row["label_evidence"] = _label_evidence(steps, trial.profile, summary["apply_label"],
                                            evaluation["applied"], row["apply_step"])
    citations = row["count_citations"]
    row["looks_to_supported_count"] = _looks_before(steps, max(c["step"] for c in citations)) if citations else None
    route = next((name for name, r in row["routes"].items() if r["activation_step"]), None)
    editors, row["undo_words"] = _editor_captures(evidence, evaluation, measured["native_undo"],
                                                  secondary=row["boxes"].get("secondary"), route=route)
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


def _read_arm(folder, trial, arm, code):
    return read_count_trial(folder / arm, trial, arm, code)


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
