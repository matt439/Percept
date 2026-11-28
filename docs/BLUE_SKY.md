# Percept Blue Sky

## The big idea

Could Percept help us design interfaces that are easy to recover in, even when someone takes a wrong turn or misses the first cue?

In DeckLab, both constrained profiles found Undo in its native position when they searched outward from where they had just acted. When they searched the same grid from top to bottom, both profiles found Undo only in the raised position. In each case the other position went unread within the same 40-look budget. [Undo scan strategy comparison](VALIDATION.md#undo-scan-strategy-comparison)

## What Percept could become

Imagine comparing two designs before either ships. Give Percept a task like “try this draft and get back to where you started.” It runs the task from several starting states and shows where each route breaks down. A designer can see whether the policy never reached the relevant part of the screen, looked there without acquiring the label, or read it and took a different action. The same setup could help test onboarding, error recovery, and whether someone can pick up where they left off.

## Ideas worth exploring

- **Replay the moment the designs diverge.** Put two traces side by side and align them at the last shared milestone. Start with the moment the policy applies the draft. Show what it could see, which words it acquired, and what it did next.
- **Design for the way back.** Try a recovery control next to the status, next to the action that changed the state, and in a persistent location. See which placements remain discoverable when the policy returns to the task after a wrong turn or interruption.
- **Catch discoverability regressions before release.** Give teams a small set of fixture tasks with important milestones to verify. A pull request could show which milestones a search strategy has started missing and link to the relevant point in the trace.

## Open questions

- If two search strategies disagree, what evidence would a designer need before changing the interface?
- Which parts of a replay would also explain where a participant in a usability test got stuck?
- What workflow outside DeckLab would best test whether the approach transfers?

The smallest prototype could replay the existing Undo traces side by side. It would show where the two searches split after applying the draft and when each policy first read Undo or ran out of looks.
