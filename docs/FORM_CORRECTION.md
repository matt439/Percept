# Where should a form explain an invalid entry?

Placing the correction beside the invalid field reduced the reference search from **19 to 9 paid looks** to read the complete message. The same reduction held when the other field was invalid. The search still spent all 40 looks before it could associate the named label with a clickable textbox and edit it. Neither placement preserved and saved the valid edit across all four required paths. Under full structured viewing, both placements completed both assignments.

## What changed

The [stock-location form](../examples/form_correction/form.html) has two labelled fields and an ordinary Save button. Its stored location starts at Bay `B1`, Zone `Z1`. Each fixture opens with an unsaved valid change in one field and an invalid change in the other. The policy must submit once, read the correction, replace the invalid field and save both values. The evaluator reloads the page to check which pair survived.

| Field assignment | Starting Bay / Zone | Correction after Save | Required pair after reload |
| --- | --- | --- | --- |
| Initial case | B / Z9 | Bay needs B2 | B2 / Z9 |
| Held-back case | B3 / Z | Zone needs Z4 | B3 / Z4 |

The viewport measured 480 × 500 CSS pixels. One layout places the message 8 pixels above the form, at (41, 185.5). The other places it 8 pixels to the right of the invalid field, at (225, 228.5) for Bay or (225, 278.5) for Zone. The browser measured the same message width and height within each pair. The form, field labels, textboxes and button kept their positions. Validation ran only on submit, and focus stayed on Save after rejection.

## Results and projected evidence

| Policy and invalid field | Message above | Message beside |
| --- | --- | --- |
| Reference, Bay | Read at step 21 after 19 looks | Read at step 11 after 9 looks |
| Reference, Zone | Read at step 21 after 19 looks | Read at step 11 after 9 looks |
| Full structured, Bay | Read at step 2, typed B2 at step 4, saved B2 / Z9 at step 5 | Same steps and values |
| Full structured, Zone | Read at step 2, typed Z4 at step 4, saved B3 / Z4 at step 5 | Same steps and values |

Every reference run clicked Save at step 2. After the correction was read, none produced a field click or an input event. At step 42 each stopped with the draft unsaved. Reload recovered the original B1 / Z1. A developer who needs the correction text to be discovered earlier has evidence for the beside-field placement on this task. A requirement to finish the edit remains open for the reference policy.

The wrong-field probe deliberately put `B2` into Zone while Bay still held `B`. Save rejected that second submission at step 5. The false-stop probe claimed completion at step 2 immediately after a rejected Save. Both probes failed the independent task check and reloaded B1 / Z1. Each policy episode also had a separate fresh qualification context. Its ordinary correction and save proved that both placements could persist the correct pair. All ten qualification contexts and all ten policy contexts closed.

## Reproduce the comparison

Use Python with the repository dependencies, Node, Chrome and the pinned Playwright Core installation in DeckLab. The checkout supplies the browser driver. Each form opens on an intercepted local origin inside its own offline browser context.

```powershell
python -m examples.form_correction.compare preview
python -m examples.form_correction.compare run --decklab C:/Projects/DeckLab --output artifacts/form-comparison
python -m examples.form_correction.compare replay artifacts/form-comparison --output artifacts/form-rebuilt
```

Open `index.html` in either output directory. The decision links each condition to its projected correction, edit, save or final step. Each step shows the view, action and receipt. The browser geometry, native event log and storage witnesses stay in `form-correction/private-witness.json`. Rebuilding the official report from those witnesses and `projected-traces.json` reproduced the HTML byte for byte.

To exercise the same example from another directory, copy the `.html`, `.cjs` and `.py` files in [examples/form_correction](../examples/form_correction) into a directory named `form_correction` under the other project. Add the Percept checkout to `PYTHONPATH` for that shell. From the other project run `python -m form_correction.compare run` with the same arguments and a fresh output directory.

The measured external copy ran with Python 3.14.2, Node 24.14.0, Playwright Core 1.65.0 and Chrome 158.0.8127.37. The result is `artifacts/m37-form-final-02/index.html`. A moved copy opened offline at 390 and 1280 CSS pixels. All 615 internal links resolved, including the 34 distinct steps cited by the findings.
