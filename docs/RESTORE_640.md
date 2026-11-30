# Two Restore controls in a 640-pixel lightbox

**Add an upper-left Restore at 640 × 720 and default text if the priority is to shorten the reference search.** Keeping native Restore and adding the second button reduced paid looks to first reading from 35 to 17. At **125% text, keep native alone**. Both layouts recovered through native after 15 looks. At **960 × 720 and default text, keep native alone**. Both layouts took 14 looks in the earlier study. [960-pixel comparison](RECOVERY_ROUTES.md)

Each policy started in the lightbox with the same binned synthetic drawing open. The reference coverage search had 40 looks. Its first reading of Restore led to a coordinate click in the same step. In every design episode, the evaluator verified the drawing's return to the original gallery inventory.

| Viewport and rendering | Native alone | Native plus upper-left | Reference decision |
| --- | --- | --- | --- |
| 640 × 720, default | Native at step 36 after 35 looks | Upper-left at step 18 after 17 looks | Add the upper-left route |
| 640 × 720, 125% | Native at step 16 after 15 looks | Native at step 16 after 15 looks | Keep native alone |
| 960 × 720, default, prior study | Native at step 15 after 14 looks | Native at step 15 after 14 looks | Keep native alone |

In the two-button 640-pixel layouts, the reference search read only the route it activated. At both text sizes, the full structured control read both routes at step 1 and activated native. These decisions apply to the lightbox start and measured policies. The gallery-to-lightbox path is a separate task.

## Fixture checks

All four 640-pixel design pairs qualified. The two matched authoring controls brought the total to 12 fresh fixtures. The unchanged pair reproduced the native geometry, trace and verdict. Deliberately omitting the second button failed candidate qualification while the full policy still passed by activating native. All 12 fixtures closed their contexts and browser, stopped their server, and removed their temporary data.

| Text | Restore font | Native bounds before and after installation, x / y / width / height | Upper-left bounds, x / y / width / height |
| --- | --- | --- | --- |
| Default | 14 CSS px | 386.89 / 606.00 / 78.05 / 58.00 | 102.39 / 129.59 / 78.05 / 58.00 |
| 125% | 17.5 CSS px | 443.11 / 600.75 / 81.95 / 63.25 | 102.39 / 129.59 / 81.95 / 63.25 |

The browser measured both button labels across two unclipped lines. After policy evaluation, 16 independent probes exercised every installed route across the 12 fixtures. Each used a reset gallery at the measured rendering and an ordinary click at the button center. The intended control received the click, the original gallery inventory returned and the generation queue stayed empty.

## Reproduce and inspect the decision

Use the pinned AuraDream checkout and local fake-server environment. The narrow and wide suites can be measured independently. A saved 960-pixel matrix from the earlier two-control comparison can also supply the wide result. [Adapter prerequisites](ADAPTERS.md#try-a-worked-comparison)

```powershell
$aura = 'C:\Projects\AuraDream'
$pw = 'C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core'
$out = 'artifacts\my-restore-widths'
$fixture = @('--app', 'auradream', '--controls', '--auradream', $aura,
             '--fixture-python', "$aura\.venv\Scripts\python.exe", '--playwright', $pw, '--jobs', '2')
python -m percept.suite preview --app auradream --scenario gallery-routes-640 --controls
python -m percept.suite run @fixture --scenario gallery-routes-640 --output "$out\640"
python -m percept.suite run @fixture --scenario gallery-routes --output "$out\960"
python -m percept.route_choice "$out\640\matrix.json" "$out\960\matrix.json" --output "$out\decision"
```

Open `decision/index.html` and follow a route's first-reading or activation link. `decision/decision.json` contains the same per-rendering advice and relative citations. Copy the entire `decision` directory to move both replays.

The recorded run uses AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`, Chrome `158.0.8127.37` and Playwright Core `1.65.0`. The fresh 640-pixel matrix is `artifacts/restore-640-01/matrix.json`. Its frozen inputs remained stable. The combined brief at `artifacts/restore-640-decision/index.html` also includes `artifacts/recovery-routes-release-02/auradream/matrix.json` for the prior 960-pixel decision. In the recorded brief, the four decisive reference steps at 640 pixels are in source 2, pairs 3 and 4.

The copied brief opened offline at 390 and 1280 CSS pixels. All 24 distinct step citations resolved. All 150 exported observations, actions and receipts matched their source steps across the two matrices, and the browser made zero requests outside the copied directory.
