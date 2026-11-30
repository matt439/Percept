# Identifying the focused Commander search field

**Place “Commander search” beside the textbox in the tested DeckLab sheet.** From the empty editor, both policies read the label, associated it with the focused field, typed `Marwyn`, dismissed the sheet and returned to **Build from my cards**. In the heading both policies could read the same words, but neither associated them with the field or sent a query. This decision applies to the declared keyboard route and spatial association rule.

| Policy | Label in sheet heading | Label beside field |
| --- | --- | --- |
| Reference | Completed the label reading after 21 paid looks. Saw textbox focus at step 41. Stopped at step 45 after 40 looks. | Completed the label reading after 15 paid looks. Typed at step 21. Confirmed Build focus at step 29 after 21 total looks. |
| Full structured | Read the label and saw the focused textbox at step 5. Stopped after 40 looks. | Read the label and typed at step 5. Confirmed Build focus at step 8 with zero paid looks. |

For the reference policy the initial fragment was “search” on both layouts. In the heading, steps 24 and 26 supplied the two words. Beside the field, steps 19 and 20 supplied them in the same order, and the next view showed the focus indicator on the adjacent textbox. In Chrome the first Escape cleared `Marwyn` and retained focus on search. The second Escape closed the sheet and returned focus to Build. Both inputs are present in the replay.

## What was compared

The two disposable 393 × 852 CSS-pixel fixtures used default text, keyboard focus on Build, and the same 60-action and 40-look limits. The ordinary route opens Build, traverses the options and activates **Find commanders**. Both sheets focus search on entry. Each reserves the same space for both positions so moving the label leaves the field, the other controls and their order fixed.

In the settled sheet the field was at (158, 505) and measured 204 × 38 CSS pixels. The label measured 122.94 × 16 at a font size of 14 CSS pixels. In the heading its bottom was 107 CSS pixels above the field. Beside it the gap from the label’s right edge to the field was 6 CSS pixels. Both layouts qualified with the same solid 3-pixel inset focus indicator.

The policy uses projected text, geometry and visible focus. It accepts a separately read label immediately to the left of or above exactly one qualifying textbox, within a 16-pixel gap and with at least half of the shorter dimension overlapping on the other axis. The outline must be visible in the current view. A reference policy can combine two cited fragments across paid looks on the same line. Input invalidates previous label readings. A search that uses heading semantics or different spacing could give a different placement decision.

## Controls and independent evidence

Ten controlled browser trials exercised the frozen association rule with **Commander search** and **Deck notes** textboxes. The reference policy typed in the intended field after three paid looks when the label was beside or immediately above it and when the order of the rows was reversed. The full policy typed immediately in the same three cases. Both withheld typing when focus was on Deck notes and when the target label was in a distant heading. Trusted input events and both final field values checked the recipient.

All four design fixtures and the covered-indicator fixture qualified. Covering the outline on Build left its text readable. Enter was rejected at step 10, and the browser received no key. A sixth fixture declared the beside treatment while retaining the heading label. Its independent keyboard probe could type and return, and its pointer control clicked the intended recipients. Its measured label placement failed qualification. The five valid fixtures and the deliberately broken fixture closed their browser contexts and removed their temporary data.

The app evaluator checked trusted input in the focused search field, the actual query received by the fixture, Escape delivery, closed sheet, restored Build focus and unchanged editor. Separate reset fixtures checked keyboard recipients and pointer hits on Build, Find commanders, search and the close button. These checks are private to the fixture. The offline report shows the policy’s projected steps and receipts.

## Reproduce

Use the pinned DeckLab checkout at `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f` and its matching local review dependencies. Each run and replay output must be a new directory.

```powershell
python -m percept.commander_field preview
python -m percept.commander_field run --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 2 --output artifacts\commander-field
python -m percept.commander_field replay artifacts\commander-field --output artifacts\commander-field-replay
```

The measured run is under `artifacts/m32-commander-field-02`. Its `matrix.json` records fixture qualification, policy outcomes and the reference difference of six fewer looks to finish reading the beside label. The frozen inputs and fixture exits record the application pin, code hashes and toolchain. The runs used Chrome 158.0.8127.37 and Playwright 1.65.0.

Open `replay/index.html#field-run-2-21` to inspect the reference typing action and its focus ref. The preceding two steps contain its label readings. Compare the heading’s last step at `#field-run-1-45`, the full policy beside the field at `#field-run-4-5`, and the rejected Enter at `#field-run-5-10`. The two-textbox scene findings appear in the same standalone report. [Roadmap acceptance checks](ROADMAP.md#32-identify-the-focused-commander-search-field) · [Earlier focus-on-entry comparison](VALIDATION.md#keyboard-entry-to-commander-search)

Re-exporting from the saved evidence reproduced the same HTML bytes. Offline Chrome opened a moved, renamed copy at 390 and 1280 CSS pixels. All 1,126 local links resolved and all 368 displayed steps matched the views, actions and receipts of the 16 saved traces. The report made no off-file requests. A separate run of the earlier full keyboard focus-on-entry comparison reproduced its six original projected steps and verdict.
