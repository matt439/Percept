"""Recheck the browser witnesses for the guided Commander correction fixture."""
import json

from .matrix import measured_box


TARGET = "Marwyn, the Nurturer"
OTHER = "Azami, Lady of Scrolls"
TYPO = "Marwym"
QUERY = "Marwyn"
MESSAGE = "No available commander matches “Marwym”."


def _placement(proof, layout):
    if proof["layout"] != layout or proof["qualified"] is not True:
        return False
    before, after, field, message, area = (measured_box(proof[key]) for key in
                                           ("before", "after", "field", "no_match_box", "area"))
    if not all((before, after, field, message, area)):
        return False
    stationary = before == after
    beside = (0 <= after.x - field.x - field.width <= 12 and after.y < field.y + field.height
              and after.y + after.height > field.y and before.y - after.y > 1)
    return (proof["text"] == "Try Marwyn" and proof["field_hittable"] is True and proof["text_visible"] is True
            and field == measured_box(proof["original_field"]) and message == measured_box(proof["original_message"])
            and area.fits(message) and before.y >= area.y + area.height - 0.5
            and (before.width, before.height) == (after.width, after.height)
            and (stationary if layout == "native" else layout == "field-guidance" and beside))


def _unsaved(editor):
    before, after = editor["before"], editor["after"]
    return (editor["unsaved_route"] is True and before["dialog_open"] is False
            and before["saving"] is False and after["saving"] is False
            and before["title"] == after["title"] and before["lists"] == after["lists"]
            and isinstance(before["lists"], dict) and all(cards == [] for cards in before["lists"].values()))


def _control(record, kind):
    # The wrong-card control corrects to Marwyn, then enters Azami and opens its
    # real detail. The evaluator must still reject this path from the same typo.
    wrong, repeated = kind == "wrong_card", kind == "uncorrected"
    queries = [TYPO, TYPO if repeated else QUERY]
    if wrong:
        queries.append("Azami")
    edits = record["inputs"]
    values = ["", *queries]
    if len(edits) != len(queries) or len(record["selections"]) != len(queries) - 1:
        return False
    for event, before, after in zip(edits, values, queries):
        if (event["trusted"] is not True or event["focused"] is not True or event["type"] != "insertText"
                or event["before"] != before or (event["start"], event["end"]) != (0, len(before))
                or event["text"] != after or event["after"] != after):
            return False
    for key, value in zip(record["selections"], queries):
        if (key["trusted"] is not True or key["focused"] is not True or key["value"] != value
                or key["key"].lower() != "a" or not (key["ctrl"] is True or key["meta"] is True)):
            return False
    expected_queries = ["", *queries]
    searches = [row for row in record["requests"] if row["operation"] == "search"]
    results = {"": [TARGET, OTHER] if wrong else [TARGET], TYPO: [], QUERY: [TARGET], "Azami": [OTHER]}
    if ([(row["query"], row["matches"]) for row in searches] != [(q, results[q]) for q in expected_queries]
            or any(row["operation"] not in ("search", "detail") for row in record["requests"])):
        return False
    target = OTHER if wrong else TARGET
    details = [row["candidate"] for row in record["requests"] if row["operation"] == "detail"]
    clicks = record["clicks"]
    if repeated:
        selected = not details and not clicks and record["detail"] is None and record["heading"] != TARGET
    else:
        selected = (len(clicks) == 1 and clicks[0]["trusted"] is True and clicks[0]["pointer"] is True
                    and clicks[0]["pointer_ordinal"] == 1 and clicks[0]["query"] == queries[-1]
                    and clicks[0]["candidate"] == record["detail"] == record["heading"] == target and details == [target]
                    and record["requests"][-1]["operation"] == "detail")
    expected = dict(initial_no_match=True, corrected_query=not repeated, selected_commander=kind == "correct",
                    editor_unsaved=True, repeated_mistype=repeated, verified_success=kind == "correct")
    return selected and _unsaved(record["editor"]) and all(record["evaluation"][k] is v for k, v in expected.items())


def correction_fixture(case, directory):
    """A successful policy claim cannot qualify a misplaced cue or a broken control."""
    from .focused_edit import verified
    try:
        probe = (directory / "focused-edit.json").resolve()
        if probe.parent != directory.resolve():
            return False
        prerequisite = json.loads(probe.read_bytes())
        record = case["correction"]
        start = record["start"]
        return (verified(prerequisite) and prerequisite["browser_version"] == case["browser_version"]
                and prerequisite["playwright_version"] == case["playwright_core_version"]
                and start["typo"] == TYPO and start["message"] == MESSAGE and start["result_count"] == 0
                and start["focused"] is True and start["empty_response"] is True
                and _placement(case["treatment"], case["layout"])
                and all(_control(record["controls"][kind], kind) for kind in ("correct", "uncorrected", "wrong_card")))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
        return False
