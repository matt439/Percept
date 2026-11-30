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
