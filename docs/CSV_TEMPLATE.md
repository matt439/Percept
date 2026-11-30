# Where should DeckLab put the blank collection template?

**At default text, put the button beside the guide’s first line.** From the empty collection, the reference policy gained a verified answer after 17 paid looks. It cited set code at step 8, collector number at steps 15–16 and the original template button at steps 19–20. With the button below the guide, it cited both fields and stopped at step 46 without identifying the button. The full reader still completed at step 3. The narrow reader retained both printing-field citations and missed the template on both layouts.

**At 125% text, keep the button below the guide.** The full reader completed from the collection at step 3 with the button below. Beside the guide, the same reader acquired the original label at step 3, projected as four separate lines. It spent 40 looks and stopped at step 45 with no retained answer citations. The enlarged reference policy clicked Add cards at step 2 and ended at step 42 before opening the import sheet. The narrow policy ended at step 41 without opening Add cards. Neither constrained path gained a completion.

## Ordinary entry and open-sheet diagnostic

Each cell shows what the evaluator verified from the final answer, in layout order **below → beside**. A complete answer cites both exact-printing fields and the original button, with the template visible and the collection still empty.

| Start and text size | Full structured | Reference | Narrow |
| --- | --- | --- | --- |
| Empty collection, default | Complete → complete | Both fields → complete | Both fields → both fields |
| Empty collection, 125% | Complete → no supported answer | Before import sheet on both | Before import sheet on both |
| Import sheet open, default | Complete → complete | Both fields → complete | Both fields → both fields |
| Import sheet open, 125% | Complete → no supported answer | Both fields → both fields | No supported answer on either |

From the open sheet at default text, the reference policy completed beside the guide at step 16 after 15 paid looks. At 125%, opening the sheet for the reference policy restored its ability to cite the two field names on either layout. It still missed the template. The enlarged full reader starting inside the sheet acquired the button label immediately on both layouts. Only the below-guide reader cited all three answers. Discovery can precede a failure to retain or report the evidence.

## What changed on screen

The browser rendered both layouts at 393 × 900 CSS pixels. The candidate put the original guide and button in two columns with an eight-pixel gap. Both layouts kept the same guide wording, protected the space in `collector number`, and presented the original button at the entry of the import sheet with the export disclosure closed.

| Rendering | Layout | Button x, y (CSS px) | Button width × height | Guide lines | Button lines |
| --- | --- | --- | --- | ---: | ---: |
| Default | Below | 16, 689 | 245.75 × 44 | 4 | 1 |
| Default | Beside | 235.80, 553 | 141.19 × 66.25 | 7 | 3 |
| 125% | Below | 16, 677.75 | 298.69 × 44 | 5 | 1 |
| 125% | Beside | 235.80, 476.50 | 141.19 × 103.75 | 9 | 4 |

The first guide line on the beside layout began at y=555 at default text and y=479.5 at 125%. Its vertical midpoint fell within the button at each size. The fixture found no clipped words in either guide or button, measured the protected field on one line and verified the original button’s identity. It checked the collection after the policy ended. No fixture received a file selection, download or persistent write.

## Reproduce and inspect

Use the [pinned DeckLab setup](ADAPTERS.md#try-a-worked-comparison). The first scenario starts at the empty collection and the second starts inside the import sheet. Each layout uses a fresh fixture. Each start has a full-reader unchanged repeat and an omitted-move control at default text.

```powershell
python -m percept.suite preview --scenario csv-template --scenario csv-guidance-sheet --controls
python -m percept.suite run --scenario csv-template --scenario csv-guidance-sheet --controls --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 4 --output artifacts\csv-template-example
python -m percept.suite replay artifacts\csv-template-example\matrix.json --output artifacts\csv-template-example-replay
```

The recorded suite is `artifacts/csv-template-qualified01`, with `matrix.json`, `frozen-inputs.json` and `replay/index.html`. It used DeckLab `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, Chrome 158.0.8127.37 and Playwright 1.65.0. All 12 design pairs qualified. Both unchanged repeats reproduced the geometry, trace and verdict. Both omission controls rejected the candidate placement even though the policy answered correctly. All 32 fixtures cleaned up.

In the portable replay, open pair 3, candidate step 20 for the default reference gain. Pair 2, candidate steps 3 and 45 show acquisition and the final enlarged-text miss. Pair 10, baseline steps 11, 13 and 16 show the enlarged reference reader’s field citations when it starts inside the sheet. A relocated offline export resolved all 2,432 internal links and opened the cited steps.
