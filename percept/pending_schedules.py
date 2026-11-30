"""Virtual response times in milliseconds after the corrected query is entered at zero."""

SCHEDULES = {
    "immediate": {"first_ms": 1, "second_ms": 1},
    "delayed": {"first_ms": 1, "second_ms": 100},
    "out-of-order": {"first_ms": 200, "second_ms": 100},
}
CHECKPOINTS = (1, 100, 200)
