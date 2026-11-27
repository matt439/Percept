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

All six read the correct 98 open slots with observed evidence and applied the draft. All six fixtures disposed cleanly without writes or screenshots. The native Undo box started at y=744; raised at y=444. The constrained scanner begins reorienting from the preview action near the footer. The result shows sensitivity to this policy's search and the distance from its last fixation; it does not show that a real user prefers a footer. Before bounded cue selection and broad coverage were added, the constrained policy ran out of looks even on the native layout. The first successful browser matrix used 13 and 18 looks on native; separating rendered lines and verifying the geometry of the wrap changed those totals without changing the pass/miss pattern. Re-running the same matrix with a preregistered alternate scan strategy is a useful check against over-interpreting this one policy.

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

## Next validation step: compare with people

Freeze the layouts, tasks, stop criteria, and two different deterministic scan strategies before a small human pilot. For Undo, give participants only the task, not the button label's position; use two matched fictional drafts and counterbalance layout order and which draft goes with each layout. For Collection, ask participants to explain which two printing fields they need and point to the blank template without downloading it. Record correct answers, verified recovery, wrong turns and timeouts separately. Only count human fixations if actually measured; policy looks are not human seconds. Treat discrepancies as results: a placement could be hard for this scanner and easy for participants. Use early sessions to fix protocol ambiguities, not to tune the scanner and then score it on the same data. No human validation has been run. The presets are uncalibrated engineering conditions, not simulations of a diagnosis.
