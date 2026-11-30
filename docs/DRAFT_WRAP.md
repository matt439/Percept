# Reading the enlarged DeckLab draft count

**Keep the native status for the measured 125% preview.** Wrapping after `98 open` let the narrow reader verify the count with two prescribed looks. During ordinary search it still stopped before Apply. The reference policy lost its working route from reading the count to applying the draft. The full structured control reached Apply on both layouts.

## Measured in the preview

Five pairs started with the disposable Marwyn preview open at 393 × 852 CSS pixels, DPR 2. Undo stayed in its native position. Before the runs, the design priority required a gain in narrow count-and-Apply access while preserving existing paths. Each side used the same policy, seed, fixation, 40-look budget, rendering and original pre-treatment scene. The candidate added `padding-inline: 3em` to the status. The browser laid out its original single text node with the same 20 CSS-pixel font.

| Ordinary search | Native status | Shorter status line |
| --- | --- | --- |
| Narrow, outward and top-to-bottom | Read `98 open` at step 38 and `slots` at step 41. The reader could not join them on this line. Stopped before Apply. | Saw `open` at steps 24 and 38 and `98` at 25 and 39. Never read `slots`. Stopped at step 41. |
| Reference, outward and top-to-bottom | Verified 98 from steps 13 and 14 and applied at step 16. Outward recovered through native Undo at step 22. Top-to-bottom spent its remaining looks searching for Undo. | Read `zone. 98` at step 12 and `slots (38` at 30. Neither run acquired the count with `open`. Both spent 40 looks and stopped before Apply at step 41. |
| Full structured | Read the count and applied on step 1. Restored the original editor on step 2. | Read both status lines and applied on step 1. Restored the original editor on step 2. |

The two search strategies change where the policy looks for Undo **after Apply**. Their pre-Apply search is identical by construction. On the native reference runs, the first divergent step was 17. Both narrow trajectories were identical through the final step on each respective layout. Only the full control produced a paired difference in looks to the supported count, zero. A missing count leaves the difference unset.

In the native status the three words started at x = 68.59, 97.13 and 147.56 on y = 555.95. The 92.66-pixel span of `open slots` exceeded the 78.60-pixel narrow aperture. On the candidate, `98 open` ran from x = 223.06 to 297.13 on y = 555.95. The browser placed `slots` at x = 76.00, y = 585.95. Starting from the saved preview, the diagnostic paid for looks centred on the count fragment at (260.09, 567.95) and the qualifier at (97.10, 597.95). The evaluator verified consecutive words from the same captured text node. The equivalent two looks on the native line showed both fragments but left the answer unset. These diagnostic looks were never supplied to the ordinary policy.

All ten fresh browser fixtures qualified. Each checked the actual text geometry, the original editor state, the fixed Undo position, ordinary coordinate input in a fresh proof editor and cleanup. The policy evaluator independently checked its reported count against the source words it actually observed and checked the temporarily installed cards. All runs finished without persistent writes or screenshots.

## Controlled scene, held-back count and reversal

The original line was 350 pixels wide. Reducing it to 310 moved only `slots` to the next line. For 98, `98 open` stayed at x = 244.00–316.30, y = 551.00, while `slots` moved from (321.77, 551) to (20, 577). The text, source order, font, aperture, reader and prescribed search schedule stayed fixed.

| Scene | Original line | Wrapped after `open` | Original width restored |
| --- | --- | --- | --- |
| Narrow, one status containing 98 or 47 | Unanswered after four looks | Verified the respective count after two paid looks | Unanswered after four looks |
| Reference, one status containing 98 or 47 | Verified after three looks | Verified after two looks | Verified after three looks |
| Full structured, one status containing 98 or 47 | Verified immediately | Verified immediately | Verified immediately |
| Count and qualifier in adjacent, unrelated statuses | No verified answer | All three profiles submitted a claim from matching geometry. The evaluator rejected it because the words belonged to different statuses. | No verified answer |

All 27 trials met their expected outcomes. Restoring the original width reproduced all nine original projected traces and verdicts. This establishes a condition in which the fixed reader can use a wrap. The app comparison shows whether ordinary search reaches those observations.

## Reproduce the decision

Run these commands from Percept with the pinned DeckLab checkout and choose fresh output directories.

```powershell
$deck = 'C:\Projects\DeckLab'
python -m percept.draft_wrap_scene --decklab $deck --output artifacts\my-wrap-scene
python -m percept.draft_wrap --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\my-wrap-preview --jobs 3
```

Each output contains its input hashes, a machine-readable `summary.json` and a standalone `index.html` with the projected actions and receipts. The app used DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, Playwright 1.65.0 and Chrome 158.0.8127.37. Recorded outputs are under `artifacts/draft-wrap-scene-qualified-01` and `artifacts/draft-wrap-app-qualified-03`. Both standalone reports opened after copying them to a new directory in an offline browser. All 323 app replay steps and 83 scene replay steps matched their saved views, actions and receipts. All 1,201 internal links resolved.

In the preview replay, open `#component-1-run-1-16` for the native reference Apply and `#component-1-run-2-41` for the corresponding wrapped miss. For the narrow path, compare the wrapped ordinary search at `#component-1-run-6-41` with the two prescribed citations at `#component-1-run-12-2` and `#component-1-run-12-3`. In the scene replay, open `#component-1-run-4-3` for narrow 98, `#component-1-run-13-3` for 47, and `#component-1-run-22-3` for the claim rejected on unrelated labels.

## Undo after the enlarged preview

Both narrow searches with the standard reader exhausted their allowance on both previews, so the changed editor and its Undo buttons were never available in this experiment. The reference paths reached Apply with the native preview. A subsequent ordinary line-following reader reached Apply with the wrapped preview and enabled the six-pair comparison. [Standard-reader routes at 125% text](RECOVERY_ROUTES.md) · [Line-following routes after Apply](DRAFT_LINE_READING.md#enlarged-undo-after-apply)

### Default-text regression

At default text the second Undo again preserved outward recovery and gained top-to-bottom recovery. The open-slot count and Apply steps agreed across the two layouts. Every recorded Undo activation below independently restored the original editor.

| Search | Count reading | Apply | Native alone | Native plus raised Undo |
| --- | --- | --- | --- | --- |
| Reference, outward | 7 and 8 | 14 | Native at 17 | Native at 17 |
| Narrow, outward | 7 and 8 | 15 | Native at 22 | Native at 22 |
| Reference, top-to-bottom | 7 and 8 | 14 | Ended at 42 before reading Undo | Raised at 36 |
| Narrow, top-to-bottom | 7 and 8 | 15 | Ended at 42 before reading Undo | Raised at 37 |
| Full structured, both searches | 1 | 1 | Native at 2 | Both read at 2, native activated |

All six design pairs qualified, the unchanged control repeated its trace, and omitting the raised button failed the treatment check even though the policy restored through native. All 16 fixtures cleaned up. The first readings, activated routes, cited steps, paid looks and independent verdicts reproduced the earlier default-text comparison. Fifteen projected traces matched exactly. At step 2 the full top-to-bottom candidate showed a different Create menu state and activated the same native Undo.

```powershell
$deck = 'C:\Projects\DeckLab'
$out = 'artifacts\my-default-undo-regression'
python -m percept.suite run --scenario undo-routes --rendering default --controls --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --jobs 2 --output $out
python -m percept.route_choice "$out\matrix.json" --output "$out\decision"
```

The recorded default-text suite is `artifacts/enlarged-undo-default-03`. Open `decision/index.html` for the route evidence, or `replay/index.html#pair-6-candidate-37` for the narrow top-to-bottom recovery. An offline check opened the copied brief at 390 and 1280 pixels, verified its 50 cited steps and matched all 265 projected steps to their source traces.
