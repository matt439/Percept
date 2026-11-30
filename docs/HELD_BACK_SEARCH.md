# Which layout choices survive unfamiliar searches?

Keep native Undo for the outward search and raised Undo for the top-to-bottom search when the reference policy starts at the center of the draft preview. Both choices survived the alternate wording and the added help label. Starting in the corner removed the opportunity to compare Undo. All six policies stopped before applying the draft.

Keep the native **Build from my cards** position when the priority is selecting Marwyn from the empty editor. The outward search selected Marwyn on native in all four conditions. Moving Build below the heading occasionally let a different policy open search, but none of the 12 moved-entry episodes selected the card.

## Predictions and outcomes

The experiment froze the exact executable searches, both prompts for each task, starting points, pinned DeckLab revision and a two-layout outcome prediction for each of 24 pairs. The two existing Undo strategies and the outward Commander search had earlier measured baselines. The transferred cue-following search and the top-to-bottom Commander entry search were predictions. The three unfamiliar cases were each predicted to preserve that strategy's baseline outcome.

| Task and reference search | Frozen prediction | Original | Corner start | Paraphrase | Help label |
| --- | --- | --- | --- | --- | --- |
| Restore editor, outward | Native only | Native only | Before Apply | Native only | Native only |
| Restore editor, top-to-bottom | Raised only | Raised only | Before Apply | Raised only | Raised only |
| Restore editor, cue-following | Raised only | Before Apply | Before Apply | Before Apply | Before Apply |
| Select Marwyn, outward | Native only | Native only | Native only | Native only | Native only |
| Select Marwyn, top-to-bottom | Moved only | Neither | Neither | Neither | Neither |
| Select Marwyn, cue-following | Native only | Neither | Neither | Neither | Neither |

All 24 pairs qualified. Ten predictions matched both layout outcomes and 14 missed. Among the 18 held-back pairs, 16 repeated their observed baseline outcomes, including repeated misses. Seven matched the frozen prediction. The two changes from baseline were the corner-start Undo comparisons under outward and top-to-bottom search. The independent evaluators verified six editor recoveries out of 24 Undo episodes and four intended selections out of 24 Commander episodes. Those four also completed the later draft and recovery steps. Each of the 48 isolated fixtures cleaned up.

In the portable replay, pair 3 shows the cue-following policy trying a visible cue at step 5, returning to its sweep at step 6 and citing the slot count at steps 19 and 23. It ended at step 41 without clicking Apply in either layout. Pairs 4–6 show the same missing prerequisite from the corner. In the successful centered-start comparisons, outward recovered on native at step 17 and top-to-bottom recovered on raised at step 36.

Pair 16 shows the corner-start outward search selecting Marwyn on native at step 17 and restoring the editor at step 35. On the moved layout it opened Build at step 12 and stopped before reaching the search sheet. Pair 18 shows how much farther another search could get with the same placement. The corner-start cue follower opened Build at step 2 and opened the sheet at step 38. It exhausted 40 looks without selecting Marwyn. Each pair links its forecast, outcome, verified prerequisites and final search to the projected views, actions and receipts.

## Conditions

- The original 393 × 852 CSS-pixel viewport, default text, reference profile, 40-look budget, private evaluator and task data stayed fixed. Each layout received a new process, pinned fixture and browser context.
- The fixation case moved the starting point from (196.5, 426) to (18, 40). The paraphrase case changed only the task wording. Each deterministic policy parsed the prompt into its requested actions. The replay displays the exact prompt.
- The distractor case added the noninteractive words **Help and tips** at (278, 170) CSS pixels on the initial screen until the first ordinary click. The fixture checked the visible words, unchanged original text and controls, and the absence of any covered input target. The policy received the same instructions as in the original condition.
- The top-to-bottom strategy changed how the policy searched for Undo or Build. Its other stages retained their existing searches. The cue follower used the controlled benchmark's nearest visible control cue and switched to a sweep after an unproductive look. Only observations available to the policy could guide these choices.

## Reproduce

Use the [pinned DeckLab prerequisites](ADAPTERS.md#try-a-worked-comparison). Freeze into a new directory before opening the fixtures. The runner executes the sealed source snapshot and claims the evidence directory for one execution.

```powershell
python -m percept.heldback_search freeze --output artifacts\heldback-example
python -m percept.heldback_search run artifacts\heldback-example --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 4
python -m percept.heldback_search replay artifacts\heldback-example --output artifacts\heldback-rebuilt
```

Open `replay/index.html` beneath a new run directory or `index.html` beneath the rebuilt directory. The recorded run is `artifacts/heldback-search-release`, with declaration SHA-256 `5881e87b6d615830b275808d058022581d74225c93a2b2f021493680eae6fe4c`. Its final brief is `reviewed-replay/index.html`. The experiment used DeckLab `f2ec34ac8aba`, Chrome 158.0.8127.37 and Playwright 1.65.0.

The current search implementation reproduced all 1,883 actions and admitted look decisions against the saved observations and receipts. The application worker, search behavior and predictions stayed fixed. Later edits to the shared broker and catalog added checks for the separate Commander correction task. The reviewed runner also guards archived evidence on a repeated invocation and checks each pre-treatment capture against the original search. Rechecking the saved fixtures reproduced every endpoint, milestone and qualification. All 24 pre-treatment captures per task were byte-identical.

Two exports of the final brief matched byte-for-byte, with SHA-256 `25f41a0e54323938eeec5aa8a9b27fceba240ccc3d33bbffce49635791375aa7`. Offline Chrome at 390 and 1280 CSS pixels verified all 5,893 links and 246 distinct step citations in a relocated copy. The receipt is `artifacts/m16-19-replay-audit/heldback-reviewed-release.json`.
