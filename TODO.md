# TODO: open work

Keep only open tasks here.

## Now

- **Fix sticky-bar overlap during `scrollIntoView` tap in `percept/stress/cdp_driver.mjs`.**
  On `phone-more-sheet × phone-320` (`320×568`), `#more-options` was tapped after `scrollIntoView({ block: 'center' })` and `#more-sheet.open` timed out. Verify whether a sticky bar covered the target and add safe scroll-offset handling before tapping.
- **Validate portability with a second app spec.**
  Add a minimal `stress` and `explore` spec for a second real app (e.g. DeckLab or your next project) to confirm onboarding takes under 15 minutes with zero harness changes.
- **Optional: A-vs-B comparison view in `percept/explore/report.py`.**
  Support comparing newcomer walkthroughs side-by-side across two branches/layouts (steps, verified pass, no-effect clicks, and confusion notes).
- **Optional: additional VLM backends in `percept/explore/backends.py`.**
  Add native Gemini or Anthropic REST adapters alongside `OpenAICompatBackend` if needed.
