# Where should DeckLab put a second Undo?

**Keep native Undo and place the second button 300 CSS px above it at both text sizes. Retain the ordinary preview at default text and put the count above the short Apply button at 125%.** The ordinary default preview met all recovery requirements at both widths with the split-count reader. The revised enlarged preview met them with the word-following reader. When that same word-following reader tried the revised preview at default text, it stopped before Apply at 375 px and lost the narrow outward recovery at 393 px. [Default-text comparison](#can-the-revised-preview-serve-default-text-at-both-phone-widths) · [Enlarged comparison](#does-raised-undo-preserve-recovery-at-both-phone-widths)

Each cell counts the deterministic searches that restored the original editor in the original two-width study, out of four required paths. It used the standard reader at default text and the line-following reader at 125%. The full structured searches are additional controls.

| Viewport width and text | Native alone | Plus raised | Plus heading | Plus Marwyn row | Design decision |
| --- | ---: | ---: | ---: | ---: | --- |
| 393 px, default | 2 | 4 | 4 | 2 | Keep raised under the recovery priority. Heading costs fewer looks from the top. |
| 393 px, 125% | 2 | 3 | 2 | 2 | No placement recovers the narrow search from the top. |
| 375 px, default | 0 | 0 | 0 | 0 | Placement inconclusive. Even full structured misses Apply. |
| 375 px, 125% | 1 | 2 | 1 | 1 | Raised preserves both reference searches. Both narrow searches miss Apply. |

## Reading the count at 375 px

At default text, the opt-in `split-count` reader can cite a number at the right of a line together with `open slots` at the left of the following line. It uses projected words and positions. The evaluator checks that those words occurred consecutively in the same source and scene revision. The policy can mistake two adjacent labels for a single phrase.

In the controlled browser scene, reference verified either 98 or 47 after ten paid looks, narrow after six, and full structured in the initial view. The standard reader spent all 40 looks without answering on the same splits. Giving the qualifier a different source preserved every projected view, action and receipt. The three split-count readers still claimed 98, and the evaluator rejected all three claims. Replacing `slots` with `tables` left both readers unanswered on every profile. Across six scenes and 36 episodes there were 13 verified answers, 20 unanswered searches and three rejected claims.

In the scene report, compare narrow's claim of 98 at `#component-1-run-8-7`, its claim of 47 at `#component-1-run-14-7`, and its rejected claim at `#component-1-run-20-7`. The repeated split reproduced the original traces. The relocated report opened all 46 cited steps at 390 and 1280 px, and all 916 exported steps matched the saved projections, actions and receipts.

In the ordinary DeckLab preview, both constrained profiles read `open slots` at step 7, then `98` at step 8. Reference clicked **Use this draft** at step 14 with 27 looks left. Narrow clicked at step 15 with 26 left. Both full structured searches cited both fragments and clicked Apply in their first view.

| Required split-count path at 375 px | Native alone | Plus raised | Plus heading | Plus Marwyn row |
| --- | --- | --- | --- | --- |
| Reference, outward from Apply | Native, step 17 | Native, step 17 | Native, step 17 | Native, step 17 |
| Narrow, outward from Apply | Native, step 22 | Native, step 22 | Native, step 22 | Native, step 22 |
| Reference, from the top | Unread | Raised, step 36 | Heading, step 23 | Unread |
| Narrow, from the top | Unread | Raised, step 37 | Heading, step 24 | Unread |

Each named click restored the original editor. From the top, reference first read heading Undo after 21 paid looks and raised Undo after 34. Narrow used 22 and 35 respectively. For the narrow search compare `replay/w375-default-narrow-top-to-bottom-native-plus-heading.html#step-24` with `replay/w375-default-narrow-top-to-bottom-native-plus-raised.html#step-37` in the split-count brief. Native alone went unread on that path, so its paired cost difference with each alternative remains unset.

The same reader reproduced all 480 earlier projected steps and the recovery outcomes across the 24 default-text episodes at 393 px. Open `artifacts/split-count-placement-02/brief/index.html` for the 375 px decision and 393 px comparison, or `artifacts/split-count-scenes-01/index.html` for the controlled reading. [Qualification and offline verification](VALIDATION.md#undo-after-a-split-count-at-375-px)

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

This result left a prerequisite for assessing placement at 375 px. Could a reader support a bare count on one line and `open slots` on the next, using the ordinary preview and the same budget? The [follow-up study](ROADMAP.md#decide-where-undo-belongs-at-375-px-and-default-text) starts with native Undo fixed.

### Does raising the enlarged count help at 375 px?

**Keep the count in its existing position.** Moving it below the Marwyn heading preserved reference Apply but left only 10 of 40 looks for recovery, down from 22. Both narrow searches ended in the preview on both layouts.

The candidate moves the existing status block immediately after the heading. Its text, type size, line breaks and horizontal position stay the same. This moves the count up 330.25 CSS px and moves the introduction and theme field label down 132 px. All four preview buttons keep their bounds. **Use this draft** starts at (16, 796) on both layouts. Each pair used the line-following reader, the same starting fixation at (187.5, 426) and native Undo.

| Profile, both search strategies | Existing status | Status below the heading |
| --- | --- | --- |
| Narrow | Read only `98` at step 40. Stopped at step 41 with zero looks left. | First read `98` at step 34 and `open` at step 36. Read `98 open` together at step 41 with zero looks left. Never read `slots`. |
| Reference | Cited `98 open` at step 15 and `slots` at 17. Applied at step 19 with 22 looks left. | Cited `98 open` at step 27 and `slots` at 29. Applied at step 31 with 10 looks left. |
| Full structured | Cited both fragments and applied at step 1 with 40 looks left. | Cited both fragments and applied at step 1 with 40 looks left. |

On the higher layout, narrow's final reading was at the right of the first count line. The word `slots` started on the next line at x = 76. Open `replay/w375-enlarged-narrow-coverage-higher.html#step-41` in the brief to see the observed words, remaining budget and stop. Reference's `replay/w375-enlarged-reference-coverage-higher.html#step-31` shows the successful click. With no narrow Apply, neither search reached a screen where changing Undo could help. [Fixture qualification and replay checks](VALIDATION.md#raising-the-enlarged-count-at-375-px)

The initial capture showed that the ordinary preview fits `98 open slots` on one line before the fixture adds padding. Both height trials used the padded status. The [line-length comparison](#does-keeping-the-count-on-one-line-help-at-375-px) measures the ordinary preview at the original height.

To reproduce the comparison in twelve fresh fixtures and rebuild its brief offline, use new output paths from the Percept checkout.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-preview-height'
$brief = 'artifacts/my-preview-height-brief'
python -m percept.preview_height run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.preview_height replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core"
```

Open `index.html` in the rebuilt brief, or `brief/index.html` under the study directory.

### Does keeping the count on one line help at 375 px?

**Keep the padded status for the line-following reader at 125% text.** Both layouts preserved reference Apply. Padding left 22 looks for recovery, four more than the ordinary preview. Both narrow searches exhausted their 40 looks before Apply on each layout, so this comparison gives no new basis for moving Undo.

Both searches within each profile produced the same preview result. The table gives the cited words for a verified count, or the last reading of each count word acquired before an unanswered stop. Remaining looks are measured at the Apply click or the final stop.

| Profile | Ordinary count on one line | Three-em padding, break after `open` |
| --- | --- | --- |
| Narrow | Read `open` at steps 38–39 and `98` at 40. Missed `slots`. Stopped at 41 with 0 looks left. | Read only `98` at step 40. Stopped at 41 with 0 looks left. |
| Reference | Cited `98 open` at 20 and `open slots` at 21. Applied at 23 with 18 looks left. | Cited `98 open` at 15 and `slots` at 17. Applied at 19 with 22 looks left. |
| Full structured | Cited `98 open slots` in one fragment and applied at step 1 with 40 looks left. | Cited `98 open` and `slots` in two fragments and applied at step 1 with 40 looks left. |

The ordinary line exposes a limit of this reader. Its same-line rule can join two readings that both contain `open`. For narrow, the required second fragment, `open slots`, spans 92.66 CSS px from the left of `open` to the right of `slots`. The reading field is only 75 CSS px wide. More paid looks at this line cannot make the two complete words fit together. Reference could read that fragment and the independent evaluator accepted its evidence. On the padded layout the reader could instead cite `slots` on the following line.

Open `artifacts/preview-width-02/brief/index.html` for both searches. In its replay directory, `w375-enlarged-narrow-coverage-ordinary.html#step-38` shows the first reading of `open`. Follow the next three steps through the final stop. Compare `w375-enlarged-reference-coverage-ordinary.html#step-23` with `w375-enlarged-reference-coverage-padded.html#step-19` for the two verified Apply clicks. [Fixture measurements and replay verification](VALIDATION.md#ordinary-and-padded-counts-at-375-px)

To reproduce the twelve fixtures and check a relocated copy of the brief, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-preview-width'
$brief = 'artifacts/my-preview-width-brief'
python -m percept.preview_width run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.preview_width replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

### Can separate looks establish the enlarged count on one line?

**Yes for the count. Both narrow searches still stopped before Apply.** The word-following reader reached the correct button on its last look and read only `this`. It could identify the button from `Use this` or `this draft`. The ordinary DeckLab preview therefore still leaves the narrow Undo placement question open.

The controlled scene compares the existing line-following reader with an opt-in word-following reader at 375 × 852 CSS px and 125% text. Each constrained reader has to spend a look before acquiring text. The new reader can cite a number, `open` and `slots` from different views. It uses the projected positions to decide which words might belong together. The independent evaluator checks the submitted references against consecutive words from the same source and scene revision.

In the scene, narrow read `open` at step 2, the number at step 3 and `slots` at step 4. This supported both 98 and 47 in three paid looks each. The existing reader exhausted all 40 looks on each count. With `open` missing, both readers left the answer blank on all three profiles. When `slots` came from an adjacent label, the narrow policy cited the same three words at the same steps. The evaluator rejected its claim and those of the reference and full structured word-following readers. The scene report records each submitted answer and links to its evidence.

| DeckLab profile | Current line-following reader | Opt-in word-following reader |
| --- | --- | --- |
| Narrow | Read `open` and `98`. Stopped at step 41 without a supported count. | Read `open` at 38, `98` at 39 and `slots` at 40. Verified 98 with one look left. Stopped at 41 without Apply. |
| Reference | Applied at step 23 with 18 looks left. | Cited `open slots` at 13 and `98 open` at 14. Applied at 16 with 25 looks left. |
| Full structured | Read the count and applied at step 1 with 40 looks left. | Read the count and applied at step 1 with 40 looks left. |

Both search strategies gave the same preview result within each cell. Reference saved seven looks before Apply. With either reader, its outward search restored the editor through native Undo and the top-to-bottom search missed it. All four full structured runs restored the editor.

Open `artifacts/word-following-study-02/brief/index.html` for the app comparison. In its replay directory, follow `w375-enlarged-narrow-coverage-native.html#step-38` through step 41. After reading `slots`, the policy spent its last look at (187.5, 818), the centre of **Use this draft**. A comparison with a shorter button label would test whether one look there is enough to identify and activate it. [Qualification and replay checks](VALIDATION.md#separate-looks-at-the-enlarged-count)

To reproduce the scene and apply its result to the ordinary DeckLab preview, use fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$scene = 'artifacts/my-word-following-scene'
$runs = 'artifacts/my-word-following-study'
$brief = 'artifacts/my-word-following-brief'
python -m percept.word_following_scene --decklab $deck --output $scene
python -m percept.word_following_study run --scene $scene --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.word_following_study replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

Open `index.html` in the scene directory for the submitted citations and their verdicts. Open `index.html` in the rebuilt app brief to follow the projected words through Apply or the final stop. Both native Undo searches use the ordinary count at its original height. The runner opens the placement comparison if both narrow searches reach verified count and Apply and the reference and full structured controls preserve Apply.

### Can a shorter Apply label make the last narrow look actionable?

**Use “Apply” on the enlarged 375 px preview.** Both narrow searches read the word on their final look and clicked the existing button. DeckLab installed Marwyn and Llanowar Elves. With “Use this draft”, the same look exposed only `this` and the editor stayed unchanged. Both narrow searches had zero looks left to find native Undo after applying.

The comparison changed the text node of the existing 343 × 44 CSS px button at (16, 796). The ordinary label spanned 115 CSS px. “Apply” spanned 50.34 CSS px and fit inside the 75 px narrow reading field at the button centre. Both designs used the same rule for recognizing `Apply`, `Use this`, `this draft` or the full ordinary label on a currently clickable button.

| Profile, both search strategies | Use this draft | Apply | Native Undo |
| --- | --- | --- | --- |
| Narrow | Read `this` at step 41 and stopped. | Read `Apply` and clicked at step 41 with 0 looks left. | Neither search restored the editor. |
| Reference | Read `this` at step 15, then `Use this` and clicked at 16 with 25 looks left. | Read `Apply` and clicked at step 15 with 26 looks left. | Both labels recovered outward at step 22. Both missed from the top. |
| Full structured | Read the full label and clicked at step 1 with 40 looks left. | Read `Apply` and clicked at step 1 with 40 looks left. | Both searches recovered at step 2 on both designs. |

The narrow reader saw the button as early as steps 11 and 12, while still looking for the count. On both designs it cited `open` at step 38, `98` at 39 and `slots` at 40. It then spent its last look at (187.5, 818). Compare step 41 in `replay/w375-enlarged-narrow-coverage-ordinary-label.html` and `replay/w375-enlarged-narrow-coverage-short-label.html`. On the short-label replay, step 42 shows the changed editor with no newly acquired words. To leave room for recovery under this budget, the next preview comparison can test putting the count beside the actions the reader inspected early. [Fixture qualification and offline replay](VALIDATION.md#the-enlarged-apply-label)

To run all twelve fixtures and check the exported brief against the original episodes, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-apply-label'
$brief = 'artifacts/my-apply-label-brief'
python -m percept.apply_label run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.apply_label replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

Open `index.html` in the rebuilt brief to follow each reading, click and recovery outcome.

### Does putting the count above Apply leave enough looks for Undo?

**Place the existing status immediately above Apply on the 375 px preview at 125% text.** Both narrow searches applied with 24 looks left. The outward search used four to find native Undo and restored the original editor. The search from the top used all 24 without reading Undo. Across the six paths, the move gained one recovery and preserved the three that already worked.

| Profile and search | Count in the preview body | Count above Apply |
| --- | --- | --- |
| Narrow, outward | Cited `open` at step 38, `98` at 39 and `slots` at 40. Applied at 41 with zero looks left. | Cited `98` at 13, `open` at 15 and `slots` at 16. Applied at 17 with 24 looks left. Recovered at 22. |
| Narrow, from the top | Same readings and Apply. Undo went unread. | Same readings and Apply. Stopped at step 42 with Undo unread. |
| Reference, outward | Cited `open slots` at 13 and `98 open` at 14. Applied at 15 with 26 looks left. Recovered at 22. | Cited `98 open` at 15 and `open slots` at 16. Applied at 17 with 24 looks left. Recovered at 24. |
| Reference, from the top | Same readings and Apply. Undo went unread. | Same readings and Apply. Undo went unread. |
| Full structured, both searches | Verified the count and applied at step 1 with all 40 looks left. Recovered at 2. | Same readings, Apply and recovery. |

The candidate moved the entire status paragraph from the scrolling body into the preview footer, between **Preview draft** and **Apply**. Its three lines retained their wording and wrapping. The `98 open slots` line moved from y = 585.95 to 719 CSS px. **Cancel** and **Preview draft** each moved up 110 px, and the **Role coverage** heading in the body moved up 102 px. **Apply** stayed at (16, 796) and measured 343 × 44 px. Both narrow searches first read **Apply** at step 11 on both designs.

In the recorded brief at `artifacts/count-placement-release/brief/index.html`, open `replay/w375-enlarged-narrow-coverage-beside-actions-count.html#step-16` to see the final count word, then advance to the Apply click. Step 22 shows the outward search clicking native Undo. In `replay/w375-enlarged-narrow-top-to-bottom-beside-actions-count.html#step-42`, the final fixation was at (258.75, 494.16). Native Undo began at y = 744. Reference from the top stopped at the same fixation. [Fixture qualification and replay checks](VALIDATION.md#the-enlarged-count-above-apply) · [Raised and heading Undo on this preview](#which-undo-works-after-moving-the-enlarged-count-above-apply)

To repeat the twelve fixtures and verify a portable replay, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-count-placement'
$brief = 'artifacts/my-count-placement-brief'
python -m percept.count_placement run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.count_placement replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

### Which Undo works after moving the enlarged count above Apply?

**Keep native Undo and add the second button 300 CSS px above it.** With the count above the short **Apply** button at 375 × 852 CSS px and 125% text, this was the only placement that restored the original editor on all four required paths. Both outward searches clicked native Undo as before. Both searches from the top clicked raised Undo with three of their 40 looks left.

| Profile and search | Native alone | Native plus raised | Native plus heading |
| --- | --- | --- | --- |
| Narrow, outward from Apply | Native at step 22 | Native at 22 | Native at 22 |
| Reference, outward from Apply | Native at step 24 | Native at 24 | Native at 24 |
| Narrow, from the top | Unread at stop 42 | Raised at 39 | Both unread at stop 42 |
| Reference, from the top | Unread at stop 42 | Raised at 39 | Both unread at stop 42 |
| Full structured, both searches | Native at step 2 | Read both, clicked native at 2 | Read both, clicked native at 2 |

Each named click restored the original editor. All three layouts had identical projected searches through the Apply action within each path. Narrow cited `98` at step 13, `open` at 15 and `slots` at 16. Reference cited `98 open` at 15 and `open slots` at 16. Both profiles applied at step 17 with 24 looks left. Full structured read the count and applied at step 1 with all 40 looks left.

The native and raised buttons began at (16, 744) and (16, 444). Each measured 85.94 × 44 CSS px. From the top, both constrained searches read and clicked raised Undo after 37 paid looks, including 21 after Apply. Their paired difference in looks to first reading against native alone is unset because native went unread. Outward narrow first read native after 20 total looks and outward reference after 22 on all three layouts.

The heading button began eight pixels to the right of **New deck**, at (183.80, 151). Its word **Undo** spanned x = 203.94–249.59. At step 26 the reference search saw the button shape but its reading field ended at x = 240. At step 27 the next field began at x = 206.25 and cut off the start of the word. Narrow’s corresponding fields ended at 225 and began at 221.25. Both searches finished at y = 494.16 without reading either button. Compare steps 26 and 27 of the heading replay with step 39 of the raised replay for the same search.

To repeat the comparison and open the decision offline, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-count-undo-placement'
$brief = 'artifacts/my-count-undo-brief'
python -m percept.count_undo_placement run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.count_undo_placement replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

Open `index.html` in the rebuilt brief. The original 393 px enlarged study used a different preview and reader. The [two-width follow-up](#does-raised-undo-preserve-recovery-at-both-phone-widths) compares the same revised preview at both widths. [375 px fixture qualification and replay checks](VALIDATION.md#undo-after-moving-the-enlarged-count-above-apply)

### Does raised Undo preserve recovery at both phone widths?

**Yes. At both 375 and 393 px, the outward searches clicked native Undo and the searches from the top clicked raised Undo.** Native alone and native plus heading each restored only the two outward paths at each width. Both full structured controls clicked native at step 2 on every layout. Every reported recovery restored the original editor.

| Width and search from the top | Native alone, final look | Native plus raised, verified click | Native plus heading, last look overlapping the word |
| --- | --- | --- | --- |
| 375 px, narrow | Unread at step 42 | Step 39, 3 looks left | Step 27, 28.34 px of the word |
| 375 px, reference | Unread at step 42 | Step 39, 3 looks left | Step 27, 43.34 px of the word |
| 393 px, narrow | Unread at step 42 | Step 40, 2 looks left | Step 28, 22.22 px of the word |
| 393 px, reference | Unread at step 42 | Step 38, 4 looks left | Step 26, 37.94 px of the word |

The **Undo** word beside the heading measured 45.66 px wide. Each search from the top passed over part of that word and never acquired it whole. On native alone, those searches used their final look at y = 494.16, well above the native button at y = 744. Their paired differences in looks to first reading are unset. On all three layouts, the outward searches restored through native at steps 22 (narrow) and 24 (reference) at 375 px, and at steps 23 (narrow) and 22 (reference) at 393 px.

At 393 px the footer status occupied two lines and the count words began at y = 749. At 375 px it occupied three lines and the same words began at y = 719. The top of **Apply** stayed at y = 796. Narrow read `98`, `open` and `slots` at steps 14, 16 and 17 on the wider phone, then applied at step 18 with 23 looks left. Reference read `slots` at 14 and `98 open` at 15, then applied at step 16 with 25 left. At 375 px both profiles applied at step 17 with 24 left. Both full structured searches applied on the first step at each width.

To reproduce the comparison, run these commands with fresh output directories. Both widths use an 852 CSS px viewport height, DPR 2, 125% text, the word-following reader, the count above the short **Apply** button and 40 paid looks from the centre of the viewport. Within each width, the verifier matches the count citations, the observed Apply label, the click and the projected search leading to it across all three layouts.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-count-undo-widths'
$brief = 'artifacts/my-count-undo-widths-rebuilt'
python -m percept.count_undo_placement run --both-widths --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.count_undo_placement replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

The recorded decision is `artifacts/count-undo-widths-release/brief/index.html`. In a rebuilt brief, open `index.html`, select a width and follow the search to the step in the table. For the previously missed narrow path, compare `replay/w393-enlarged-narrow-top-to-bottom-native-plus-raised.html#step-40` with `replay/w393-enlarged-narrow-top-to-bottom-native-plus-heading.html#step-28`. [Fixture qualification and replay checks](VALIDATION.md#the-enlarged-count-and-undo-at-both-phone-widths)

### Can the revised preview serve default text at both phone widths?

**Retain the ordinary default preview.** With the word-following reader and native plus raised Undo, neither preview completed all four constrained paths and both full structured controls at default text. At 393 px the ordinary preview preserved the narrow outward recovery, and the revised preview saved three looks on the successful reference outward search. The earlier split-count reader restored every required path on the ordinary default preview at both widths. The revised preview with the word-following reader remains the qualified choice at 125%. [Ordinary preview with split-count reading](#reading-the-count-at-375-px) · [Revised preview at 125%](#does-raised-undo-preserve-recovery-at-both-phone-widths)

| Default-text path | Ordinary body count and **Use this draft** | Footer count and short **Apply** |
| --- | --- | --- |
| 375 px, all four constrained paths and both full controls | No supported count. All stopped at step 41 with zero looks left. | Same outcome on all six paths. |
| 393 px, narrow outward | Cited `slots` at step 14 and `98 open` at 20. Applied at 27 with 14 looks left. Clicked native Undo at 34 and restored. | Read **Apply** at 10. Cited `98 open` at 22 and `slots (38` at 26. Spent the remaining 15 looks without reading **Apply** again. Stopped at 41 without clicking. |
| 393 px, narrow from the top | Same count and Apply. Both Undo buttons went unread by stop 42. | Same count and stop before Apply as outward. |
| 393 px, reference outward | Cited the qualifier at 20 and the number at 27. Applied at 33 with eight looks left. Clicked native Undo at 36 and restored. | Cited the qualifier at 19 and the number at 29. Applied at 30 with eleven looks left. Clicked native Undo at 33 and restored. |
| 393 px, reference from the top | Same count and Apply. Both Undo buttons went unread by stop 42. | Same revised count and Apply. Both buttons went unread by stop 42. |
| 393 px, both full controls | Cited the count and applied at step 1. Clicked native Undo at 2 and restored. | Same count, Apply and recovery. |

Moving the status into the footer placed it lower on screen and preserved its line breaks. At 375 px, `98` ended one line and `open slots` began the next. Full structured could see both lines on its first step, yet the word-following reader did not join those fragments into a claim. At 393 px, `98 open` ended one line and `slots` began the next. All six searches cited that split on both previews. The two lines began at y = 424.20 and 448.20 in the body, and y = 730 and 754 above Apply. A difference in paid looks to first reading of Undo is available only on paths where the policy read Undo on both previews.

The paired change includes both the position of the status and the button wording. Each path used the same starting editor, 852 CSS px viewport height, DPR 2, default text, centre start, word-following reader, 40 looks, and native plus raised Undo. Each fixture also applied the draft and tested both Undo controls independently of the policy.

To reproduce the 24 fixtures and rebuild the decision offline, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-default-preview'
$brief = 'artifacts/my-default-preview-brief'
python -m percept.default_preview run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.default_preview replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

Open `artifacts/default-preview-release/brief/index.html` or the rebuilt `index.html`. For the lost 393 px narrow recovery, compare `replay/w393-default-narrow-coverage-ordinary.html#step-34` with `replay/w393-default-narrow-coverage-revised.html#step-26`, then follow the remaining looks. For the 375 px split, open step 1 of either full structured replay. [Fixture qualification and offline replay checks](VALIDATION.md#the-default-draft-preview-at-both-phone-widths)

### Can one footer work at both text sizes if the count stays on one line?

**Keep the ordinary preview with the split-count reader at default text, and the current footer with the word-following reader at 125%.** Keeping the count together made it readable on every default-text path, but the candidate still missed three recoveries at 375 px and two at 393 px. At 125%, the current footer already kept the count on one line. [Earlier ordinary-preview recovery](#reading-the-count-at-375-px) · [Open the four-condition brief](../artifacts/footer-count-settled/brief/index.html)

| Width and text | Current footer recoveries | Count kept together | Count wrapping on the current footer |
| --- | --- | --- | --- |
| 375 px, default | 0/4 constrained, 0/2 full | 1/4 constrained, 2/2 full | `98` then `open slots` |
| 393 px, default | 1/4 constrained, 2/2 full | 2/4 constrained, 2/2 full | `98 open` then `slots` |
| 375 px, 125% | 4/4 constrained, 2/2 full | 4/4 constrained, 2/2 full | One line at y = 719 |
| 393 px, 125% | 4/4 constrained, 2/2 full | 4/4 constrained, 2/2 full | One line at y = 749 |

Both previews place the same status above the short **Apply** button. The candidate uses nonbreaking spaces between `98`, `open` and `slots`. Everything else in the status keeps its original wording and source order. The four conditions cross 375 and 393 CSS px with default and 125% text. All use an 852 CSS px viewport height, DPR 2, a centre start, the word-following reader, 40 looks and native plus raised Undo.

Each condition gets six fresh fixtures per footer. Narrow, reference and full structured each search outward from Apply and from the top. The study checks the rendered word bounds and clipping, verifies the policy's count citations and Apply click, and records which Undo it actually clicked and whether the original editor returned. The candidate qualifies as one shared design only if all six paths recover in all four conditions.

At 375 px and default text, keeping the count together let all six paths verify 98. Both narrow searches read `open` at step 18, `98` at 19 and `slots` at 20. They clicked **Apply** at 21 with 20 looks left. The outward search clicked native Undo at 26 and restored the editor. The search from the top exhausted its budget before reading Undo. Both reference searches saw **Apply** at steps 13, 15 and 17, verified the count at 20, then spent the rest of the budget without reading the button again. Both full structured controls applied at step 1 and restored through native Undo at step 2. The current footer stopped all six paths before the count.

At 393 px and default text, grouping the count gained both narrow recoveries and lost the reference outward recovery. Narrow applied at step 19 with 22 looks left. The outward search clicked native Undo at 24 and the search from the top clicked raised Undo at 41. Reference read the entire count at step 19. Its last reading of **Apply** had been at step 17, and neither reference search clicked it. On the current footer the reference outward search applied at 30 and restored through native Undo at 33.

At 125%, changing the spaces preserved the projected views, actions and receipts on every path at both widths. The constrained outward searches used native Undo and the constrained searches from the top used raised Undo. Both full controls used native. The count was unclipped on both footers in all four conditions. [Validation and replay checks](VALIDATION.md#keeping-the-draft-footer-count-together)

To measure the comparison, rebuild the public brief from the saved evidence, and check its projected steps in a relocated copy, choose fresh output directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$runs = 'artifacts/my-footer-count'
$brief = 'artifacts/my-footer-count-brief'
python -m percept.footer_count run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $runs --jobs 4
python -m percept.footer_count replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief "$deck/decklab/ui_review/node_modules/playwright-core" --study $runs
```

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

Open `brief/index.html` under the study directory, or `index.html` in the rebuilt brief. Move the entire brief directory to keep its decision JSON and step links together. The original replay checks the implementation against the byte hashes in `frozen-inputs.json`, including source-file line endings. The recorded study at `artifacts/undo-placement-release` used the Percept sources committed as `20ac3048` and DeckLab pin `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. Its exported `brief/index.html` opens directly. To generate new paired evidence on another checkout, run the measure and replay commands above in that checkout. The audit opens a relocated copy in offline Chrome at widths of 390 and 1280 CSS px and checks that its citations reach the projected steps.

### Reproduce the split-count study

Use a completed ordinary placement study for the 393 px standard-reader reference. The example below uses the existing `artifacts/undo-placement-release`. On a fresh checkout, the preceding `percept.undo_placement run` command creates a reference at `$study`; pass that path as `--baseline`. Each output path below must be new.

```powershell
$deck = 'C:/Projects/DeckLab'
$fixture = "$deck/.venv/Scripts/python.exe"
$playwright = "$deck/decklab/ui_review/node_modules/playwright-core"
$scene = 'artifacts/my-split-count-scenes'
$runs = 'artifacts/my-split-count-placement'
$brief = 'artifacts/my-split-count-brief'
python -m percept.split_count_scene --decklab $deck --output $scene
python -m percept.split_count_placement run --decklab $deck --fixture-python $fixture --scene $scene --baseline artifacts/undo-placement-release --output $runs --jobs 4
python -m percept.split_count_placement replay $runs --output $brief
node percept/undo_placement_audit.cjs $brief $playwright --study $runs
```

Open `$scene/index.html` for the controlled reading evidence and `$brief/index.html` for the app decision. The app runner checks the saved scene, measures native Undo on the ordinary 375 px preview, and opens the other placements if a constrained path verifies the count and applies the draft. It also repeats the 24 design episodes at 393 px. The saved app study carries its standard-reader reference for offline rebuilding.
