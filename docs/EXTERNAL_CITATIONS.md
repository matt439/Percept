# Cite a reading, a click and the resulting state

The external checklist and two-field form use the same public evidence functions. The checklist verifies which button cleared its planted ticks. The form verifies which click submitted the corrected values and whether both survived a reload. A control can be readable and receive a click while the requested task still fails. [Checklist registration](../examples/manual_course/registration.py) · [Form evaluator](../examples/form_correction/evidence.py)

## Write an external evaluator

Call `control_path` on the trusted side with the projected steps, measured bounds, exact visible label, expected native recipient and the app's independent state check. For a successful transition, supply the dispatch ordinal, dispatched CSS-pixel point and the recipient the app actually observed. The ordinal is one-based and counts every dispatched click, including clicks with a no-effect receipt. A stale or rejected input takes no ordinal. For a task that never produced the transition, pass `changed=False, witness=None`. [Public functions](../percept/task_evidence.py)

```python
from percept.core import Box
from percept.task_evidence import control_path

path = control_path(
    steps, bounds=Box(**measured_button), label="Clear the ticks",
    recipient="clearChecks", changed=checklist_cleared, witness=clear_click,
)
```

The first reading gives the one-based step, the view’s own reference and the number of preceding paid looks. The helper checks the current action’s reference, projected shape, measured bounds, exact point and matching applied receipt before returning an action step. A missing reading or action stays unset. A contradictory success claim raises an error. An app with a moving control can pass a function of the one-based step that returns its measured viewport bounds, or `None` while it is absent.

Use `after` to limit the reading to a particular phase. The form uses `projected_reading` for the error text after the first rejected Save and `control_path` for Save after the field edit. The latter can therefore distinguish reading the original Save from reading the button that submits the correction. Storage keys, native event logs and browser measurements stay inside the evaluator.

## Results from the external checkouts

| Task | Observed reading and action | Independent result |
| --- | --- | --- |
| Clear the checklist | The full policy read the real Clear and clicked it at step 1 in both placements. The reference policy spent 40 looks and stopped without a reading. | Both ticks cleared from the page and storage on the full runs. Both remained on the reference runs. The omitted placement failed fixture qualification even though the full policy cleared the list. |
| Two buttons labelled Clear the ticks | The full policy read the original at step 1. Its click at (102, 40) reached the duplicate and received an applied receipt. It claimed completion at step 2. | The actual recipient was `decoyClear`. Shoes and radio remained ticked in the page and in storage. Claiming that this click cleared the list failed the recipient check. Relabelling the witness as the original still failed the point and projected-control checks. |
| Correct the form | All four full runs read and activated Save at step 5 after editing the named field at step 4. The wrong-field probe also read Save at step 5. | Reload recovered B2 / Z9 or B3 / Z4 on the four successful paths. The wrong-field submit was rejected and had no verified save step. The false completion claim also failed. |
| Find the correction at reference aperture | The reference policy read the correction after 19 paid looks above the form and nine beside either field. | All four runs ended without an edit. The original stored values survived reload. |

The course comparison ran four pairs in eight fixtures from course pin `f3a27cd30a21f58de714ec40223c8ff621eebfef`. All eight disposed their browser and scratch directory. The form compared ten cases including two negative controls. All ten fixture checks qualified, all policy outcomes matched their evidence and all twenty browser contexts closed. The runs used Python 3.14.2, Node 24.14.0, Playwright Core 1.65.0 and Chrome 158.0.8127.37.

## Reproduce the reports

Create a fresh external course checkout and copy the course adapter into it using the [course setup instructions](EXTERNAL_APP.md#reproduce-the-comparison). From Percept, run the new registration and rebuild its report.

```powershell
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-placement --controls --output "$lab/checklist"
python -m percept.suite replay "$lab/checklist/matrix.json" --adapter $adapter --output "$lab/checklist-rebuilt"
python -m unittest discover -s tests -p test_task_evidence.py -v
```

The tests include a same-label click on another control, a forged recipient, a mismatched receipt and a moving control. The recorded browser negative used a disposable copy of the course worker. Immediately before its call to `runPolicy`, it cloned the ordinary Clear button, gave the clone the ID `decoyClear`, fixed it at (20, 20) with a z-index of 10000, and inserted it before the original. Its click handler recorded the native recipient and changed only the clone’s label. The full coverage policy then selected the duplicate. The original native-handler probe ran before installing the clone.

For the form, copy its files into the external checkout and run from there. Continue in the PowerShell session with the `$course` and `$lab` absolute paths above.

```powershell
$env:PYTHONPATH = (Get-Location).Path
$form = New-Item -ItemType Directory -Path (Join-Path $course 'form_correction')
Copy-Item examples/form_correction/*.py,examples/form_correction/*.cjs,examples/form_correction/*.html $form
Push-Location $course
python -m form_correction.compare run --decklab C:/Projects/DeckLab --output "$lab/form"
python -m form_correction.compare replay "$lab/form" --output "$lab/form-rebuilt"
Pop-Location
```

The new checklist report and its rebuild matched the historical report byte for byte. The new evaluator also reproduced every milestone in the eight original saved episodes. After moving and renaming the standalone HTML, offline Chrome resolved all 308 links at widths of 390 and 1280 CSS pixels. All 16 cited steps, 94 projected steps and 32 milestone annotations matched the source episodes. Evidence is in `artifacts/m38-course-validation/fresh-02`, with the duplicate-control check in `decoy-assertions.json` under the same validation root.

The form report rebuilt byte for byte with its new citations. At the same two widths, all 620 links in the moved report resolved and all 40 findings cited the expected view, action and receipt across 35 distinct steps. Each offline report requested only its own HTML file. The measured form is in `artifacts/m38-form-release`, and its moved copy is under `artifacts/m38-form-verification/standalone`. The earlier form evidence still rebuilt to its original HTML. [Original form comparison](FORM_CORRECTION.md)
