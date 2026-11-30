# Choose among three layouts in an external app

**Use 12 CSS px for Clear beside the checklist tally.** This was the only candidate that let the reference policy find the button and clear the two saved ticks. The full structured control completed the reset with all three designs. Requiring both policies to untick the radio item while preserving the shoes tick kept the same choice. [Single-item edit and wrong-item control](NEIGHBOURING_TASK.md)

| Clear design | Bounds in viewport CSS px (x, y, width, height) | Full structured reset | Reference reset |
| --- | --- | --- | --- |
| Original, 11 px beside tally | 216, 411.27, 163.41, 38 | Click at step 1, zero looks | Unread after 40 looks |
| Raised, 11 px in left margin | 24, 341, 163.41, 38 | Click at step 1, zero looks | Unread after 40 looks |
| Larger, 12 px beside tally | 216, 411.27, 174.81, 39 | Click at step 1, zero looks | Click at step 28 after 27 looks |

The reference profile has a 12 CSS px minimum font size. Moving the original button left preserved its 11 px text. Enlarging it at the original anchor let the policy cite its label and activate its ordinary handler. For the 12 px reading and click, open `source-1/index.html#pair-4-candidate-28` from either brief. The two 11 px searches ended at `#pair-2-baseline-41` and `#pair-2-candidate-41`. Their first-reading differences against larger Clear are undefined. [Separate comparison of two positions at 12 px](COURSE_BUTTON_SIZE.md#placement-at-12-pixels)

## Reproduce the decisions

Use a local Manual Transmission Course checkout containing the pinned revision, Percept's Python dependencies, Git, Node, Chrome and Playwright Core. From the Percept root, create a disposable course checkout. Choose a fresh output directory.

```powershell
$lab = New-Item -ItemType Directory -Path artifacts/course-design-comparison -ErrorAction Stop
$course = Join-Path $lab 'course'
git clone --local --no-hardlinks C:/Projects/ManualTransmissionCourse $course
git -C $course checkout --detach f3a27cd30a21f58de714ec40223c8ff621eebfef
$package = New-Item -ItemType Directory -Path (Join-Path $course 'percept_adapter')
Copy-Item examples/manual_course/*.py, examples/manual_course/*.cjs $package
$adapter = Join-Path $package 'registration.py'
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$scenarios = @('--scenario','clear-design-raised','--scenario','clear-design-larger',
               '--scenario','untick-design-raised','--scenario','untick-design-larger')

python -m percept.suite list --adapter $adapter
python -m percept.suite preview --adapter $adapter @scenarios
python -m percept.suite run --adapter $adapter --source $course --playwright $pw @scenarios --jobs 2 --output "$lab/qualification"
python -m percept.candidate_choice "$lab/qualification/matrix.json" --adapter $adapter --choice checklist-reset --output "$lab/checklist-reset"
python -m percept.candidate_choice "$lab/qualification/matrix.json" --adapter $adapter --choice checklist-both --output "$lab/checklist-both"
```

Open either decision's `index.html`. Its `decision.json` lists each required path, verified result, missed requirement and citation. Move the whole decision directory to retain its relative links to the standalone projected replays.

The recorded run lives in `artifacts/m39-41-external-course/qualification`, with `checklist-reset` and `checklist-both` beside it. Eight pairs qualified in 16 fresh browser fixtures at 960 × 720 CSS px. The pre-treatment capture matched across all 16 episodes. All fixtures recorded cleanup and the frozen implementation hashes held throughout the run. The course commit was `f3a27cd30a21f58de714ec40223c8ff621eebfef`. The run used Python 3.14.2, Node 24.14.0, Chrome 158.0.8127.37 and Playwright Core 1.65.0.

## Declare the choice in another app

A `ChoiceTask` names one registered task, its alternative scenarios, the required rendering/profile/search conditions and the milestone that cites the successful input. Each scenario compares one alternative with the same baseline and task. A `DesignChoice` lists the measured tasks and the subset that must pass. The course registers the same two measured tasks under two choices, then changes only the required subset. A measured path counts as met when its outcome milestone points to a step and the independent evaluator verifies completion. [Course declarations](../examples/manual_course/choices.py) · [Task definitions](../percept/suite_types.py)

Each report rebuilds the original comparisons from their frozen inputs and saved episodes. Within each condition it checks that repeated baselines agree on the start, implementation, measured geometry, projected steps, milestones and evaluation. Across required paths it checks the application, toolchain and frozen suite look limit. Each profile retains its own reading budget when the suite uses profile defaults. If an optional task was measured against different inputs, its rows link the source pairs and the decision uses the qualified required paths. The brief distinguishes a unique choice, a tie, measured misses and inconclusive evidence.

Reversing the scenario, condition and task declaration order produced byte-identical decisions, HTML briefs and replays for both course choices. The shared comparison logic also runs on the saved DeckLab Undo measurements, including tied, unmet, missing and incompatible evidence controls. [DeckLab decisions and control commands](DESIGN_CHOICES.md)
