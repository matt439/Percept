# Return position in the AuraDream recycle bin

**Restore the previous position for the reference viewport sweep when Lighthouse sits beside Harbour.** That was the only measured search that restored Lighthouse. When the two images were farther apart, neither layout preserved this path. A requirement to support both orders leaves the app decision open.

The task starts partway down a bin of 18 synthetic images. Inspect Harbour, close the lightbox, then open Lighthouse and restore it while the other 17 images stay binned. The comparison changes where the bin resumes on Close. The two treatments return to the scroll offset at which the image opened or to the top of the bin.

| Search and order | Return to previous position | Return to top |
| --- | --- | --- |
| Primary reference, both orders | Closed Harbour at step 7. At step 19 the search ended without reading Lighthouse. | Closed Harbour at step 7. Search ended at step 34 without reading Lighthouse. |
| Full structured control, both orders | Ended at step 2 before opening Harbour. | Ended at step 2 before opening Harbour. |
| Reference viewport sweep, Lighthouse beside Harbour | Opened Lighthouse at step 19 after 11 paid looks since Close. Restored it at step 40. | Ended at step 39 before opening Lighthouse. |
| Reference viewport sweep, Lighthouse farther away | Ended at step 27 after closing Harbour. | Ended at step 39 after closing Harbour. |

In the [controlled list](LIST_RETURN.md), restoring the previous position saved eight reference looks and preserved both selections. In the app, the primary actor opened Harbour at step 5, closed it at step 7 and resumed at its remembered click point. At the previous offset it read Harbour again and wheeled down that column, reading Meadow, Valley and Cliffs before it reached the bottom. The adjacent Lighthouse caption was in the other column. In the full control, the 32 projected regions at the starting view ended in the bin header before the thumbnails. The unchanged repeats reproduced both reference search traces and their outcomes.

The separate viewport sweep scanned across the two columns. In the fixed order the first differing selection was its Lighthouse click at step 19 with the previous offset. The top-return search stopped at step 39 with all 18 images still binned. In the portable brief the two links are `#component-1-run-5-19` and `#component-1-run-6-39`. Every pair missed at least one post-close Lighthouse reading, so every paired difference in paid looks to reading is unset.

## Reproduce

```powershell
$aura = 'C:\Projects\AuraDream'
$pw = 'C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core'
python -m percept.bin_return --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --jobs 2 --output artifacts\my-bin-return
```

Open `index.html` to follow each projected step, including the search's last step when it missed an image. The entire replay is in that HTML file. The frozen inputs and order are in `plan.json`. The measured decisions and step numbers are in `bin-return/report.json`. Each episode retains its private recorded input recipients, actual lightbox IDs, REST inventory and cleanup outcome separately.

## What the fixture measures

Every episode archives AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` into a fresh temporary directory and launches its local fake server. The fixture saves 18 generated PNGs and records into the disposable backend. The native bin endpoint and gallery supply the order. Harbour is ninth. Lighthouse is tenth in the fixed order and sixteenth in the farther order.

Both treatments use the same 960 × 720 viewport, two-column scrollable grid, overlaid captions and native thumbnails, lightbox, Close and Restore controls. The scrollable bin and always-visible captions are fixture treatments held fixed across the comparison. A preflight on a separate page opens Harbour and closes it with ordinary pointer input. It verifies the outcome of the close treatment even on an episode where the measured policy never opens Harbour.

The policy chooses named thumbnails using projected words, geometric cues and ordinary wheel input. It retains the last Harbour click point when returning to the bin. A constrained reader must look again to acquire the post-close Lighthouse caption. The worker records which element actually received each input, the ID in the native lightbox and the final gallery and bin through their API. A successful path requires both lightbox identities in order, only Lighthouse restored and an empty job queue. The decision first requires completion, then compares paid looks from accepted Close through the first post-close reading of Lighthouse. A missing reading leaves the paired difference unset.

Each episode also exercises the entire route on a separate page after policy evaluation. This positive control resets the exact initial bin inventory, verifies the same order and geometry, opens Harbour, closes, wheels Lighthouse into view where needed and clicks the original Restore. It compares the resulting gallery, bin and job queue with the expected state. Its clicks are kept out of the policy's replay and outcome.

The four additional reference episodes reproduce a development-informed viewport sweep. After Close it resumes scanning projected controls from the viewport and searches for Restore in the close glyph's column. The primary actor instead starts each post-close gallery search at its retained Harbour point and looks just inside the edge of the lightbox. The application, labels, action budget and return treatments are the same. The recovered diagnostic regenerated all 41 projected steps from its original fixed-order, previous-position development run.

## Recorded qualification

The release evidence is in `artifacts/bin-return-qualification-02/index.html`. All 14 fixtures qualified with Chrome `158.0.8127.37` and Playwright Core `1.65.0`. The bin began at 859 CSS pixels, with a maximum offset of 1430. The four independently probed order/layout combinations closed to the requested 859 or 0. In every post-episode positive control both intended lightboxes opened, only Lighthouse left the bin and the job queue stayed empty. All fixtures closed their contexts, browser and server and removed their temporary data. All ten primary and unchanged-repeat traces also matched the preceding qualification run.

The copied HTML contained all 298 source steps. All 37 findings resolved to their projected steps at 390 and 1280 pixels, including the 31 distinct cited steps.

## Do names below thumbnails help after returning to the longer bin?

**Plain names below thumbnails saved two looks when Lighthouse was beside Harbour. Both placements missed Lighthouse farther down the bin, so the choice remains open for a task that requires both orders.** In every design episode the policy inspected Harbour, closed the lightbox and returned to scroll offset 859 CSS pixels. [Compare the two placements and replay each path](../artifacts/bin-caption-placement-confirmed-02/index.html)

| Position of Lighthouse | Caption placement | Read and open Harbour | Close | First Lighthouse reading after Close | Open and restore Lighthouse |
| --- | --- | --- | --- | --- | --- |
| Beside Harbour | Overlaid | Read and opened at step 5 | 7 | [Step 19, after 11 paid looks](../artifacts/bin-caption-placement-confirmed-02/index.html#component-1-run-2-19) | Opened at 19, restored at 40. Used 36 looks in total. |
| Beside Harbour | Plain name below | Read at 2, opened at 3 | 5 | [Step 15, after 9 paid looks](../artifacts/bin-caption-placement-confirmed-02/index.html#component-1-run-3-15) | Opened at 16, restored at 37. Used 33 looks in total. |
| Farther down | Overlaid | Read and opened at 5 | 7 | Unread | No second image opened. Stopped at 27 with all 18 binned. |
| Farther down | Plain name below | Read at 2, opened at 3 | 5 | Unread | No second image opened. Stopped at 25 with all 18 binned. |

On the adjacent paths, native Restore returned only Lighthouse to the gallery. On the farther paths, the search tried to scroll down at (184, 468), over the projected **Generate** button. The bin began at x = 366. The wheel left its offset at 859 out of a possible 1430, but the search treated the ineffective wheel as the end of the list. It stopped with 17 looks left on the overlay and 19 with names below. Neither layout has a discovery cost for the farther image. [Wheel over Generate with overlays](../artifacts/bin-caption-placement-confirmed-02/index.html#component-1-run-4-26) · [Same wheel with names below](../artifacts/bin-caption-placement-confirmed-02/index.html#component-1-run-1-24)

The fixture moved all 18 words down 88 CSS pixels while keeping each thumbnail, row, label width and scroll range fixed. At the start, Harbour's image ended at y = 330. Its word began at y = 245 on the overlay and y = 333 below. The same viewport sweep could click a thumbnail bearing a current name, or identify a unique thumbnail just above a plain name. It had to pay for another look if it could read the plain name before it could identify the thumbnail. Both layouts kept the original 40-look and 60-action budgets, the two-column 960 × 720 viewport and native Close and Restore.

### Reproduce the caption comparison

The command uses the pinned local fake server. Choose a fresh output directory. The replay command rebuilds the standalone brief from the saved browser witnesses and projected steps.

```powershell
$aura = 'C:/Projects/AuraDream'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$out = 'artifacts/my-bin-caption-placement'
python -m percept.bin_caption_placement preview
python -m percept.bin_caption_placement run --auradream $aura --fixture-python "$aura/.venv/Scripts/python.exe" --playwright $pw --jobs 2 --output $out
python -m percept.bin_caption_placement replay $out --output "$out/rebuilt"
```

[Qualification and replay checks](VALIDATION.md#caption-placement-after-returning-to-the-long-bin)

## Does scrolling on an identified thumbnail recover the farther image?

**No. On both farther paths, aiming the wheel at a named thumbnail moved the bin from 859 to 1003 CSS pixels. Neither search identified a second wheel target or read Lighthouse.** Both stopped with 427 pixels left to scroll and all 18 images still binned. In the adjacent order, the two strategies took exactly the same steps and restored only Lighthouse. [Open the four matched paths](../artifacts/bin-wheel-study/index.html)

| Position and caption | Original wheel target | Identified-thumbnail wheel |
| --- | --- | --- |
| Adjacent, overlaid | No wheel needed. Read and opened Lighthouse at step 19, restored at 40. | Same 41 steps, including the final stop. [Lighthouse click](../artifacts/bin-wheel-study/index.html#component-1-run-1-19) |
| Adjacent, plain name below | No wheel needed. Read Lighthouse at step 15, opened it at 16, restored at 37. | Same 38 steps. [Lighthouse click](../artifacts/bin-wheel-study/index.html#component-1-run-3-16) |
| Farther, overlaid | Wheeled over Generate at step 26. Offset stayed at 859. | Looked back at Orchard at 26 and wheeled on its thumbnail at 27. Stopped at 38 with six looks left. [Original wheel](../artifacts/bin-wheel-study/index.html#component-1-run-7-26) · [Orchard wheel](../artifacts/bin-wheel-study/index.html#component-1-run-2-27) |
| Farther, plain name below | Wheeled over Generate at step 24. Offset stayed at 859. | Looked back at Harbour at 24 and wheeled on its thumbnail at 25. Stopped at 28 with 16 looks left. [Original wheel](../artifacts/bin-wheel-study/index.html#component-1-run-8-24) · [Harbour wheel](../artifacts/bin-wheel-study/index.html#component-1-run-4-25) |

Neither search issued a second wheel. **With overlays**, the search could read Garden on a clickable thumbnail. Only 90 CSS pixels of its height were projected in the final view. The policy required a height within four pixels of the 144 it had seen for Harbour, so it passed over Garden. **With plain names below**, the last two looks showed an unnamed thumbnail. Orchard's word was at y = 393–410 after scrolling. The reading area ended at y = 374 on the first look and 364 on the second. Neither supplied a name for that thumbnail. [Garden in the final overlay view](../artifacts/bin-wheel-study/index.html#component-1-run-2-38) · [Final view with the name below](../artifacts/bin-wheel-study/index.html#component-1-run-4-28)

The comparison keeps the 18 images, both bin orders, both caption placements, the previous-position return and the reference sweep's 40 looks and 60 actions. The original sweep can wheel on a large clickable shape. The alternative remembers the projected size and column of the Harbour thumbnail it inspected. When it needs to scroll, it looks for a current name on a matching thumbnail or immediately beneath one. If that name has left the view, it can spend a look at the last fixation where it identified a tile. Each wheel still requires a thumbnail identified in the resulting view.

### Reproduce the wheel comparison

Choose a fresh output directory. The four matched strategy pairs cover the two placements and both bin orders. Two additional fresh fixtures repeat the farther path with the new strategy.

```powershell
$aura = 'C:/Projects/AuraDream'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$out = 'artifacts/my-bin-wheel'
python -m percept.bin_caption_placement preview --compare wheel-targets
python -m percept.bin_caption_placement run --compare wheel-targets --auradream $aura --fixture-python "$aura/.venv/Scripts/python.exe" --playwright $pw --jobs 3 --output $out
python -m percept.bin_caption_placement replay $out --output "$out/rebuilt"
```

[Wheel input, inventory and replay checks](VALIDATION.md#scrolling-on-an-identified-bin-thumbnail)
