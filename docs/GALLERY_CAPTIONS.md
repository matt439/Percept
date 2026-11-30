# Choosing caption placement in AuraDream’s image bin

**Putting the captions below the thumbnails gained a verified recovery when Lighthouse was first. The placement choice stays open because the same search missed Lighthouse when it was second.** The reference policy reached Bin in all four episodes. The full structured control omitted Bin from its 32 projected regions in both image orders and finished at step 41.

| Reference search from the gallery | Overlaid captions | Captions below the thumbnails |
| --- | --- | --- |
| Lighthouse first, Harbour second | Opened Bin at step 5. Spent 40 looks and stopped at step 42 without reading Lighthouse. | Opened Bin at step 5. Read Lighthouse at step 18 after 16 looks, opened its thumbnail at step 19 and restored it at step 22. Harbour remained binned. |
| Harbour first, Lighthouse second | Opened Bin at step 5 and stopped at step 42 without reading Lighthouse. | Opened Bin at step 5 and stopped at step 42 without reading Lighthouse. |

The below-thumbnail word was plain text. At step 18 the reference policy used its position to make one more paid look. At step 19 it could still read the caption and see a single clickable shape immediately above it. Its ordinary click at (458, 644) CSS pixels opened Lighthouse. The subsequent click on native Restore put only Lighthouse in the gallery, as checked against the two image records. A discovery-cost difference is unavailable for every pair because neither baseline order produced a caption reading.

## Conditions and qualification

The comparison starts on the ordinary gallery screen at 960 × 720 CSS pixels and default text. Both images are in Bin. A matched pair shares the same two named synthetic captions, image order, starting state, coverage policy, viewing profile, action allowance and 40-look budget. The search starts without a prescribed look. The decision requires a gain in verified selective restoration and preservation of the other order for the search that improves. The same priority applies to either layout.

The fixture measures both actual word boxes and both clickable thumbnails. The images stayed at x = 367 and 562.33, with y = 516 and sides of 183.33 CSS pixels. In both columns the word moved from y = 527 to 702.33, three pixels below the image. Width, height and horizontal alignment stayed fixed. Trusted reset runs confirmed that native Bin and native Restore still received coordinate input. Restoring Harbour deliberately failed the identity check even though one image returned to the gallery. An opaque cover made the Lighthouse word unavailable to capture.

All four design pairs qualified. A repeated reference pair reproduced the original geometry, projected trace and independent verdict. A second control deliberately omitted the caption move, and qualification flagged the missing treatment. All twelve fixtures verified browser shutdown and scratch-data cleanup. AuraDream revision `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` supplied the app. The captions were the same two fixture labels used in the earlier comparison. [Original gallery experiment](VALIDATION.md#finding-a-requested-image-from-the-gallery)

## Reproduce and replay

Run from Percept with the pinned Playwright dependency and AuraDream’s fixture Python. Choose a new output directory for each measurement.

```powershell
$aura = 'C:\Projects\AuraDream'
$pw = 'C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core'
$out = 'artifacts\my-gallery-caption-orders'
python -m percept.suite preview --app auradream --scenario gallery-captions --scenario gallery-captions-reversed --controls
python -m percept.suite run --app auradream --scenario gallery-captions --scenario gallery-captions-reversed --controls --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --jobs 3 --output $out
python -m percept.suite replay "$out\matrix.json" --output "$out\rebuilt-replay"
```

Open `replay/index.html` directly or copy that single file to another directory. In the recorded run, `artifacts/gallery-caption-orders-03/replay/index.html`, the first reading, image click and verified restoration are at `#pair-1-candidate-18`, `#pair-1-candidate-19` and `#pair-1-candidate-22`. Compare the reverse-order misses at `#pair-3-baseline-42` and `#pair-3-candidate-42`. The full control’s final gallery view is at `#pair-2-baseline-41`. Each anchor opens the projected view, action and receipt for that step.
