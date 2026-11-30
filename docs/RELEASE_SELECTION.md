# Choose release requirements from a saved baseline

Open a saved baseline to choose the outcomes a release must preserve. Each option identifies the task, scenario, layout, side, profile, rendering and search. Interrupted episodes also identify their recovery condition. Two paths can therefore require the same milestone on different layouts or under different profiles.

## Inspect and select

Save the measured suite once. An external app uses the same trusted registration that produced its matrix. After saving, the selector needs only the named baseline, which contains its verified snapshot and standalone replay.

```powershell
python -m percept.history save artifacts/original/matrix.json --store artifacts/baselines --name original
python -m percept.release_selection inspect --store artifacts/baselines --baseline original --output artifacts/path-selector
```

Open `artifacts/path-selector/index.html`. Choose a path's **Replay step** to inspect the evidence, select the outcomes, enter a requirements name and use **Download requirements**. Pass the downloaded JSON to `percept.history review --requirements`. Copy the whole selector directory to keep the links working offline.

A milestone supported by a reading or an action opens the last step needed to establish it. An independent result opens the end of the episode. A disabled option with a final-step link identifies a measured path on which the baseline missed that outcome. Selecting **Independent completion** asks the release review to preserve the evaluator's verdict for the entire task.

For a scripted release, `inspect` prints option IDs in the terminal. Use the IDs from the saved baseline you inspected. The optional text after `=` names the path in the final review. The exported requirements contain the full condition and milestone.

To require a target reading within a fixed number of paid looks as well as independent completion, add `max_first_read_looks` to the exported path. [Discovery cost requirements](RELEASE_COST.md)

Python callers can load the same snapshot with `percept.history_store.load_baseline(store, baseline_name)`, which returns the snapshot and replay path. In `percept.release_selection`, `catalog(snapshot)` lists the option IDs, conditions, evidence links and availability, and `select_requirements(snapshot, name, picks)` returns a validated requirements document.

## Gallery regression

The gallery acceptance check selected “The binned image returned to the gallery” twice, once for native Restore and once for its upper-left placement. The following commands use the original gallery baseline and its separately measured regression. To regenerate those inputs, follow the [revision-history demonstration](RELEASE_REVIEW.md#reproduce-the-seven-review-cases).

```powershell
$store = 'artifacts/m22-reviewed-release/baselines'
$gallery = 'artifacts/restore-history-release/regression/matrix.json'
$out = 'artifacts/gallery-selection'
python -m percept.release_selection inspect --store $store --baseline original --output "$out/chooser"
python -m percept.release_selection export --store $store --baseline original --name gallery `
  --pick '1-baseline:m2=Return the drawing from the native lightbox' `
  --pick '1-candidate:m2=Return the drawing with upper-left Restore' --output "$out/required.json"
python -m percept.history review $gallery --store $store --baseline original --expect application-revision `
  --requirements "$out/required.json" --output "$out/review"
```

The native path lost recovery when Restore moved below the viewport. The accepted baseline returned the image at step 1, while the regression ended at step 41 without returning it. The upper-left path retained step-1 recovery. The selection and the existing hand-written gallery requirements produced byte-identical reviews with verdict `lost` and exit 1. The qualification output is under `artifacts/m42-selector-gallery-01`.

## External course repeat

Use the clean and resumed suites from the [checklist comparison](SUITE_RESUME.md). The options below ask for a Clear reading under two profiles at 12 CSS px and a separately verified selective edit under the reference profile.

```powershell
$run = 'artifacts/m38-41-integration-01'
$registration = "$run/course/percept_adapter/registration.py"
$out = 'artifacts/course-selection'
python -m percept.history save "$run/clean/matrix.json" --adapter $registration --store "$out/baselines" --name checklist
python -m percept.release_selection inspect --store "$out/baselines" --baseline checklist --output "$out/chooser"
python -m percept.release_selection export --store "$out/baselines" --baseline checklist --name 'Checklist release' `
  --pick '3-candidate:m1=Full reader finds Clear' --pick '4-candidate:m1=Reference reader finds Clear' `
  --pick '8-candidate:complete=Persist the selective edit' --output "$out/required.json"
python -m percept.history review "$run/resumed/matrix.json" --adapter $registration --store "$out/baselines" `
  --baseline checklist --expect unchanged --requirements "$out/required.json" --output "$out/review"
```

Both saved suites qualified all eight fixture pairs. The full structured policy read Clear at step 1 and the reference policy at step 28. On the selective edit, the reference policy unticked “Radio off, phone away” at step 17. Its independent completion at episode end, step 18, verified that only shoes remained after reload. The resumed matrix preserved all three required outcomes and exited 0. The hand-written and exported requirements produced equal `review.json` contents, byte-identical HTML and the same linked steps.

The reference policy on the original 11 CSS px layout spent 40 looks without clearing either tick. Its independent completion (`4-baseline:complete`) linked to the last step and was unavailable for export. The command rejected that pick before writing a requirements file. The qualification used course commit `f3a27cd30a21f58de714ec40223c8ff621eebfef`. Its saved selector, requirements and two review packages are in `artifacts/m42-selector-course-01`.

## Offline browser check

After moving each selector and its replay together, offline Chromium opened all six gallery evidence links and all 72 course links at both 390 and 1280 CSS px. The course displayed the reasons for all 15 disabled choices. The four downloads from those checks passed the same requirements validator used by release review. A separate browser download selecting both gallery placements reproduced the `lost` verdict through the ordinary review command. Neither selector requested an external resource. See `artifacts/m42-selector-browser-01/results.json` and `artifacts/m42-selector-gallery-01/browser-evidence.json`.
