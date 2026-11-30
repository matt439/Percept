# Returning to a list after inspecting an item

**Restore the previous scroll position for this long list.** Both layouts let the reference policy open Harbour, close it and open Lighthouse. Returning at 240 CSS pixels put Lighthouse back in view. The reference policy needed one paid look after closing Harbour. Returning at the top took nine paid looks and two wheel inputs to reach the same item.

| List and profile | Previous position | Return to top |
| --- | --- | --- |
| 14 rows, reference | Read and opened Lighthouse at step 6 after one look and no scrolling. | Read and opened Lighthouse at step 16 after nine looks and two wheel inputs. |
| 14 rows, full structured | Opened Lighthouse at step 3 with zero paid looks. | Opened Lighthouse at step 5 with zero paid looks and two wheel inputs. |
| 4 rows, reference | Opened Lighthouse at step 6 after one paid look. | Same offset, projected steps and result. |
| 4 rows, full structured | Opened Lighthouse at step 3 with zero paid looks. | Same offset, projected steps and result. |

The full structured control tied on the declared priorities of correct selection followed by post-close paid looks. Its two wheel inputs from the top are an additional action cost. The four-row list filled the scroller exactly, so both layouts returned to zero.

## Conditions and evidence

The offline scene uses a 400 × 640 CSS-pixel viewport and a 160-pixel-tall scroller with a 40-pixel row pitch. The long list starts at 240 of 400 possible scroll pixels, with Harbours, Harbour, Lighthouse and Lighthouses in view. The four-row control contains those same labels in the same order. The starting projected and private captures match within each pair. Only the close handler's return position differs.

The same policy searches for an exact button label, directs a look at unread buttons or peripheral cues, and wheels down from an observed row when it needs to search further. Both profiles use the task's two requested names, a central start, seed 0, at most 40 paid looks and 60 actions. A constrained reader acquires the newly exposed list text on a paid look. The full structured reader can acquire projected text immediately. The cost starts after the admitted Close and includes the look that first exposes Lighthouse on the returned list. In every successful trial the same projected step identifies and clicks Lighthouse.

Four fresh fixture probes exercised Harbour and Close with native coordinate input. Each checked the detail heading, exposed labels, actual scroll offset, row order and row bounds before and after close. The eight policy trials ran in separate offline browser contexts. The independent checks reconciled trusted pointer and wheel events with the requested viewport coordinates, the two detail identities and the accepted close. All eight opened exactly Harbour then Lighthouse. All twelve contexts recorded disposal.

## Reproduce and replay

Run from Percept with local Chrome and the pinned DeckLab Playwright dependency. Choose a new output directory.

```powershell
python -m percept.list_return --decklab C:\Projects\DeckLab --output artifacts\my-list-return
```

Open `index.html` in the output directory, or move that single file to inspect it elsewhere. The recorded run used Chrome 158.0.8127.37 and playwright-core 1.65.0. Its report is `artifacts/list-return-qualified01/index.html`. Compare `#component-1-run-1-6` with `#component-1-run-2-16` for the reference policy's readings and clicks. Both runs closed Harbour at step 4. The full structured paths reach Lighthouse at `#component-1-run-3-3` and `#component-1-run-4-5`.

`frozen-inputs.json` records the policy and fixture source hashes, persona and schema hashes, task, seed, priority and dependency pin. Under `list-return/`, `summary.json` contains each cost and decision, `projected-traces.json` supplies the steps in the portable report, and `private-witness.json` retains the browser measurements for independent inspection.
