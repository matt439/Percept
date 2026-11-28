# Validation notes

## Synthetic comparison

At seed 0, all six runs passed the private evaluator. This is one deterministic policy and two layouts, not six independent users.

| Field condition | Undo near status | Undo farther away |
| --- | ---: | ---: |
| Foveated reference | 2 looks | 21 looks |
| Narrow field | 4 looks | 32 looks |
| Full structured control | 0 looks | 0 looks |

In the synthetic task the first reading of Undo was the final deliberate look. The rule-based policy knows the task's visible action words but not the target locations. These measurements describe the policy and fixture. They do not establish human timing, clinical impairment, or the relative impact of UI layouts in production.

## Pinned DeckLab browser qualification

Supply a DeckLab checkout that already has the review tool's exact Node dependencies and a Python with its fixture dependencies. The command archives only tracked files from the pinned commit; it does not check out a branch or modify the working copy. It starts an owned, separate fixture and disposable browser context, records no screenshot, and has no live household database access. The dry-run API and separately suppressed telemetry are kept distinct from writes.

From Percept on MattPC:

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\decklab-check
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --policy full --output artifacts\decklab-full
```

For an independent trial use a new output directory and `--policy reference` or `--policy narrow`. Every episode starts at the same seeded Marwyn preview. The scripted qualification and policy are separate paths:

- The browser qualifier verifies **98 open slots** from measured DOM word ranges and clicks each control by its actual CSS coordinate. It checks that temporary application and Undo restore the original editor title and card lists, and that no persistent write is requested.
- The policy gets the projected visual observations only and asks the broker to perform bounded point clicks. Its completion claim is checked separately against editor state and the task answer. The full-structured condition relaxes the field but still has schema and projection caps.
- A successful process exit confirms isolation, evidence, and clean disposal; it does not imply the policy passed. Read the separate `policy.evaluation` and `policy.metrics` in `percept-qualification/summary.json`. `policy-trace.json` contains the projected views, actions and receipts. Raw preview/apply/restore captures are separate private evidence and should not be given to a policy.
- The word-range extractor is scoped to the open dialog or the main editor, using viewport checks and centre hit-testing. It does not prove glyph visibility, resolve complex backgrounds, or expose an assistive-technology channel. The experimental viewport shape and read limits are not a medical model.

## Paired browser layout experiment

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\decklab-pair
```

The matrix starts six independent fixtures. It verifies the pinned source, cleanup, absence of image artifacts and persistent writes, stable input hashes, and measured Undo displacement. The only treatment is a fixture-local 300 CSS-pixel upward translation of the original Undo node after apply. It does not change its text, width, handler, or the other controls' layout. The treatments use identical rules, starting fixation, seed and 40-look budget; the policy is not told the treatment or the DOM selector. In this prototype, arithmetic differences are withheld when an Undo read is censored.

Final regression results from `artifacts/layout-pair-verified/matrix.json`:

| Profile | Native: looks / outcome | Raised: looks / outcome |
| --- | --- | --- |
| Full structured control | 0 / pass | 0 / pass |
| Foveated reference | 15 / pass | 40 / did not locate Undo |
| Narrow field | 20 / pass | 40 / did not locate Undo |

All six read the correct 98 open slots with observed evidence and applied the draft. All six fixtures disposed cleanly without writes or screenshots. The native Undo box started at y=744; raised at y=444. The constrained scanner begins reorienting from the preview action near the footer. The result shows sensitivity to this policy's search and the distance from its last fixation; it does not show that a real user prefers a footer. Before bounded cue selection and broad coverage were added, the constrained policy ran out of looks even on the native layout. The first successful browser matrix used 13 and 18 looks on native; separating rendered lines and verifying the geometry of the wrap changed those totals without changing the pass/miss pattern.

### Undo scan strategy comparison

Both strategies read the preview and apply the draft using the existing policy. After apply, `coverage` alternates between its fixation-relative sweep and observed cues. `top-to-bottom` visits the same grid points in fixed row-major order, starting at the top left. Row fractions are .06, .19, .32, .45, .58, .71, .84, and .94 of viewport height. Column fractions are .125, .31, .50, .69, and .875 of viewport width. The sweep takes its look points from viewport dimensions and visit history. Both strategies click a readable, permitted Undo control as soon as they observe it.

Run both native and raised Undo for all three profiles, each in a fresh fixture. Use seed 0, the existing 40-look episode budget, and the same evaluator. Record whether Undo was read, the episode look count at first reading, total looks, and whether the original draft was restored. If either layout never reveals Undo, leave the paired difference in looks to first reading unset.

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --scan-strategy coverage --output artifacts\undo-scan-coverage
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --scan-strategy top-to-bottom --output artifacts\undo-scan-top-to-bottom
```

Results from `artifacts/undo-scan-coverage/matrix.json` and `artifacts/undo-scan-top-to-bottom/matrix.json`. Each cell gives total episode looks and the outcome. A pass required reading Undo and restoring the draft.

| Strategy | Profile | Native Undo | Raised Undo |
| --- | --- | --- | --- |
| Coverage | Full structured control | 0 / pass | 0 / pass |
| Coverage | Foveated reference | 15 / pass | 40 / Undo unread |
| Coverage | Narrow field | 20 / pass | 40 / Undo unread |
| Top to bottom | Full structured control | 0 / pass | 0 / pass |
| Top to bottom | Foveated reference | 40 / Undo unread | 34 / pass |
| Top to bottom | Narrow field | 40 / Undo unread | 35 / pass |

All 12 episodes qualified. For each profile, the actions through applying the draft matched across both layouts and strategies. The reference profile spent 13 looks before applying and the narrow profile spent 14. Under the top-to-bottom sweep, both reached raised Undo within the remaining budget and exhausted it before reaching native Undo. The layout with successful recovery changed with the scan order for both constrained profiles.

## Second workflow: empty Collection CSV guidance

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task csv-guidance --output artifacts\csv-guide
```

Run all three observation-policy conditions in fresh fixtures:

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task csv-guidance --output artifacts\csv-matrix
```

The scripted baseline and live policy both start at an empty Collection. The policy finds **Add cards**, opens **Import a list**, expands the CSV help, and reports **set code**, **collector number** and whether it found the blank template control. It reports separately cited text for the two fields and for the template. The evaluator verifies those observations against the actual open disclosure and the template's current measured visibility. The template is never clicked; the trusted wrapper closes the sheet after the episode and checks the original empty view. It verifies no file picker, downloads, persistent writes or screenshots. A qualified matrix means the evidence and isolation checks passed, not that every policy succeeded.

The actor can issue a bounded wheel only at a point within an observed region. Actual browser input moves a nested sheet or the root as appropriate. The broker tracks scroll offsets privately, invalidates acquired text when the scene changes, and does not reveal a new label to a constrained profile until a charged look. A blocked or exhausted wheel is recorded separately from real movement. Long labels can be read from a visible edge, without admitting their remaining text or the rest of the control as a click target. The CSV policy uses a leading-edge/fold scan and can reassemble short adjacent or wrapped fragments, with each observed piece cited. These heuristics are task-informed, not a general purpose reader.

In `artifacts/csv-matrix-verified/matrix.json`, all three profiles passed in independently qualified fixtures:

| Profile | Looks | Wheel attempts / actual moves |
| --- | ---: | ---: |
| Full structured control | 0 | 1 / 1 |
| Foveated reference | 21 | 1 / 1 |
| Narrow field | 35 | 2 / 1 |

## Deferred human validation pilot

Participant sessions are deferred until time and willing participants are available. See the [active engineering work](../TODO.md#now).

Freeze the layouts, tasks, stop criteria, and two different deterministic scan strategies before a small human pilot. For Undo, give participants only the task, not the button label's position; use two matched fictional drafts and counterbalance layout order and which draft goes with each layout. For Collection, ask participants to explain which two printing fields they need and point to the blank template without downloading it. Record correct answers, verified recovery, wrong turns and timeouts separately. Only count human fixations if actually measured; policy looks are not human seconds. Treat discrepancies as results: a placement could be hard for this scanner and easy for participants. Use early sessions to fix protocol ambiguities, not to tune the scanner and then score it on the same data. No human validation has been run. The presets are uncalibrated engineering conditions, not simulations of a diagnosis.
