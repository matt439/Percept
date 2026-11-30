# Bring a comparison from Manual Transmission Course

The before-session checklist remembers its ticks across visits. This comparison asks where to place **Clear the ticks** when the checklist already contains two completed items. It uses the real checklist and its JavaScript from the course's pinned Git revision. Each policy gets a fresh browser context with synthetic ticks.

## Reproduce the comparison

Start in a Percept checkout with its [Python dependencies](../README.md#run-locally), Git, Node, Chrome and an installed Playwright Core package. The commands below use the copy of Playwright from DeckLab. Choose a fresh directory under `artifacts` and a local course checkout containing the full revision.

```powershell
$lab = Join-Path (Get-Location) 'artifacts/course-authoring'
New-Item -ItemType Directory -Path $lab -ErrorAction Stop | Out-Null
$course = Join-Path $lab 'course'
git clone --local --no-hardlinks C:/Projects/ManualTransmissionCourse $course
git -C $course checkout --detach f3a27cd30a21f58de714ec40223c8ff621eebfef
git -C $course status --short
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$package = New-Item -ItemType Directory -Path (Join-Path $course 'percept_adapter')
Copy-Item examples/manual_course/*.py, examples/manual_course/*.cjs $package
$adapter = Join-Path $course 'percept_adapter/registration.py'

python -m percept.suite list --adapter $adapter
python -m percept.suite preview --adapter $adapter --scenario clear-placement --controls
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-placement --controls --output "$lab/suite"
python -m percept.conformance --adapter $adapter --source $course --playwright $pw --output "$lab/conformance"
python -m percept.suite replay "$lab/suite/matrix.json" --adapter $adapter --output "$lab/rebuilt"
```

The registration is trusted Python selected explicitly at each command. Rebuilding the report checks the original episodes against the adapter. To read the finished report on another computer, copy `rebuilt/index.html` and open it directly in a browser. Its projected views, actions, receipts and milestone links are embedded in the file.

## Review the course stylesheet at a local revision

To check the ordinary course stylesheet across releases, keep the same adapter and select both source tasks. Supply the full lowercase commit ID from the local course checkout for each run. The launcher verifies the commit embedded in the Git archive and fingerprints the extracted runtime assets. The working tree can stay on another revision.

```powershell
$revision = git -C $course rev-parse HEAD
python -m percept.suite run --adapter $adapter --source $course --revision $revision --playwright $pw --scenario clear-source --scenario untick-source --output "$lab/source-review"
```

Each task runs two fresh copies of the archived page for both the full and reference policies. The worker measures Clear's computed font, button and word boxes before input and again after restoring the checklist. The adjacent Print button, root font, viewport and device scale track the rendering settings across revisions. Reset and single-item edit both check the visible and persisted checklist after reload. The original fixture-placement scenarios above still use the default course pin when the revision is omitted.

## What the course author supplied

| File | Course-specific work |
| --- | --- |
| [registration.py](../examples/manual_course/registration.py) | Declares the source pin, task, layouts, policies and controls. Checks saved geometry, tick states, target readings and accepted input against the reported milestones. |
| [launcher.py](../examples/manual_course/launcher.py) | Archives the checklist and its dependencies from the pinned Git tree. Owns the scratch directory, subprocesses, interruption and final cleanup record. |
| [worker.cjs](../examples/manual_course/worker.cjs) | Loads the real page in a disposable browser context, seeds the checklist, measures the placement, sends ordinary input and reads the course's resulting checkboxes, tally and saved state. |
| [policy.py](../examples/manual_course/policy.py) | Uses the shared coverage search with the label `Clear the ticks` and ties reading evidence to words from that button. The independent evaluator receives the policy's final claim. |

The app repository supplies the page, its original button handler, styles and fonts. Its checklist persists in browser storage, so the comparison requires no separate application server or database. The original placement scenario and its two controls remain available alongside the font-size and three-design comparisons.

To compare the original Clear, raised Clear and a 12-pixel Clear beside the tally, use the [three-design instructions](EXTERNAL_CHOICES.md). The [single-item edit](NEIGHBOURING_TASK.md) uses the same seeded checklist. Both decisions can be generated from one matrix. The [external evidence API](EXTERNAL_CITATIONS.md) shows how a registration ties each claimed state change to a projected reading and the actual recipient of the click.

## Measured comparison

**Moving Clear into the left margin gained no checklist resets.** At default text in a 960 × 720 CSS-pixel viewport, the button measured 163.41 × 38 CSS px. Its top left moved from (216, 411.27) to (24, 341). Both fixtures began at the bottom of the checklist with the shoes and radio entries ticked. A trusted probe first clicked the button, verified that the course cleared both entries in the page and in storage, then restored the original state for the policy.

| Required search | Clear beside the tally | Clear in the left margin |
| --- | --- | --- |
| Full structured | Read and clicked at step 1, zero paid looks. Tally and storage cleared. | Read and clicked at step 1, zero paid looks. Tally and storage cleared. |
| Foveated reference | Spent 40 looks and stopped at step 41. Both ticks remained. | Spent 40 looks and stopped at step 41. Both ticks remained. |

Both placements qualified. The label measured 11 CSS px in each position, below the reference profile's 12 CSS-pixel reading threshold. The reference pair has no first-reading difference. Inspect the two clicks at `#pair-1-baseline-1` and `#pair-1-candidate-1`, then the final reference observations at `#pair-2-baseline-41` and `#pair-2-candidate-41`. The measured brief is `artifacts/m21-course-release-01/suite-01/replay/index.html`.

The suite ran four pairs in eight fresh fixtures. The unchanged control repeated native geometry, projected actions and independent verdict. The omitted-treatment control kept the button at its native coordinates. The full policy still cleared the list, and the fixture correctly failed the requested displacement check. The before-and-after runner check found identical input hashes.

## Conformance and offline replay

The five conformance steps produced an admitted look, a stale-view click, a rejected old reference in a current view, a dispatched wheel input with no visible effect, and an admitted stop claiming completion. The evaluator found the original two ticks in the checkboxes and in storage and the tally still read `2 OF 13 TICKED`. A separate run interrupted the fixture after the seeded page opened. It exited 130. Both the launcher and an independent process observer found that its browser, worker and scratch directory had been disposed. The evidence is in `artifacts/m21-course-release-01/conformance-02/conformance.json`.

Qualification used a clean verification checkout of Percept, a clean checkout of course revision `f3a27cd30a21f58de714ec40223c8ff621eebfef`, Python 3.14.2, Node 24.14.0, Playwright Core 1.65.0 and Chrome 158.0.8127.37. The course checkout gained only its four adapter files. Its tracked files and the Percept verification checkout remained clean. Rebuilding the report from the saved matrix and episodes produced byte-identical HTML.

After fixture shutdown, a copy of the renamed HTML opened on its own in offline Chrome at 390 and 1280 CSS px. At each width all 308 internal links resolved, all 16 distinct cited steps opened, and the 94 displayed steps and 32 milestone annotations matched the eight source episodes. The browser requested only that file. The existing 38-pair DeckLab and four-pair AuraDream portability reports also rebuilt byte-for-byte through the shared replay command. Both built-in adapters passed fresh conformance runs, including disposal of the interrupted AuraDream fixture.
