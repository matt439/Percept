# Choosing caption placement in AuraDream’s image bin

**Put the plain names below the thumbnails for the caption-row search.** It restored only Lighthouse in both image orders. With the names overlaid, it spent all 40 looks without reading either one. [Matched placement comparison and replay](#where-should-names-sit-with-the-caption-row-search)

The original coverage search below gained a verified recovery when Lighthouse was first and missed it when it was second. It reached Bin in all four episodes. The full structured control omitted Bin from its 32 projected regions in both image orders and finished at step 41.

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

## Should the name below an image open it?

**A clickable name saves one paid look after discovery. It leaves the second-image miss unresolved.** The reference search restored Lighthouse with either layout when Lighthouse came first. When Harbour came first, both searches entered Bin and stopped without opening an image. [Open the comparison and replay](../artifacts/gallery-caption-action-study/replay/index.html)

| Search and order | Plain name | Clickable name |
| --- | --- | --- |
| Reference, Lighthouse first | Read Lighthouse at step 18 after 16 paid looks. Clicked its thumbnail at 19, then native Restore at 22. Used 19 looks in total. | Read and clicked **Lighthouse** at step 18, then native Restore at 21. Used 18 looks in total. |
| Reference, Harbour first | Entered Bin at step 5, read Harbour at 18 and exhausted 40 looks without opening an image. | Same entry and reading. No image opened and both remained binned. |
| Full structured, either order | Stopped in the gallery at step 41. | Same stop. The search never reached the captions. |

With Lighthouse first, its 78.30 × 17 CSS px word stayed at (379, 702.33) on both layouts. The clickable name received the policy's second pointer input at (418, 710) and opened Lighthouse's lightbox. Both successful paths returned only Lighthouse to the gallery. With Harbour first, Lighthouse's word began at x = 574.33. The only paid look to overlap it covered 40.07 of the 78.30 CSS px. At step 18 the policy could read **Harbour** and see an unread region to its right. Its next look went left, to (144, 648). Making the name clickable changed the right-hand region's projected affordance, but the policy never acquired the word. [First image opened via its name](../artifacts/gallery-caption-action-study/replay/index.html#pair-1-candidate-18) · [Unread neighbour with Harbour first](../artifacts/gallery-caption-action-study/replay/index.html#pair-3-candidate-18)

The plain layout places **Lighthouse** and **Harbour** below their thumbnails. In the alternative, each of those same words opens its own image in the ordinary lightbox. Both layouts keep the thumbnails clickable and use the same native **Restore** button. Each pair starts in the gallery with both images binned. The reference search and full structured control use the same 960 × 720 viewport, default text, centre start and 40-look budget as the placement study.

The decision requires a gain in selective restoration and preservation of the other order for the search that improves. For each path, the replay distinguishes entry into Bin, the first reading of Lighthouse, the first image opened and the final locations of both images. Controls at the caption coordinates check that a plain word leaves the viewer closed and that a clickable word opens the corresponding image.

Choose fresh output directories to repeat the comparison and rebuild the standalone report.

```powershell
$aura = 'C:/Projects/AuraDream'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$out = 'artifacts/my-gallery-caption-action'
python -m percept.suite preview --app auradream --scenario gallery-caption-action --scenario gallery-caption-action-reversed --controls
python -m percept.suite run --app auradream --scenario gallery-caption-action --scenario gallery-caption-action-reversed --controls --auradream $aura --fixture-python "$aura/.venv/Scripts/python.exe" --playwright $pw --jobs 3 --output $out
python -m percept.suite replay "$out/matrix.json" --output "$out/rebuilt-replay"
```

The report opens offline at `replay/index.html` or `rebuilt-replay/index.html`. [Fixture qualification and replay audit](VALIDATION.md#clickable-image-names-in-the-auradream-bin)

## Can looking along the caption row recover the second image?

**Use the row look for this two-image task.** With Harbour first, the coverage search used all 40 looks on both layouts without opening an image. Looking at the unread neighbour let the reference search restore only Lighthouse on both layouts. With Lighthouse first, each layout reproduced its original successful trace. [Compare the searches and replay their steps](../artifacts/gallery-caption-row-study/replay/index.html)

| Bin order and caption layout | Coverage search | Caption-row search |
| --- | --- | --- |
| Lighthouse first, plain name | Opened its thumbnail at step 19, restored at 22. Used 19 looks. | Same steps and outcome. |
| Lighthouse first, clickable name | Opened its name at step 18, restored at 21. Used 18 looks. | Same steps and outcome. |
| Harbour first, plain name | Read Harbour at step 18. Stopped at 42 with both images binned. | Read Lighthouse at 19, opened its thumbnail at 20 and restored at 23. Used 20 looks. |
| Harbour first, clickable name | Same Harbour reading and stop. | Read and clicked Lighthouse at 19, restored at 22. Used 19 looks. |

At step 18 in the Harbour-first order, both searches could read **Harbour** and see part of an unread region to its right. Coverage looked left at (144, 648). The row search spent its next look at the centre of the visible fragment, (593.2, 710) CSS pixels. Only the resulting view identified **Lighthouse**, after 17 paid looks. With a clickable name that view supplied the click. With a plain name, one further look brought a unique clickable thumbnail and its caption into the same view. In each successful episode, native Restore returned Lighthouse and left Harbour in Bin. [Coverage looks left](../artifacts/gallery-caption-row-study/replay/index.html#pair-3-baseline-18) · [Row look](../artifacts/gallery-caption-row-study/replay/index.html#pair-4-baseline-18) · [Identified thumbnail](../artifacts/gallery-caption-row-study/replay/index.html#pair-4-baseline-20) · [Identified clickable name](../artifacts/gallery-caption-row-study/replay/index.html#pair-4-candidate-19)

The search change applies once while finding Lighthouse. After reading the other image name supplied by the task, the policy can look at the nearest unvisited, unread region with the same projected affordance on the same row. The rule works in either horizontal direction. The policy receives no image order, fixture coordinates or hidden label. Both layouts placed the names below their thumbnails. Making the name clickable saved one look on each successful row search. The recovery gain in the second position came from reading along the row.

To reproduce, choose a fresh output directory. The two scenarios run four design pairs and two authoring controls in the pinned AuraDream fixture.

```powershell
$aura = 'C:/Projects/AuraDream'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$out = 'artifacts/my-gallery-caption-row'
python -m percept.suite preview --app auradream --scenario gallery-caption-search --scenario gallery-caption-search-reversed --controls
python -m percept.suite run --app auradream --scenario gallery-caption-search --scenario gallery-caption-search-reversed --controls --max-looks 40 --auradream $aura --fixture-python "$aura/.venv/Scripts/python.exe" --playwright $pw --jobs 3 --output $out
python -m percept.suite replay "$out/matrix.json" --output "$out/rebuilt-replay"
```

Open `replay/index.html` for the per-layout comparison. [Qualification and replay checks](VALIDATION.md#looking-along-the-caption-row)

## Where should names sit with the caption-row search?

**Use the plain name below each thumbnail in the two-image bin.** It gained a selective restoration in both orders. The search used the same ordinary thumbnail click and native Restore on both successful paths. When the words were overlaid, the search entered Bin, never read an image name and stopped with both images still binned. [Open the offline comparison](../artifacts/gallery-caption-row-placement-study/replay/index.html)

| Bin order | Name overlaid on the image | Plain name below the thumbnail |
| --- | --- | --- |
| Lighthouse first | No caption read or image opened in 40 looks. [Final view](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-1-baseline-42) | [Read Lighthouse at step 18](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-1-candidate-18) after 16 looks. [Opened its thumbnail at 19](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-1-candidate-19) and [restored it at 22](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-1-candidate-22). Harbour stayed binned. |
| Harbour first | No caption read or image opened in 40 looks. [Final view](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-baseline-42) | Read Harbour, then [read Lighthouse at step 19](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-candidate-19) after 17 looks. [Opened its thumbnail at 20](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-candidate-20) and [restored it at 23](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-candidate-23). Harbour stayed binned. |

At step 18, all four searches were looking at (480, 684) CSS pixels. The reading area started at y = 612. The overlaid words sat at y = 527–544 and the view contained no observed regions. Across all 36 paid looks after entering Bin, the reading area never intersected either overlaid word. Moving the words below the images put them at y = 702.33–719.33. The same step-18 view could then show the first word. When it was Harbour, the search saw part of an unread neighbour to the right and spent a look there before choosing a thumbnail. [Overlaid, Harbour first](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-baseline-18) · [Below, same fixation and order](../artifacts/gallery-caption-row-placement-study/replay/index.html#pair-2-candidate-18)

The comparison held the reference policy, gallery start, 960 × 720 viewport, default text, 40-look budget and native Bin and Restore controls fixed. Neither design made the name a separate button. Because the overlaid names were never read, neither pair has a difference in looks to first reading.

Choose a fresh output directory to measure both orders and their controls or rebuild the standalone replay.

```powershell
$aura = 'C:/Projects/AuraDream'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$out = 'artifacts/my-gallery-caption-row-placement'
python -m percept.suite preview --app auradream --scenario gallery-caption-row-placement --scenario gallery-caption-row-placement-reversed --controls
python -m percept.suite run --app auradream --scenario gallery-caption-row-placement --scenario gallery-caption-row-placement-reversed --controls --max-looks 40 --auradream $aura --fixture-python "$aura/.venv/Scripts/python.exe" --playwright $pw --jobs 3 --output $out
python -m percept.suite replay "$out/matrix.json" --output "$out/rebuilt-replay"
```

[Fixture qualification, trace comparison and replay audit](VALIDATION.md#caption-placement-with-the-row-search)
