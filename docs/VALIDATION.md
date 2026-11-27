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

Results from `artifacts/layout-pair-002/matrix.json`:

| Profile | Native: looks / outcome | Raised: looks / outcome |
| --- | --- | --- |
| Full structured control | 0 / pass | 0 / pass |
| Foveated reference | 13 / pass | 40 / did not locate Undo |
| Narrow field | 18 / pass | 40 / did not locate Undo |

All six read the correct 98 open slots with observed evidence and applied the draft. All six fixtures disposed cleanly without writes or screenshots. The native Undo box started at y=744; raised at y=444. The constrained scanner begins reorienting from the preview action near the footer. The result shows sensitivity to this policy's search and the distance from its last fixation; it does not show that a real user prefers a footer. The preceding policy used up 40 looks on native, before bounded cue selection and broad coverage were added. Re-running the same matrix with a preregistered alternate scan strategy is a useful check against over-interpreting this one policy.

## Second workflow: empty Collection CSV guidance

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task csv-guidance --output artifacts\csv-guide
```

The trusted screenless qualification opens Add cards, Import a list and the CSV disclosure. It independently verifies that the name-only guidance asks for set and number, the disclosure clarifies set code and collector number, and the blank template control is rendered. It stops before any download or upload and verifies the empty collection is restored. This was verified in `artifacts/csv-guidance-001`. Unlike the Marwyn task, CSV guidance currently has only a trusted qualification, not a completed observation-policy episode. The template can fall below the viewport, so a live policy needs bounded ordinary scrolling rather than a private locator-driven scroll.

An independent human pilot is still needed before claiming that Percept predicts human usability.
