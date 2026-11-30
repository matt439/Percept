# Review a revision against required paths

A release can require native Restore to return a binned drawing, for example, while allowing the number or content of projected steps to change. Declare the paths before comparing the revision. Save the baseline once, then run the review against a revision-aware suite matrix.

```powershell
python -m percept.history save artifacts\original\matrix.json --store artifacts\release-baselines --name original
python -m percept.history review artifacts\revision\matrix.json --store artifacts\release-baselines --baseline original --expect application-revision --requirements required-paths.json --output artifacts\revision-review
```

Use the [baseline selector](RELEASE_SELECTION.md) to inspect verified outcomes, open their replay steps and export a requirements file. The following `required-paths.json` asks about the final observed return of the image on the native layout. Omitting `milestone` selects the independent completion verdict. Add paths to require other tasks, placements, profiles, renderings or searches. An interrupted task also needs its recorded `recovery_condition`.

```json
{
  "name": "Gallery recovery",
  "application": "auradream",
  "paths": [
    {
      "name": "Return the drawing from the native lightbox",
      "scenario": "gallery-restore",
      "task": "gallery-restore",
      "layout": "native",
      "side": "baseline",
      "profile": "full",
      "rendering": "default",
      "scan_strategy": "coverage",
      "milestone": "The binned image returned to the gallery"
    }
  ]
}
```

| Exit | Machine verdict | How to use the review |
| --- | --- | --- |
| 0 | `preserved` | All required outcomes are still verified. |
| 0 | `trace-changed` | All required outcomes are still verified. Inspect the first changed projection and the later evidence for the required milestone. |
| 1 | `lost` | At least one compatible, qualified path lost a required outcome. Inspect that path before accepting the revision. |
| 2 | `inconclusive` | Inspect the listed missing conditions, qualification failures or incompatible inputs, then repeat the affected comparison. A command or input error also exits 2 and may prevent writing a report. |

`review.json` and `index.html` describe the same declared paths. The HTML links separately to the earliest divergence and the evidence that decides a path. Copy the whole review directory to take its two standalone replays with it. An omitted task or a task the baseline never established cannot pass a requirement. Use `--expect unchanged` for a repeated source revision.

To limit how long discovery can take on a path, add `max_first_read_looks` to its requirements. The [paid-look comparison](RELEASE_COST.md) shows how a 13-look ceiling caught a slower Restore even though the policy recovered the drawing.

For an external application, pass the same trusted `--adapter PATH` used by the suite to each history command. A separate repeat of the course's full structured checklist comparison preserved the native reset under a baseline saved from the four-pair authoring run. [External application setup](EXTERNAL_APP.md)

## Reproduce the seven review cases

The two controls add a CSS rule in a disposable AuraDream clone. One keeps native Restore visible after moving it twelve CSS pixels. The other prevents Restore from moving to its requested upper-left placement. Each matrix carries the observed browser input, recovery outcome, geometry and cleanup from fresh fixtures. The [revision history demonstration](VALIDATION.md#a-lost-restore-milestone-across-revisions) supplies the original, repeat, loss, revert and changed-budget matrices. The two-task suite supplies the accepted baseline for the missing-task check. Generate these measurements with one stable Percept checkout and the [local fixture prerequisites](ADAPTERS.md#try-a-worked-comparison).

```powershell
$aura = 'C:\Projects\AuraDream'
$fixture = Join-Path $aura '.venv\Scripts\python.exe'
$pw = 'C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core'
python -m percept.history_demo --auradream $aura --fixture-python $fixture --playwright $pw --output artifacts\review-history
python -m percept.suite run --app auradream --auradream $aura --fixture-python $fixture --playwright $pw --scenario gallery-restore --scenario setup-recovery --rendering default --profile full --strategy coverage --output artifacts\review-multi-task
python -m percept.release_review_fixtures --auradream $aura --fixture-python $fixture --playwright $pw --output artifacts\review-controls
python -m percept.release_review_demo --history artifacts\review-history --suite artifacts\review-multi-task\matrix.json --controls artifacts\review-controls --output artifacts\release-review
```

The final command uses only the saved inputs. It creates named requirements and baselines, invokes the review command for each case, checks the command's exit code against the recorded verdict and verifies the original baseline files byte for byte. It then explicitly accepts the revert under a new name and checks its parent snapshot hash.

## Qualification on 30 November 2026

**Keep Restore visible in the lightbox.** Native Restore recovered the drawing at the original pin and after the revert. Moving it up 12 CSS pixels also preserved recovery under both tested searches. Moving it below the viewport lost the full structured path. These results apply to the default desktop rendering, the declared policies and the pinned gallery task.

| Review directory | Exit and verdict | Evidence |
| --- | --- | --- |
| `unchanged` | 0, preserved | The full structured policy recovered the drawing at step 1 on both placements at `59c4bc4f68d0`. The repeat reproduced the projected steps. |
| `trace-only` | 0, trace-changed | At `1f0e259a4450`, native Restore moved from (662, 620) to (662, 608) CSS px. The reference policy first saw a different projection at step 13 and verified recovery at step 15 on both revisions. The full structured policy diverged and restored at step 1. |
| `lost-restore` | 1, lost | At `0bab3786cec0`, native Restore moved below the lightbox to y=1556. Step 1 first diverged. The original verified native recovery at step 1. The changed run ended without recovery at step 41. Upper-left Restore still recovered at step 1. |
| `reverted` | 0, preserved | At `eca210337a41`, reverting the stylesheet restored the original tree and both verified paths. |
| `omitted-placement` | 2, inconclusive | At `e981ee41c938`, the candidate stayed in its original position under both profiles. All four episodes independently restored the drawing, but each candidate failed placement qualification. The review reported the broken pair. |
| `missing-task` | 2, inconclusive | The baseline included gallery and composer recovery. The current matrix contained only gallery recovery. It preserved the measured gallery path and identified the missing composer task with its baseline step 2. |
| `budget` | 2, inconclusive | Reducing the look limit from 40 to 1 changed a frozen input. The review identified the exact budget change on both required placements. |

The saved seven-case output is `artifacts/m22-reviewed-release`. Its three starting baselines retained all nine files with matching SHA-256 digests throughout the reviews and acceptance. The new `approved-revert` entry names `original` as its parent and records its snapshot digest. The twelve fresh small-move and omitted-placement control episodes all disposed their fixtures. A relocated copy of the seven briefs opened in offline Chromium with all 51 distinct links across the reports working, including 30 exact projected-step links and zero HTTP requests. The earlier complete DeckLab suite repeat lacked matched revision-review provenance, so the trace-only case uses the two matched AuraDream measurements above. [Earlier DeckLab repeat](VALIDATION.md#decklab-after-the-port)
