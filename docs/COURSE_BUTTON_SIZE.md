# Size and placement of the course checklist reset

**Use 12 CSS pixels for Clear the ticks.** It was the smallest tested font that let the reference policy read the button, click it and clear both saved ticks. The full structured policy retained its reset. At 13 pixels the reference policy needed the same 27 looks, and the larger control displaced the adjacent Print button and tally further.

At 12 pixels, **both positions support a reset**. If faster discovery by the measured reference search also matters, choose the left margin. It read and clicked there after six paid looks, compared with 27 beside the tally. The full structured control read and clicked both positions on its first step.

## Size at the native anchor

Each fixture opened the actual checklist at its bottom in a 960 × 720 viewport with shoes and radio ticked. The only change requested here was the font size of the existing button at (216, 411.27). Its browser handler, text, viewport, search and 40-look allowance stayed fixed. The reference profile's minimum font was 12 CSS pixels.

| Computed font | Button width × height, CSS px | Print and tally displacement from 11 px | Reference | Full structured |
| --- | --- | --- | --- | --- |
| 11 px | 163.41 × 38 | Original | Stopped at step 41 after 40 looks. Both ticks remained. | Reset, 0 looks |
| 12 px | 174.81 × 39 | 11.41 px right, 1 px down | Reset at step 28, 27 looks | Reset, 0 looks |
| 13 px | 186.20 × 41 | 22.80 px right, 2 px down | Reset at step 28, 27 looks | Reset, 0 looks |

All three label words stayed on one line. At exactly the threshold, the projected view supported reading the original button label. The evaluator witnessed the accepted click, counted zero checked inputs, read the empty saved list and verified the displayed `0 OF 13 TICKED`. Neither size comparison has a reference difference in looks to first reading because the 11-pixel baseline had no first reading.

The reversal measured the native button at 13 pixels, removed the style override, verified the original 11-pixel word and control geometry, and ran the policy. The reference policy repeated the original 40-look miss. The full policy reset the reverted checklist. Omitting either requested font increase failed the corresponding treatment check even though the full policy cleared the app.

## Placement at 12 pixels

The left-margin treatment moved the existing 174.81 × 39 button to (24, 340.5). Print and the tally kept their sized native positions. Both policies restored the checklist in both layouts, so the earlier placement tie on the completion requirement holds. The qualified reference reading difference is −21 looks. At 11 pixels neither position had a reference reading. The discovery comparison applies to this seeded start, viewport and deterministic search. [Original placement comparison](EXTERNAL_APP.md#measured-comparison)

## Reproduce

Use a local Manual Transmission Course checkout containing `f3a27cd30a21f58de714ec40223c8ff621eebfef`, Percept's Python dependencies, Chrome, Node and the pinned Playwright Core. From the Percept root, choose fresh output directories.

```powershell
$course = 'C:/Projects/ManualTransmissionCourse'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$adapter = 'examples/manual_course/registration.py'
$out = 'artifacts/course-font'

python -m percept.suite preview --adapter $adapter --scenario clear-size-12 --scenario clear-size-13 --controls
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-size-12 --scenario clear-size-13 --controls --output "$out/sizes"
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-size-reverted --profile reference --output "$out/reversal"
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-placement-12 --controls --output "$out/placement"
python -m percept.suite replay "$out/sizes/matrix.json" --adapter $adapter --output "$out/rebuilt-sizes"
```

Select the placement size from the measured native-font outcomes. The registration also offers `clear-placement-13` if 13 is the smallest qualifying size. The original 11-pixel comparison remains `clear-placement`. Each output contains a portable `replay/index.html` with links to each reading, accepted click and final step. The trusted episode's `percept-qualification/summary.json` records the original, native-sized, actual and restored geometry under `typography`. The rendering profile records the unchanged default viewport before treatment. [External adapter and fixture](EXTERNAL_APP.md#what-the-course-author-supplied)

## Open the decisive steps

Open each replay under the output directory you passed as `$out`. Append the indicated fragment to its address, or follow the corresponding step link in the report. For the recorded qualification, the local output root was `artifacts/m29-course-size-01/qualification`.

| Replay under `$out` | Evidence | Fragment |
| --- | --- | --- |
| `sizes/replay/index.html` | Reference search ended at 11 px | `#pair-2-baseline-41` |
| `sizes/replay/index.html` | Reference read and clicked 12 px and 13 px | `#pair-2-candidate-28`, `#pair-4-candidate-28` |
| `sizes/replay/index.html` | Full structured reset at 12 px and after reverting to 11 px | `#pair-1-candidate-1`, `#pair-7-candidate-1` |
| `sizes/replay/index.html` | Omitted 12-pixel style | `#pair-5` |
| `reversal/replay/index.html` | Reference stopped after restoration of 11 px | `#pair-1-candidate-41` |
| `placement/replay/index.html` | Native and left-margin 12-pixel reference clicks | `#pair-2-baseline-28`, `#pair-2-candidate-7` |

Each comparison's `matrix.json` sits beside its replay directory. The [course conformance instructions](EXTERNAL_APP.md#reproduce-the-comparison) reproduce the separate adapter checks.

The recorded run used Python 3.14.2, Node 24.14.0, Playwright Core 1.65.0 and Chrome 158.0.8127.37. Six design pairs and six control pairs used 24 fresh fixtures. Every design pair qualified, all control expectations were met, and each suite's before-and-after input hashes matched. Each browser closed, its temporary archive was removed and the source digest held. All three reports rebuilt byte-for-byte from the frozen matrices. The original 11-pixel suite also reproduced its two design pairs and two authoring controls. The external conformance check passed, including interrupted fixture disposal.

At 390 and 1280 pixels, the three moved and renamed offline reports loaded only their local HTML files. At each width all 957 fragment links resolved, all 291 displayed steps and 96 milestone annotations matched their episodes, and all 52 distinct cited steps opened.
