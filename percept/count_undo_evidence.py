"""Match Undo placements after the same verified count and Apply in the enlarged preview."""
from .count_placement_evidence import read_count_trial
from .draft_line_routes import _same_search
from .draft_wrap import read
from .preview_height import TRIALS
from .preview_height_brief import _paired_paths
from .undo_placement import Trial
from .undo_placement_brief import _choice


LAYOUTS = ("native", "native-plus-raised", "native-plus-heading")


def _compare_search(baseline, candidate):
    left, before = baseline
    right, after = candidate
    if (left["start_sha256"] != right["start_sha256"] or left["original_box"] != right["original_box"]
            or left["count_citations"] != right["count_citations"] or left["label_evidence"] != right["label_evidence"]
            or not _same_search(left, before, right, after)):
        raise ValueError("The starting fixture, count evidence or projected search through Apply differs")
    a, b = left["first_read_looks"], right["first_read_looks"]
    return b - a if None not in (a, b) else None


def read_pairs(folder, width=375):
    """Read the three independently qualified fixtures for each of six matched searches."""
    codes = read(folder, "exit-codes.json")
    expected = {layout: {Trial(t.profile, t.search, layout).name: 0 for t in TRIALS} for layout in LAYOUTS}
    if codes != expected or any(type(code) is not int for group in codes.values() for code in group.values()):
        raise ValueError("Expected eighteen successful Undo placement fixtures")

    paths, versions = [], set()
    for path in TRIALS:
        group = dict(profile=path.profile, search=path.search, geometry={}, difference_in_looks_to_first_undo={})
        preview = None
        for layout in LAYOUTS:
            trial = Trial(path.profile, path.search, layout)
            episode, measured = read_count_trial(folder / layout, trial, "beside-actions", codes[layout][trial.name], width)
            if preview is not None and measured != preview:
                raise ValueError(f"{trial.name}: the original preview, count, Apply or native Undo moved")
            preview = measured
            row, _ = episode
            group[layout] = episode
            group["geometry"][layout] = dict(measured, boxes=row["boxes"], anchor=row["anchor"], undo_words=row["undo_words"])
            versions.add((row["browser_version"], row["playwright_version"]))
            if layout != "native":
                group["difference_in_looks_to_first_undo"][layout] = _compare_search(group["native"], episode)
        paths.append(group)
    if len(versions) != 1 or any(path["geometry"] != paths[0]["geometry"] for path in paths):
        raise ValueError("The browser versions or measured placements changed across searches")
    return paths


def decision(paths):
    """Apply the established placement priority to four recovery paths and both full controls."""
    paths = _paired_paths(paths)
    if any(not p[layout]["count_citations"] or not p[layout]["label_evidence"]["draft_changed"]
           for p in paths for layout in LAYOUTS):
        return _choice([], ["A search ended before verifying the count and applying the draft."])
    eligible = [layout for layout in LAYOUTS if all(p[layout]["recovered"] and
                (p["profile"] != "full" or p[layout]["policy_passed"]) for p in paths)]
    return _choice(eligible, [])
