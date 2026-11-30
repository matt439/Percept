# Following the draft count through Apply and Undo

**Keep the native status if DeckLab needs to preserve the standard reference reader's path at 125% text.** Wrapping after `98 open` let the line-following narrow reader reach Apply within 40 looks, but lost that working standard-reader path. Neither tested preview supported every reader and profile. On the wrapped preview, the second Undo gained one recovery and still left the narrow top-to-bottom search without a way back. [Previous measurements](DRAFT_WRAP.md)

## Experiment and decision rules

The opt-in reader can follow a number along its line, look left of `open`, or sweep the next line after reading the count near the right edge. While reading, it can remember one position where it saw words from the upcoming button label. It spends a look to revisit that position and still needs a current, readable button to click. The existing same-line and cross-line answer rules, reading aperture and post-Apply searches apply to both readers.

1. **Can the reader follow the status?** Compare the standard reader and an opt-in reader that directs subsequent looks using visible fragments. Keep the existing answer rule and independent same-source word check. In controlled scenes, include another count, a clipped qualifier, visually adjacent text from different sources and a return to the original layout. Record supported answers, unsupported claims and unanswered searches separately.
2. **Which preview should DeckLab use under these searches?** Cross the two readers with the native and wrapped status in the pinned app at 125% text. Use reference and narrow with both outward and top-to-bottom search, and a full structured control. This gives 20 fresh fixtures. Keep wording, enlarged text, viewport, original editor, starting fixation and 40-look allowance fixed. Require a cited count and independently verified temporary Apply. Compare layouts within each reader and check whether a choice for the new reader would lose a path for the standard reader.
3. **Does adding a second Undo help after Apply?** Use a preview on which the line-following reader verifies the count and reaches Apply on narrow, preserves the working reference paths and passes the full control. Keep native when both previews qualify. Hold the selected preview and reader fixed across the six enlarged layout pairs. Exercise unchanged and omitted-button controls. Compare first readings, activated controls and verified restoration under each search. A missed reading leaves the paired cost difference unset.
4. **Does the earlier default-text choice reproduce?** Repeat the default comparison with the standard reader, including its two authoring controls. Compare the witnessed recoveries and the cost of finding Undo with the [previous results](DRAFT_WRAP.md#default-text-regression).

The default-text result stands on its own. A claim about the app across readers requires preservation of the working standard-reader paths as well.

## Controlled reading

The small scenes put the status on an otherwise empty screen. At the central start, both narrow readers exhausted 40 looks on the intact and wrapped versions of 98 and the held-back count of 47. On wrapped 47, the line-following reader saw `47` at step 29 and `slots` at steps 32 and 40. It never read `open`. For both counts, the reference readers verified the wrapped status in three looks. On the original line, standard took eight looks and follow-line took fourteen.

Clipping part of `slots` left all six reader/profile combinations unanswered. Putting the qualifier on a separate status produced exactly the same wrapped projections and actions as the intact status. The evaluator rejected the four claims made by the reference and full readers because the cited words had different sources. Restoring each original layout reproduced its traces and verdicts. Across 72 episodes there were 32 supported answers, 36 unanswered searches and four rejected claims.

## The full DeckLab preview

Both layouts used 20 CSS px status text at 393 × 852 CSS px and DPR 2. All 20 fixtures qualified. Both outward and top-to-bottom policies make the same search before Apply, so each row for a constrained profile gives the result of both searches. All ten standard-reader episodes reproduced the earlier study's 317 projected steps and their independent verdicts.

| Reader and profile | Native status | Wrapped after `open` |
| --- | --- | --- |
| Standard narrow | No supported count after 40 looks | No supported count after 40 looks |
| Standard reference | Count at steps 13 and 14, Apply at 16 | No supported count after 40 looks |
| Follow-line narrow | No supported count after 40 looks | Count at steps 25 and 28, Apply at 30 |
| Follow-line reference | Count at steps 13 and 14, Apply at 16 | Count at steps 13 and 15, Apply at 17 |
| Full structured, either reader | Count and Apply at step 1 | Count and Apply at step 1 |

The narrow follow-line search saw `open` at step 24. Its next look revealed `98 open`. It picked up `slots` on the following line, revisited the position of a partially read button, read `Use this` at step 30 and clicked. The evaluator verified the cited words and the temporary cards in the editor. The click left eleven looks for finding Undo. The unchanged standard policy saw `98` alone after `open` and never acquired `slots` on the wrap.

In the preview's `index.html`, compare `#component-1-run-1-25`, `#component-1-run-1-28` and `#component-1-run-1-30` with the standard reader at `#component-1-run-4-41`. The experiment compares the complete reader, including its ability to revisit the partially read button.

## Enlarged Undo after Apply

**Neither placement met the requirement to restore the editor on all four constrained paths.** The second button increased verified recoveries from two paths to three. It helped the reference search from the top, and both outward searches continued to use the native button. The narrow search from the top missed both buttons even after it had applied the draft.

| Follow-line search at 125% | Apply | Native Undo alone | Native plus raised Undo |
| --- | --- | --- | --- |
| Narrow, top-to-bottom | Step 30 | Unread at the stop on step 42 | Both unread at the stop on step 42 |
| Reference, top-to-bottom | Step 17 | Unread at the stop on step 42 | Raised read and activated at step 39, after 37 paid looks |
| Narrow, outward | Step 30 | Native at step 37, after 35 looks | Native at step 37, after 35 looks |
| Reference, outward | Step 17 | Native at step 23, after 21 looks | Native at step 23, after 21 looks |
| Full structured, both searches | Step 1 | Native at step 2, zero looks | Both read at step 2, native activated |

The raised button's top was at y = 444 CSS px and native Undo started at y = 744. The narrow top-to-bottom policy spent its last eleven looks on rows centred at y = 51.12, 161.88 and 272.64. It finished at (49.125, 272.64). The reference search had 24 looks left after Apply and reached the raised control. Paired reading-cost differences are unset on both top-to-bottom paths because native alone went unread.

All six layout pairs qualified and used the same observations and actions through Apply. The unchanged control repeated its trace. Omitting the raised control failed the placement check even though full structured recovered through native. Independent coordinate-click probes verified that each installed control restored the original cards. All 16 fixtures recorded cleanup.

## Default-text regression

Using the standard reader at default text, adding the raised Undo again gained both top-to-bottom recoveries. Reference activated the raised control at step 36 and narrow at 37. With native alone, each ended at step 42 after 40 looks. Outward reference and narrow activated native Undo at steps 17 and 22 on both layouts. The full controls used native Undo at step 2. Each recorded activation restored the original editor.

All six design pairs and both authoring controls met their expectations. Omitting the requested second control failed its fixture check while the policy still recovered through native. Compared with the previous default-text qualification, all 16 episodes reproduced their routes, costs and verdicts. Fifteen projected traces matched exactly. On the full top-to-bottom candidate the projection at step 2 differed in the Create menu state and reading budget. Its action, receipt and recovery agreed.

## Reproduce the comparisons

Use the pinned [DeckLab prerequisites](ADAPTERS.md#try-a-worked-comparison), installed Chrome and fresh output directories outside the DeckLab checkout. Run the controlled scenes and the ordinary preview before using the selected layout in the route comparison.

```powershell
$deck = 'C:/Projects/DeckLab'
$fixture = "$deck/.venv/Scripts/python.exe"
$preview = 'artifacts/my-line-preview'
python -m percept.draft_line_scene --decklab $deck --output artifacts/my-line-scene
python -m percept.draft_line_preview --decklab $deck --fixture-python $fixture --output $preview --jobs 2
python -m percept.draft_line_routes --preview $preview --decklab $deck --fixture-python $fixture --output artifacts/my-line-routes --jobs 2
python -m percept.suite run --scenario undo-routes --rendering default --controls --decklab $deck --fixture-python $fixture --jobs 2 --output artifacts/my-line-default
python -m percept.route_choice artifacts/my-line-default/matrix.json --output artifacts/my-line-default/decision
```

The three enlarged comparisons each write a standalone `index.html` with projected steps and a `summary.json` with the measured outcomes. The route command rechecks the saved preview episodes before selecting the layout. If neither qualifies, it exports the failed prerequisites and opens zero route fixtures. For default text, open `my-line-default/decision/index.html` and keep its replay alongside it when moving the brief.

The recorded outputs are `artifacts/draft-line-scene-02`, `artifacts/draft-line-preview-02`, `artifacts/draft-line-routes-02` and `artifacts/draft-line-default-02`. In the enlarged route report, open `#component-1-run-1-42` and `#component-1-run-2-42` for the two narrow top-to-bottom misses. Compare them with `#component-1-run-4-39` for the reference click on raised Undo. Both app experiments used DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`.
