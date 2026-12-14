# DeckLab UI review

This review follows the 18 ranked walkthroughs in DeckLab's `decklab/design/feature-inventory.md`. The review pin is `da755bb38f82f5a5c64bc62a51fd58971abf0994`. The evidence folder stores a copy of the inventory from that exact commit, including the detailed features outside the 18 walkthroughs.

## December 3 review

The [ranked review](../artifacts/decklab-ui-review-20261203/review.md) covers 57 decision paths across all 18 workflows. All 654 Percept episodes qualified in 393 and 1280 CSS-pixel Chromium viewports at 100% and 125% root text. The 38 DeckLab browser suites contributed 859 passing case reports. The [feature ledger](../artifacts/decklab-ui-review-20261203/feature-coverage.md) accounts for all 246 entries, with at least one qualified suite mapping or passing component check for 199 of the 201 browser and administration entries. Configured outside sign-in and Home Screen enrollment remain unexercised.

The first product issue to investigate is the intermittent focus move from **Move** to the card viewer when the purchase queue changes density at 200% text. The 393 px editor experiment kept **Compare lists** on one line at 125% text. The full structured policy recovered immediately, while the reference and narrow policies still exhausted 40 looks. The Commander sources disclosure began at 2419 CSS px at default text and 2817 CSS px at 125%. That makes a link beside the verdict a concrete placement to compare next. The ranked review links the browser proof, projected steps and candidate comparison.

The final matrices are under `measured/default` and `measured/enlarged` in the evidence folder. The original attempts document the fixture's saved-history HTTP 500 and the click receipt when a disclosure changed below the viewport. The final rerun uses a scenario-scoped synthetic history response and confirms offscreen disclosure transitions in the trusted input bridge. The native qualification index retains unsuccessful attempts and any archived test adjustments.

## What the measurements cover

- **Percept** starts from a named screen in each scenario. Some screens start with a prerequisite menu, tab or fixture record already open. Each policy searches for a task cue using the full structured, reference or narrow projection. It reads text or clicks a current observed control at the proposed CSS point. Independent browser checks verify the target and its effect. The browser starts a separate context for the scripted control. Look counts measure the declared policy and budget on the pinned layout.
- **DeckLab browser suites** execute real web entry points in the same archived revision. Their native assertions can verify synthetic persistence, recover lost confirmations, check access and inspect responsive behavior. Look for the individual assertion linked in the coverage ledger. Screenshots and their dependent checks are suppressed in this review.
- **Detailed feature ledger** accounts for the entire catalogue and marks the evidence by feature. Camera hardware, Safari and physical devices, participant behavior, real simulation engines, live accounts and external services require separate evidence. The catalogue also includes CLI, hosting and development work outside the browser review.

The trial traces contain projected views, actions and receipts. The worker summary carries separate browser-side checks. The structured projection still caps observed regions, and the click policy matches the requested words within a single chunk. Review a missed or high-cost cue with both sources, especially when the visible label wraps or the full structured condition also misses it. The review applies each measured font size to its word in a compound control. Earlier experiments keep their original projector settings.

## Choosing the Library Preview button

**Use the repeated Preview beside the deck link when the search can use the title and its row.** It opened the requested deck on the first click for all three profiles at both text sizes. The named button had five correct first clicks and one search that never clicked. For a search using the action label alone, the named button avoided wrong first clicks, but three paths stopped without opening the deck. [Open the comparison and its projected steps](../artifacts/library-preview-qualified/brief/index.html)

| Search | Repeated Preview beside the link | Named Preview below the link |
| --- | --- | --- |
| Action label | 4/6 correct first. Both full structured searches clicked the selected deck three times before opening the requested deck. | 3/6 correct first. Narrow at both sizes and reference at 125% stopped without clicking. |
| Title and row | 6/6 correct first. Both full structured searches opened the requested deck on step 1. | 5/6 correct first. Narrow at 125% read the title and stopped without clicking. |

At both text sizes the full structured search clicked the exact point previously suggested from the saved first view. The independent browser witness recorded the requested deck's button at (532, 718) CSS px at 100% and (526, 790) at 125%. At 125%, narrow combined `Synthetic home woodland` at step 35 with `home woodland deck` at 36 and clicked the adjacent **Preview** at 37. On the named layout at that size, the button started at y = 909.375, below the 852 px viewport. Narrow saw the entire title at step 11 and used all 40 looks without a click. [Original narrow click](../artifacts/library-preview-qualified/brief/replay/original-row-narrow-125.html#step-37) · [Named narrow title reading](../artifacts/library-preview-qualified/brief/replay/named-row-narrow-125.html#step-11)

### Measurements behind the Library result

The task starts with **Woodland Council** selected and asks the policy to preview **Synthetic home woodland deck**. Each run records the first native click, its actual recipient and the detail pane visible afterward. A click on the already-selected deck counts as a wrong first click even if a later click opens the requested deck. A search that never clicks is a separate outcome.

The original layout puts a repeated **Preview** button beside each deck link. The named layout places **Preview** followed by the deck name below its link. Both use the ranked review's pinned fixture. The named layout uses only `decklab/web/library.js` and `decklab/web/library.css` from DeckLab revision `05be3fec83a026932b5d3b2881047befd13c743d`. The comparison crosses both layouts with label and title-and-row searches, full structured, reference and narrow profiles, and 100% and 125% root text at 1280 × 852 CSS px. Both searches receive the same requested deck name and action cues. The independent browser control starts from a fresh selection.

To run all 24 episodes and rebuild the decision from their saved evidence, choose fresh directories.

```powershell
$deck = 'C:/Projects/DeckLab'
$study = 'artifacts/my-library-preview'
python -m percept.library_preview run --decklab $deck --fixture-python "$deck/.venv/Scripts/python.exe" --output $study
python -m percept.library_preview replay $study --output artifacts/my-library-preview-rebuilt
```

Open `brief/index.html` under the study directory or `index.html` in the rebuilt report. Each result links to the projected title readings and the first click or final stop. [Fixture qualification and replay audit](VALIDATION.md#library-preview-first-clicks)

## Reproduce

Install Percept's contract dependencies and use a DeckLab checkout with the browser review's pinned Node dependencies, Python environment and local Chromium. The runner archives the pinned commit and uses DeckLab's owned disposable fixture runner without starting the ordinary DeckLab server. Percept's earlier DeckLab studies keep their own source pin.

```powershell
$decklab = 'C:\Projects\DeckLab'
$fixturePython = Join-Path $decklab '.venv\Scripts\python.exe'
$out = 'artifacts\decklab-ui-review'

python -m percept.decklab_review preview
python -m percept.decklab_review run --decklab $decklab --fixture-python $fixturePython --output $out
python -m percept.decklab_review run --decklab $decklab --fixture-python $fixturePython --output "$out\enlarged" --text-scale 125
python -m percept.decklab_review_qualification --decklab $decklab --fixture-python $fixturePython --output "$out\qualification"
python -m percept.decklab_review_components --decklab $decklab --fixture-python $fixturePython --output "$out\components"
python -m percept.decklab_review report --output $out --additional-discovery 'enlarged\discovery.json'
```

Open `review.md` for the ranked outcomes and `feature-coverage.md` for the individual catalogue entries. Select a rank with `--rank` or a named scene with `--id` on `preview` and `run`. Repeat either flag to select several. Use `--resume` with the same output and frozen inputs to reuse fully qualified batches while retaining previous attempts.
