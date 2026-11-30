# What should a result list show while a search is pending?

**Clear the previous rows if the first readable result must belong to the corrected query.** With a delayed response, clicking the first readable row opened Birch while Cedar was pending. Clearing the row made Cedar the first readable result. A policy that checked the name opened Cedar at the same virtual time on both layouts.

## Reproduce the scene

From Percept, use the DeckLab checkout containing the pinned Playwright dependency and a fresh output directory.

```powershell
python -m percept.pending_search --decklab C:\Projects\DeckLab --output artifacts\pending-search
```

Open `artifacts/pending-search/index.html`. Each result links to a projected view, action and receipt. The HTML works after copying it by itself. The `pending-search/` subdirectory contains the frozen inputs, private browser witnesses, projected steps and derived results. To rebuild and compare the verdict from those files with the current source, run the following command.

```powershell
python -c "from percept.pending_search import recheck_scene; print(recheck_scene('artifacts/pending-search')[0]['decision'])"
```

## What the browser measured

Both layouts start with a 140 × 44 CSS-pixel Birch result button centered in a 400 × 600 viewport. The focused search field contains the selected text `Birch`. Its refresh request is already in flight. Each policy inserts `Cedar` through the observed field at virtual time zero. Both layouts show the same `Searching` status until Cedar arrives. Only the treatment of the cached button differs.

The first-row policy opens the first readable result during the selection phase. The name-checking policy requires a result button labelled Cedar. Both can make a look at the center of the result area at each checkpoint. The reference condition requires a paid look after a replacement. The full structured condition sees current text immediately within its projection limits. Looks and clicks take place with the fixture clock paused. The delays below describe response delivery in the fixture.

| Schedule | Birch refresh | Cedar response | First-row policy, keep | First-row policy, clear | Name-checking policy on both |
| --- | ---: | ---: | --- | --- | --- |
| Immediate | 1 ms, first | 1 ms, second | Cedar at 1 ms | Cedar at 1 ms | Cedar at 1 ms |
| Delayed | 1 ms | 100 ms | Birch at 1 ms | Cedar at 100 ms | Cedar at 100 ms |
| Out of order | 200 ms | 100 ms | Birch at 1 ms | Cedar at 100 ms | Cedar at 100 ms |

In both profiles, the two delayed schedules accounted for all four wrong selections among the 24 design runs. Keeping Birch opened a detail 99 virtual milliseconds earlier on those paths, but the detail belonged to the previous query. The independently recorded click recipient and displayed detail agreed in all runs. The late Birch refresh left the Cedar result in place at 200 ms.

The reference reader used one look to reach Cedar on an immediate response and two on every successful delayed path. For the full control the corresponding costs were zero and one. Its single look was made while waiting for a readable match. On the four paths that never read Cedar, the paired difference in looks to its first reading is unset.

## Replay the wrong selection and the stale input

In the reference `delayed-keep-reference-first-row` run, step 4 shows Birch and the accepted click. In `delayed-clear-reference-first-row`, step 4 shows only Searching, step 5 pays for a look after the response changes the list, and step 6 shows Cedar and the accepted click. Both layouts reproduced the entire projected trace and browser witness in fresh delayed first-row repeats.

The separate `delayed-keep-reference-stale` probe formed its pointer proposal from the paid Birch reading at 1 ms. Before dispatch, the clock advanced to 100 ms and Cedar occupied that exact hit area. Step 4 received a stale receipt and produced no browser click. Step 5 acquired the replacement text. Step 6 opened Cedar through the current view.

All 27 disposable scenes qualified with Playwright Core 1.65.0 and Chromium 158.0.8127.37. Each closed its context. Fixture checks cover requests, response identities, the visible pending label, row geometry and the hit target. The independent policy verdict checks the projected reading, native input event and rendered detail. These measurements support the two specified policies, the centered result position and the three frozen schedules.
