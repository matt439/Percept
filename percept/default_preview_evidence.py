"""Pair two DeckLab previews at default text while holding both Undo routes fixed."""
from .count_placement_evidence import read_count_trial
from .draft_wrap import read
from .preview_height import TRIALS as SEARCHES
from .undo_placement import Trial


ARMS = {
    "ordinary": dict(apply_label="ordinary", count_placement="current"),
    "revised": dict(apply_label="short", count_placement="beside-actions"),
}
TRIALS = tuple(Trial(path.profile, path.search, "native-plus-raised") for path in SEARCHES)


def read_pairs(folder, width):
    """Compare the projected searches after matching the untreated preview and independent editors."""
    codes = read(folder, "exit-codes.json")
    if (codes != {arm: {t.name: 0 for t in TRIALS} for arm in ARMS}
            or any(type(code) is not int for group in codes.values() for code in group.values())):
        raise ValueError("Expected twelve successful default preview fixtures")
    pairs, versions = [], set()
    for trial in TRIALS:
        pair = dict(profile=trial.profile, search=trial.search, geometry={})
        for arm, settings in ARMS.items():
            episode, measured = read_count_trial(folder / arm, trial, settings["count_placement"], codes[arm][trial.name],
                                                 width, rendering="default", label_arm=settings["apply_label"])
            pair[arm], pair["geometry"][arm] = episode, measured
            row, _ = episode
            versions.add((row["browser_version"], row["playwright_version"]))
        left, right = pair["ordinary"][0], pair["revised"][0]
        if left["fixed_sha256"] != right["fixed_sha256"]:
            raise ValueError(f"{trial.name}: the untreated preview, editor, policy or starting budgets differ")
        for field, delta in (("looks_to_supported_count", "difference_in_looks_to_supported_count"),
                             ("first_read_looks", "difference_in_looks_to_first_undo")):
            before, after = left[field], right[field]
            pair[delta] = after - before if None not in (before, after) else None
        pairs.append(pair)
    if len(versions) != 1 or any(p["geometry"] != pairs[0]["geometry"] for p in pairs[1:]):
        raise ValueError("The browser, preview layout or Undo placement changed across searches")
    return pairs
