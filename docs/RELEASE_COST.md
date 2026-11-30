# Preserve the cost of finding a control

A release path can require the policy to read the task's target within a declared number of paid looks and independently complete the task. Add `"max_first_read_looks": 13` to a path in the [release requirements file](RELEASE_REVIEW.md). The ceiling is inclusive. A ceiling of zero requires the target to be readable in the initial projection or before any paid look. If the path names another milestone, that milestone must also pass.

The comparison uses the task adapter's first-reading citation and counts accepted look actions before that projection. The saved baseline must establish every selected outcome within the ceiling. The review checks the fixture and frozen inputs, including the configured look allowance. A policy can spend its full 40-look allowance even when the release requires first reading within 13.

## A gallery recovery that takes one more look

At default text, the reference coverage search read Restore after **13 paid looks** with the native control moved to x=12 CSS pixels in the lightbox. It recovered the same drawing after **14 paid looks to first reading** when a revert put the control back at x=662. Both controls were at y=620. A release requiring recovery within 13 looks should keep the left placement. A ceiling of 14 or more admits the original placement on this measured path.

| Case | Current evidence | Release verdict |
| --- | --- | --- |
| Ceiling of 14 | The reference read Restore and clicked it at step 15 after 14 paid looks. The baseline read and clicked at step 14 after 13. Both independent checks passed. | `trace-changed`, exit 0 |
| Ceiling of 13 | The same verified recovery exceeded the ceiling by one look. The reading link opens step 15. | `lost`, exit 1 |
| Ceiling of 15 | The additional look stayed inside the declared ceiling. | `trace-changed`, exit 0 |
| Completion milestone alone | The policy recovered the drawing on both revisions. | `trace-changed`, exit 0 |
| Qualified miss | Moving Restore to y=1556 put it below the viewport. The reference stopped at step 41 after 40 looks with the target unread and the drawing still binned. | `lost`, exit 1 |
| Missing trace | A copy of the current fixture retained its qualification. Withholding its policy trace before rebuilding the matrix left the first reading and completion unavailable. | `inconclusive`, exit 2 |
| Changed allowance | The current run allowed one look against the baseline's 40. | `inconclusive`, exit 2 |
| Broken layout pair | Both policy episodes recovered the drawing. The comparison's second fixture failed to move its control to the requested upper-left position. | `inconclusive`, exit 2 |

## Reproduce the comparison

The command archives the pinned AuraDream source, creates disposable local revisions for the placements and revert, and runs the same registered search in ten fresh browser fixtures. It writes the Git bundles, matrices, requirements and portable review directories to a new destination.

```powershell
python -m percept.release_cost_demo --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --playwright C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core --output artifacts\release-cost
```

Open `reviews/one-over/index.html` for the 13-look decision. The brief includes the first divergence, both first-reading links and the independent outcomes. Each review directory carries its own baseline and current replay. The measured left placement was `81299c4ae791`, the revert was `5acd501c531e`, the off-screen placement was `0bab3786cec0` and the broken pair was `e981ee41c938`. The original AuraDream pin was `59c4bc4f68d0`.

The 30 November 2026 run is under `artifacts/m43-release-cost-final`. Moving the eight briefs and opening them in offline Chrome at 390 and 1280 CSS pixels verified 60 links at each width, including 36 projected-step links. The browser made no external requests. The relocated check is under `artifacts/m43-release-cost-relocated`.

The [seven existing release cases](RELEASE_REVIEW.md#qualification-on-30-november-2026) also reproduced their original exit codes and byte-identical `review.json` and `index.html` files using the archived matrices. The comparison against the earlier output is under `artifacts/m43-release-cost-legacy-01`.
