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

Observed on MattPC with the pinned fixture: the scripted qualification and full structured policy passed. The foveated reference correctly reported 98 and applied the draft but did not find Undo within 40 looks. The narrow-field run correctly reported 98 but did not apply the draft within 40 looks. Those are policy failures with successful fixture cleanup, not successful task completions or human findings.

For the next calibration, separate failure to locate text from failure to integrate wrapped fragments, then run a matched label/layout change with the same search policy and budgets. Keep raw browser errors out of policy inputs. Use an independent human pilot before reporting that the prototype predicts human usability.
