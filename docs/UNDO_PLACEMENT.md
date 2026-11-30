# Where should DeckLab put a second Undo?

**Keep native Undo plus the raised button at 393 pixels and default text.** The same placement preserved the most recoveries with enlarged text at both widths, but it missed at least one required path in each. At 375 pixels and default text, every policy stopped in the preview before Undo appeared. The measurements support a choice for the first condition only.

Each cell counts the deterministic searches that restored the original editor, out of four required paths. The full structured searches are additional controls.

| Viewport width and text | Native alone | Plus raised | Plus heading | Plus Marwyn row | Design decision |
| --- | ---: | ---: | ---: | ---: | --- |
| 393 px, default | 2 | 4 | 4 | 2 | Keep raised under the recovery priority. Heading costs fewer looks from the top. |
| 393 px, 125% | 2 | 3 | 2 | 2 | No placement recovers the narrow search from the top. |
| 375 px, default | 0 | 0 | 0 | 0 | Placement inconclusive. Even full structured misses Apply. |
| 375 px, 125% | 1 | 2 | 1 | 1 | Raised preserves both reference searches. Both narrow searches miss Apply. |

## The default-text choice at 393 pixels

Keep the existing raised Undo when the requirement is to preserve all four recoveries. The heading placement also met that requirement and was faster for both searches from the top. Reference read and clicked the heading button after 21 paid looks and narrow after 22. Their corresponding costs with raised Undo were 34 and 35. Both outward searches reached native Undo at the same cost on all four layouts. Native alone and native plus row missed both recoveries from the top.

If the priority is the cost of these two default-text searches, the heading placement saves 13 looks on each. In the portable brief, compare `replay/w393-default-narrow-top-to-bottom-native-plus-heading.html#step-24` and `replay/w393-default-narrow-top-to-bottom-native-plus-raised.html#step-37`. Each step shows an ordinary click on the second Undo and a verified return to the original cards.

Across both text sizes, all 24 native-alone and native-plus-raised design episodes at 393 pixels reproduced all 555 earlier projected steps, the reading costs and independent verdicts. The comparison also reproduced the count citations and Apply step that gave each policy its opportunity to search. The receipt is `artifacts/undo-placement-release/393-history-check.json`. [Previous qualification](DRAFT_LINE_READING.md#enlarged-undo-after-apply)

## Why the enlarged heading button went unread

At 393 × 852 CSS px and 125% text, the narrow reader verified the count at steps 25 and 28. It clicked **Use this draft** at step 30 with eleven looks left. Searching outward from Apply, it clicked native Undo at step 37 in all four layouts. Searching from the top, it used all 40 looks and missed every layout.

Moving the second button up to the heading put it on a row that the narrow search actually inspected. The button started at (183.80, 151), and its word **Undo** occupied x = 208.44–254.09. At step 39 the aperture ended at x = 235.80. The projected button shape carried no words. At step 40 the next aperture began at x = 231.87 and cut off the beginning of the same word. Neither look acquired the whole label. The policy stopped at step 42. Open `replay/w393-enlarged-narrow-top-to-bottom-native-plus-heading.html#step-39` under the brief directory and follow **Next step**.

The reference search from the top had 24 looks left after Apply. It recovered with the raised button at step 39, after 37 paid looks. It missed the heading and row buttons, as well as native Undo alone. The choice of preview also matters. In the earlier 393-pixel comparison, the standard reference reader verified the count and clicked Apply on the native preview, then lost both on the wrapped preview. The enlarged placement results apply to the line-following reader. [Earlier preview comparison](DRAFT_LINE_READING.md#the-full-decklab-preview)

## What happened at 375 pixels

At default text, all four constrained paths and both full structured controls stopped in the preview. The full policy's first projection shows the problem. At 393 pixels it read one line ending in **98 open** and a second beginning **slots**. At 375 pixels the first line ended in **98** and the second began **open slots**. The standard reader can combine a count followed by **open** with **slots** on the next line. It has no rule for combining a bare count on one line with both qualifier words on the next. It spent 40 looks without submitting an answer. Compare `replay/w393-default-full-coverage-native.html#step-1` and `replay/w375-default-full-coverage-native.html#step-1`, then open step 41 of the latter replay.

At 125% text the same frozen padding produced the same two lines at both widths, with **98 open** followed by **slots**. At 375 pixels the narrow reader saw only **98**, at step 40. Across all eight narrow episodes it never acquired **open** or **slots**. Both searches stopped at step 41 without an answer or a click on Apply. Their end-to-end recovery requirement was unmet. The effect of changing Undo's position is unassessed for those paths, because none reached the changed editor. Open `replay/w375-enlarged-narrow-top-to-bottom-native.html#step-40` and advance to the stop.

The reference reader did support the count at steps 15 and 17 and clicked Apply at step 19. Its outward search recovered through native Undo at step 25 across all four layouts. From the top, only raised Undo restored the editor, at step 41 after 39 paid looks. Compare `replay/w375-enlarged-reference-top-to-bottom-native-plus-raised.html#step-41` with `replay/w375-enlarged-reference-top-to-bottom-native-plus-heading.html#step-42`.

A placement choice for all four 375-pixel paths needs a preview on which the missing searches can verify the count and click Apply within the same budget. That prerequisite can be tested with native Undo held fixed.

## What the fixtures compare

Every episode starts in the same temporary Marwyn draft preview. The policy has to support **98 open slots** with observed words, apply the draft, find Undo and restore the original editor. The four required paths cross two reading profiles (reference and narrow) with two searches (outward from Apply and top-to-bottom). At each width the standard reader uses the ordinary preview at default text. At 125%, a line-following reader uses a status with three ems of padding on either side. The runner freezes those rules, the 40-look budget, the 852-pixel height and DPR 2 before measuring either width. [Release decision rule](ROADMAP.md#choose-an-undo-placement-that-survives-text-enlargement)

| Layout | Change after Apply |
| --- | --- |
| Native alone | Keep the editor's original Undo in its action bar. |
| Native plus raised | Add an equally sized Undo 300 CSS px above the original. |
| Native plus heading | Reserve space beside the **New deck** heading and place the second Undo eight CSS px to its right, vertically centred. |
| Native plus Marwyn row | Reserve space beside the changed Marwyn card-name control and place the second Undo eight CSS px to its right, vertically centred. |

At 393 pixels wide, the top of native Undo was at y = 744 and raised Undo at y = 444 in both renderings. The heading button started at (151.84, 135) at default text and (183.80, 151) at 125%. The row button started at (271.75, 588) and (282.06, 629.63) respectively. Reserving space beside the heading can move the content below it. Each anchored layout includes that reflow.

Each width and text size gets 26 fresh disposable fixtures. Four layouts run under each of the four required paths and both full structured searches. Two further full structured episodes repeat native Undo and deliberately omit the requested heading button. Within each search, the three alternatives share one native comparison. The runner matches the projected search through the Apply action. The fixture also exercises ordinary point clicks on each installed button from a fresh editor and checks the original cards after Undo. The brief shows which control the policy itself read and activated. A paired difference in paid looks to first reading requires a reading on both layouts.

All 96 design fixtures and four unchanged repeats qualified. All four omitted-button fixtures failed their placement check as intended. Each installed control restored the original editor in the independent probe, including at 375 pixels and default text where the policies never applied the draft. All 104 fixtures completed cleanup. [Validation record](VALIDATION.md#undo-placement-at-two-phone-widths)

## Reproduce the study

Use the pinned DeckLab checkout, its fixture Python environment and installed Chrome. Run these commands from the Percept root with fresh output directories outside the DeckLab checkout. [Fixture prerequisites](ADAPTERS.md#try-a-worked-comparison)

```powershell
$deck = 'C:/Projects/DeckLab'
$fixture = "$deck/.venv/Scripts/python.exe"
$playwright = "$deck/decklab/ui_review/node_modules/playwright-core"
$study = 'artifacts/my-undo-placement'
$rebuilt = 'artifacts/my-undo-placement-brief'
python -m percept.undo_placement run --decklab $deck --fixture-python $fixture --output $study --jobs 4
python -m percept.undo_placement replay $study --output $rebuilt
node percept/undo_placement_audit.cjs $rebuilt $playwright
```

Open `brief/index.html` under the study directory, or `index.html` in the rebuilt brief. Move the entire brief directory to keep its decision JSON and step links together. The replay command rechecks the saved episodes. The audit opens a relocated copy in offline Chrome at widths of 390 and 1280 CSS px and checks that its citations reach the projected steps. The recorded brief is `artifacts/undo-placement-release/brief/index.html`. Its study uses DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`.
