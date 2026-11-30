# Should recovery have a second control?

DeckLab's native Undo and its raised variant each supported a different search. The new comparison keeps native Undo in place and adds a second button 300 CSS pixels above it. In AuraDream, the same comparison starts in a lightbox with a binned synthetic drawing. Its candidate retains native Restore and adds a button at the earlier upper-left placement. Both controls lead to the application's ordinary recovery action. [Earlier DeckLab placements](DESIGN_CHOICES.md) · [Earlier AuraDream placements](VALIDATION.md#auradream-layout-comparisons)

**Add the second Undo for DeckLab's default-text requirement.** The two-control layout preserved both outward recoveries and gained both top-to-bottom recoveries. Each cell gives the step at which the policy activated Undo and the evaluator verified the original editor.

| Default text, 393 × 852 CSS pixels | Native alone | Native plus raised Undo |
| --- | --- | --- |
| Reference, outward | Native at step 17 | Native at step 17 |
| Narrow, outward | Native at step 22 | Native at step 22 |
| Reference, top-to-bottom | Ended without reading Undo | Raised at step 36 |
| Narrow, top-to-bottom | Ended without reading Undo | Raised at step 37 |

At 125% text the reference policy again used native Undo on the outward path (step 22) and gained recovery through the raised control on the top-to-bottom path (step 38). Both narrow searches spent all 40 looks and stopped at step 41 before Apply on both layouts. The two-control design therefore has a measured benefit for the reference profile at that size. The narrow profile's recovery remains unresolved. The full structured policy recovered through native at step 2 on every DeckLab layout and rendering.

The [line-following comparison](DRAFT_LINE_READING.md#enlarged-undo-after-apply) subsequently measured narrow recovery after Apply using the wrapped status. It recovered outward through native and missed both controls on the top-to-bottom search.

**Keep native Restore for AuraDream's 960 × 720 lightbox at default text.** The reference policy read and activated native Restore at step 15 after 14 paid looks on both layouts. The full structured policy could read both controls at step 1 and activated native. Independent probes confirmed the upper-left button could also restore the same drawing. At 640 × 720, adding the button saved 18 looks at default text and none at 125%. [640-pixel comparison](RESTORE_640.md) · [Viewport measurements](VALIDATION.md#viewing-and-input-conditions)

## Reproduce the comparisons

Run these commands from the Percept checkout with the local fixture environments and a fresh output directory. The previews show each profile, rendering and search before any browser starts. [Adapter prerequisites](ADAPTERS.md#try-a-worked-comparison)

```powershell
$deck = 'C:\Projects\DeckLab'
$aura = 'C:\Projects\AuraDream'
$pw = Join-Path $deck 'decklab\ui_review\node_modules\playwright-core'
$out = 'artifacts\my-recovery-routes'
python -m percept.suite preview --scenario undo-routes --controls
python -m percept.suite preview --app auradream --scenario gallery-routes --controls
python -m percept.suite run --scenario undo-routes --controls --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --jobs 4 --output "$out\decklab"
python -m percept.suite run --app auradream --scenario gallery-routes --controls --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --jobs 2 --output "$out\auradream"
python -m percept.route_choice "$out\decklab\matrix.json" "$out\auradream\matrix.json" --output "$out\decision"
```

Open `decision/index.html` for the design choices and `decision/decision.json` for their machine-readable equivalents. Each cited step opens the policy's projected view, action and receipt. The whole `decision` directory can be copied to another machine. Rebuilding it from the matrices requires the adjacent episode directories and their frozen inputs.

## How the decision works

DeckLab's default-text requirement covers four paths. A reference or narrow policy must find its way back to the original editor, whether it searches outward from Apply or starts from the top of the page. To choose the two-button design, require verified recovery along all four paths. Evaluate 125% text separately. For an episode that ends before Apply, the report shows how far the policy got. There was no changed draft from which to recover.

AuraDream's reference search starts with the relevant lightbox already open. First require the same binned drawing to return to the gallery. If both designs preserve recovery, prefer the one that costs fewer paid looks to first read a recovery control. This decision applies at the measured viewport. The full structured control provides an independent check under immediate reading. [Earlier viewport and text-size comparison](VALIDATION.md#viewing-and-input-conditions)

The policy episode records which control the policy read and which received its click. If it reads both in one view, both receive a reading citation and only the activated route receives an activation citation. After the policy finishes, the private fixture checks both positions and dispatches ordinary coordinate clicks from reset states. An unchanged control repeats the native layout. An omitted-treatment control leaves native available, so the policy can recover even though the requested second button is missing.
