"""Match footer count wraps while keeping the short Apply label and both Undo routes fixed."""
from .default_preview_evidence import TRIALS, read_preview_pairs


ARMS = {
    "current": dict(apply_label="short", count_placement="beside-actions"),
    "together": dict(apply_label="short", count_placement="beside-actions-together"),
}


def read_pairs(folder, width, rendering):
    """Require the candidate to start from the measured control footer in each fresh fixture."""
    pairs = read_preview_pairs(folder, width, rendering, ARMS)
    for pair in pairs:
        current, together = (pair["geometry"][arm] for arm in ARMS)
        if (not current.get("footer_before_grouping_sha256")
                or current["footer_before_grouping_sha256"] != together["footer_before_grouping_sha256"]):
            raise ValueError("The two arms did not start from the same measured footer before grouping the count")
        if (current["buttons"]["Apply"] != together["buttons"]["Apply"]
                or pair["current"][0]["boxes"] != pair["together"][0]["boxes"]):
            raise ValueError("The paired footers must preserve the Apply button and both Undo placements")
    return pairs
