"""Verify the gallery Bin placement against the original captured controls and text."""
import json
from pathlib import Path

from .core import Box
from .matrix import measured_box


def _matches_scene(scene, before, heading, view):
    controls = [measured_box(row["bounds"]) for row in scene["controls"] if row["disabled"] is False]
    if controls.count(before) != 1 or controls.count(view) != 1:
        return False
    words = [(row["source_node"], word["text"], measured_box(word["box"]))
             for row in scene["text"] for word in row["words"]]
    sources = scene["target_sources"]
    target = [(source, word, box) for source, word, box in words if source in sources]
    return (scene["scope"] == "main" and {s for s, _, _ in target} == set(sources)
            and [word for _, word, _ in target] == ["Bin", "2"]
            and all(box and before.fits(box) for _, _, box in target)
            and any(word == "Gallery" and box == heading for _, word, box in words)
            and any(word == "View" and box and view.fits(box) for _, word, box in words))


def _matches_layout(summary, scene):
    measured = summary["treatment"]
    layout = summary["layout"]
    before, after, heading, view_before, view_after = (
        measured_box(measured[key]) for key in ("before", "after", "heading", "view_before", "view_after"))
    if (not all((before, after, heading, view_before, view_after)) or measured["layout"] != layout
            or measured["label"].split() != ["Bin", "2"] or measured["qualified"] is not True
            or measured["center_receives_input"] is not True or measured["view_receives_input"] is not True
            or measured["viewport"] != {"width": scene["width"], "height": scene["height"]}
            or not _matches_scene(scene, before, heading, view_before)):
        return False
    viewport = Box(0, 0, scene["width"], scene["height"])
    if (not all(viewport.fits(box) for box in (before, after, heading, view_before, view_after))
            or after.overlaps(view_after) or after.overlaps(heading)):
        return False
    if layout == "native":
        return measured["expected_anchor"] is None and after == before and view_after == view_before
    if layout != "bin-beside-heading":
        return False
    x = heading.x + heading.width + 8
    y = heading.y + (heading.height - before.height) / 2
    # The heading row reserves the Bin width and the same gutter, keeping View accessible.
    return (measured["expected_anchor"] == {"x": x, "y": y} and after != before
            and abs(after.x - x) < 1 and abs(after.y - y) < 1
            and after.width == before.width and after.height == before.height
            and abs(view_after.x - view_before.x - before.width - 8) < 1
            and (view_after.y, view_after.width, view_after.height)
            == (view_before.y, view_before.width, view_before.height))


def selection_fixture_evidence(summary, directory):
    """The saved start precedes the CSS treatment. Witnessed input uses the treated box."""
    from .auradream_selection_evidence import _check_fixture_controls

    try:
        root = Path(directory).resolve()
        folder = (root / "percept-qualification").resolve()
        start = (folder / "suite-start.json").resolve()
        if folder.parent != root or start.parent != folder:
            return False
        scene = json.loads(start.read_bytes())
        if (summary["selection_probe"]["disk_free_mb"] != 512 * 1024 or not any(
                [word["text"] for word in row["words"]] == ["512.0", "GiB", "free"] for row in scene["text"])):
            return False
        if not _matches_layout(summary, scene):
            return False
        _check_fixture_controls(summary["selection_probe"])
        witness = summary.get("input_witnesses", {}).get("bin_opened")
        if witness is None:
            return True
        after = measured_box(summary["treatment"]["after"])
        return after.contains(witness["x"], witness["y"])
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False
