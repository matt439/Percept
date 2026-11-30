"""Clock schedules fixed before opening the timing fixtures. All times are virtual milliseconds."""

EXPIRY_MS = 2000
VARIANTS = ("timed", "persistent")
SCHEDULES = {
    "before": {"look_ms": 1998, "pointer_ms": 1999},
    "at": {"look_ms": 2000, "pointer_ms": 2001},
    "delayed": {"look_ms": 2001, "pointer_ms": 2002},
    "click-at": {"look_ms": 1999, "pointer_ms": 2000},
    "click-after": {"look_ms": 1999, "pointer_ms": 2001},
    "delayed-repeat": {"look_ms": 2001, "pointer_ms": 2002},
}
APP_SCHEDULES = ("before", "delayed")
PRIORITY = (
    "Preserve verified recovery when the first observation is delayed. Prefer persistence if it gains "
    "a delayed recovery and preserves the recovery seen before expiry. Leave the choice open when "
    "the required fixtures, clock observations, or independent outcome evidence are incomplete."
)
CLOCK_RULE = (
    "The recovery cue appears at virtual time 0. The timed cue expires at 2000 ms unless already "
    "used. The persistent cue remains until used. The observation phase advances the clock to "
    "look_ms. All charged looks in that phase take place at the same time. An admitted pointer "
    "action advances the clock to pointer_ms immediately before dispatch. Captures, evaluation "
    "and stop do not advance the clock."
)
