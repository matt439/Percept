# Where should recovery appear after an interruption?

Choose between two Undo placements in DeckLab and two Restore placements in AuraDream. Earlier DeckLab results favored different layouts depending on the order of search. In AuraDream both layouts returned the binned image to the gallery. This experiment asks whether those choices hold when a policy must deal with a neutral notice just as recovery becomes available. [Earlier results](VALIDATION.md#qualified-suite-on-30-november-2026)

All ten pairs qualified. Neither interrupted reference search recovered in DeckLab. Native Restore preserved every AuraDream recovery and took three fewer looks under the reference policy. [Measured outcomes and decisive steps](VALIDATION.md#recovery-placement-after-an-interruption)

## Conditions fixed before measurement

| Application | Recovery checkpoint | Candidate compared with native | Required policy conditions |
| --- | --- | --- | --- |
| DeckLab | Immediately after the browser verifies temporary Apply, before the policy sees the changed editor | Move the original Undo up 300 CSS px | Full structured control with coverage, foveated reference with coverage, foveated reference with top-to-bottom search |
| AuraDream | With the selected binned image open in the lightbox, before the first policy view | Move the original Restore to the measured upper-left position | Full structured control with coverage, foveated reference with coverage |

Run each layout and policy combination twice in fresh fixtures, once uninterrupted and once with the same neutral notice. That gives ten layout pairs and twenty episodes. Use the pinned DeckLab and AuraDream revisions, default text, pointer input, seed zero, and the standard 40-look, 60-action budgets. Keep the same deterministic actor in both conditions. A full structured actor can acquire the notice label immediately. A constrained actor spends ordinary looks to acquire new text. An admitted pointer action on the observed Resume button dismisses the notice. The policy then continues with its remaining budget.

The interrupted fixture must measure that the notice covers the task and receives the dismissal at the requested point. Verify that the same changed editor or binned image survives dismissal. In both conditions, verify actual control placement, task completion and fixture cleanup independently. Retain the distinction between a policy missing its opportunity to resume or recover and a fixture failing its checks. Leave a paired difference in looks to first reading unset when either layout lacks the reading.

## How to choose

Prefer a placement that gains a verified recovery after interruption and loses none in the other required searches or uninterrupted comparisons. If the two search strategies favor different placements, identify which strategy each preserves. When the interrupted trials tie, preserve any recovery available on only one layout in the uninterrupted trials and identify the condition that supports that choice. If verified recoveries tie across all conditions and at least one interrupted search recovers, keep native placement. If neither layout recovers after interruption, the decision stays open. A missing or unqualified required comparison also leaves the app decision open.

Deliver one recommendation per app with direct links to the projected notice, dismissal, and the read, action, or last unsuccessful search that explains the result. These measurements cover the specified deterministic policies.

## Reproduce the experiment

Use the [browser fixture prerequisites](ADAPTERS.md#try-a-worked-comparison) and select a fresh output directory. Both application checkouts supply pinned source to disposable fixtures. Preview the complete selection before running it.

```powershell
python -m percept.recovery preview
$deck = 'C:\Projects\DeckLab'
$aura = 'C:\Projects\AuraDream'
$pw = Join-Path $deck 'decklab\ui_review\node_modules\playwright-core'
python -m percept.recovery run --decklab $deck --decklab-python "$deck\.venv\Scripts\python.exe" --auradream $aura --auradream-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\recovery-comparison
```

Open `artifacts/recovery-comparison/report/index.html`. Copy the whole `report` directory to take both recommendations and their step citations offline. To rebuild that directory from saved fixture evidence, run the following command with a fresh output path.

```powershell
python -m percept.recovery replay artifacts\recovery-comparison --output artifacts\recovery-replay
```

## Compare Resume at the Apply point

The centered notice cost the outward reference search 23 looks before dismissal and the top-to-bottom search 18. To test whether those looks would help recover the editor, keep Undo at its native position and center the same 112 × 44 CSS-pixel Resume button on the preceding Apply click. The comparison uses default text, pointer input, a 393 × 852 viewport, and the original 40-look and 60-action limits.

Run the centered and Apply-point notices under full structured coverage, reference outward search and reference top-to-bottom search. Each has its own fresh no-notice control. A tenth fixture requests the Apply-point placement and intentionally leaves Resume centered. Its ordinary Apply and Resume clicks must work and its requested placement must fail qualification.

```powershell
$deck = 'C:\Projects\DeckLab'
python -m percept.resume preview
python -m percept.resume run --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\resume-at-apply
python -m percept.resume replay artifacts\resume-at-apply --output artifacts\resume-at-apply-replay
```

Open `artifacts/resume-at-apply/report/index.html` for the decision and cited steps. The portable page shows looks spent through Apply, on the notice, and in the editor after dismissal. Opening the editor and restoring its original state are separate milestones. A missed Resume stays visible in the comparison, and a difference in looks to first reading requires a reading on both layouts. Prefer moving Resume if it gains an independently verified editor recovery and loses none across the three interrupted comparisons.
