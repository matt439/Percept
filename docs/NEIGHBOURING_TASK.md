# Keep a single-item edit when changing Clear

The course checklist starts with **Thin, flat-soled shoes** and **Radio off, phone away** ticked. In one task the policy clears the checklist. In the other it unticks the radio item and keeps shoes ticked. Both start at the bottom of the same page in a fresh 960 × 720 CSS-pixel browser context.

## Required paths

The course registration declares the priorities before the run. Both use the full structured and reference profiles, default text, a 40-look allowance and a 60-action allowance. Each candidate is paired with a fresh original 11 px Clear beside the tally.

| Decision | Required outcome under both profiles |
| --- | --- |
| `checklist-reset` | Read and activate Clear, with no ticks left in the page or storage. The single-item result is shown alongside. |
| `checklist-both` | Preserve the reset and the selective edit. For the edit, read and activate the named item, then verify the exact remaining tick in the page, storage and a reloaded checklist. |

The two tasks use the same visible controls. The selective policy scans upward from the bottom of the list. After searching a viewport it can scroll up by 65% of its height, leaving overlap with the next viewport. It clicks the native label only when it can read the complete name. The trusted side tracks the label's CSS-pixel bounds across scrolls and verifies which checkbox the admitted click reached. The policy receives the projection and receipt.

## Measured decision

**Use 12 px Clear beside the tally for both priorities.** It was the only design on which the reference policy cleared the checklist. Both policies also unticked the radio item and preserved shoes on all three layouts.

| Required path | Original 11 px | Raised 11 px | Beside tally at 12 px |
| --- | --- | --- | --- |
| Reset, full structured | Cleared at step 1, zero paid looks | Same | Same |
| Reset, reference | Both ticks remained after 40 looks | Both ticks remained after 40 looks | Read and cleared at step 28 after 27 paid looks |
| Untick radio, full structured | Only shoes remained, step 12 after 10 paid looks | Same | Same |
| Untick radio, reference | Only shoes remained, step 17 after 15 paid looks | Same | Same |

The reset gain has no measured cost to selective discovery on these paths. Every selective policy scrolled up once. The label was outside the initial viewport and entered it at a scroll offset of 800 CSS px. The full and reference policies clicked the native radio label after reading it. The page and browser storage retained exactly `["shoes"]`, and the reloaded checklist showed the same state.

In every selective fixture a separate ordinary click on shoes also produced **1 OF 13 TICKED**. Both page and storage then contained only `["radio"]`, including after reload. The evaluator rejected this check even with a completion claim. The fixture reseeded both ticks and reapplied the measured Clear treatment before running the policy.

All eight pairs qualified. The 16 fresh fixtures had byte-identical pre-treatment captures and the same recorded start hash. Both tasks measured the original Clear at (216, 411.27), the raised Clear at (24, 341), and the 12 px Clear at (216, 411.27). The larger control grew from 163.41 × 38 to 174.81 × 39 CSS px. The source was course revision `f3a27cd30a21f58de714ec40223c8ff621eebfef`. The complete frozen matrix is `artifacts/m39-41-external-course/qualification/matrix.json`.

The measured briefs are `artifacts/m39-41-external-course/checklist-reset/index.html` and `artifacts/m39-41-external-course/checklist-both/index.html`. In the suite replay, open `#pair-4-baseline-41` and `#pair-4-candidate-28` for the reference reset, then `#pair-8-baseline-17` and `#pair-8-candidate-17` for its neighbouring edit. The paired difference in paid looks to first reading remains unset for the reference reset because only the larger button was read.

## Reproduce both decisions from one run

Prepare the local course checkout, adapter package and Playwright path using the [external checkout instructions](EXTERNAL_APP.md#reproduce-the-comparison). Copy all current `.py` and `.cjs` files from `examples/manual_course` into that package. From the Percept checkout, use the resulting `$course`, `$adapter`, `$pw` and `$lab` variables with fresh output directories.

```powershell
$suite = Join-Path $lab 'neighbouring-suite'
$scenarios = @('--scenario', 'clear-design-raised', '--scenario', 'clear-design-larger',
               '--scenario', 'untick-design-raised', '--scenario', 'untick-design-larger')
python -m percept.suite run --adapter $adapter --source $course --playwright $pw @scenarios --output $suite
$matrix = Join-Path $suite 'matrix.json'
python -m percept.candidate_choice $matrix --adapter $adapter --choice checklist-reset --output (Join-Path $lab 'reset-choice')
python -m percept.candidate_choice $matrix --adapter $adapter --choice checklist-both --output (Join-Path $lab 'both-choice')
```

Open `both-choice/index.html` and follow the target readings and accepted actions for each path. The decision and replay move together when you copy the report directory. The original episode directories are needed to rebuild the report.
