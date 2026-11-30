# Correcting a Commander query while results change

**Clear the cached Commander rows when the query changes.** Both layouts let the name-checking policies open the requested card. Clearing also protected a second policy that opened the first ranked result it saw. With the old rows clickable, it typed `Marwyn` and then opened **Azami, Lady of Scrolls**. With the rows cleared, it opened **Marwyn, the Nurturer** once the new response arrived.

The experiment starts in the focused search field of an unsaved DeckLab Commander editor. The previous query has one cached card and a refresh in flight. Both layouts show the same pending message and correction cue. The policy reads the cue, selects the text in the observed field and types a replacement. One layout keeps the original native buttons and handlers alive during the new query. The other uses DeckLab's ordinary clearing behaviour. Both rely on the app's own generation check when an older response arrives late.

## Reproduce

Run the two-query scene first or let the Commander command run it automatically. Use a fresh output directory for each command.

```powershell
python -m percept.commander_pending preview
python -m percept.commander_pending run --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 2 --output artifacts\commander-pending
python -m percept.commander_pending replay artifacts\commander-pending --output artifacts\commander-pending-replay
```

If the [two-query scene](PENDING_SEARCH.md) already ran, add `--scene artifacts\pending-search` with its actual output path. The command copies and rechecks its frozen inputs, private evidence, projected steps and summary. Each subsequent app episode starts its own disposable archive of DeckLab `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. The release measurement is in `artifacts/m34-commander-pending-01`. Open `replay/index.html` locally, or move that single file to another directory and open it offline.

## What each comparison can tell you

The priority was to preserve correct named selections, then prevent a demonstrated wrong selection by the first-available policy when the named paths tied. The reference policy pays for text with explicit looks. The full structured control can read current projected text immediately. The two strategies share the same query correction. For selection, one looks for a distinctive word in a card's name and the diagnostic strategy recognizes a ranked card by its visible coverage summary.

The virtual clock controls delivery of the two query responses to DeckLab. The native input debounce and local HTTP run before the corrected request enters that clock. The immediate schedule delivers both responses at 1 ms, the delayed schedule delivers the old response at 1 ms and the corrected response at 100 ms, and the out-of-order schedule delivers the corrected response at 100 ms and the old response at 200 ms. A separate reset checks the visible, hittable identities at 0, 1, 100 and 200 ms and verifies the detail that opened. Time in the table refers to this response clock.

| Named search | Reference, both layouts | Full structured, both layouts |
| --- | --- | --- |
| Immediate, Azami to Marwyn | 36 paid looks to first reading, opened at 200 ms | 0 looks, opened at 1 ms |
| Delayed, Azami to Marwyn | 39 looks, opened at 200 ms | 1 look, opened at 100 ms |
| Out of order, Azami to Marwyn | 39 looks, opened at 200 ms | 1 look, opened at 100 ms |
| Delayed, Marwyn to Azami | 23 looks, opened at 200 ms | 1 look, opened at 100 ms |

The name-checking policies opened the requested card in both layouts even when the original response arrived last. The standalone replay contains the two first-available episodes at `#commander-run-17-3` and `#commander-run-18-5`. The first shows the still-readable Azami button receiving the click at 1 ms. In the second, the earlier row was absent and Marwyn received the click at 100 ms. Both stop actions reported completion. The fixture independently checked the trusted click, API detail request, displayed card heading and unsaved editor. All pairings used the same starting projections and budgets.

## Empty-result regression

The older correction task starts with the typo `Marwym` and no result, giving a separate comparison of two cue placements. Run it with the original suite command.

```powershell
python -m percept.suite run --scenario commander-correction --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 2 --output artifacts\empty-result-correction
```

All four fixtures in `artifacts/m33-37-integration/commander-regression` qualified. Their 93 projected steps and independent outcomes matched the [existing correction baseline](VALIDATION.md#correcting-a-commander-search). Full structured selected the right card in both positions. Reference selected it with the cue below the empty results and stopped before correction with the cue beside the field.
