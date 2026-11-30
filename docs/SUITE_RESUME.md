# Finish an interrupted comparison

A suite saves its selected conditions in `frozen-inputs.json` before starting the first fixture. To finish it, give `resume` the earlier output directory, the same registration and launcher options, and a fresh output directory. The saved plan supplies the scenarios, layouts, profiles, searches, rendering, revision and look allowance. For a built-in app, the saved plan also supplies its application ID.

Use the [external course checkout instructions](EXTERNAL_APP.md#reproduce-the-comparison) to set `$course`, `$adapter` and `$pw`. In PowerShell, run the ordinary comparison and interrupt it with Ctrl+C. Then continue it in a sibling directory.

```powershell
python -m percept.suite run --adapter $adapter --source $course --playwright $pw --scenario clear-placement --output artifacts/course-first
python -m percept.suite resume artifacts/course-first --adapter $adapter --source $course --playwright $pw --output artifacts/course-finished
```

Open `artifacts/course-finished/replay/index.html` for the layout decision and cited steps. The new directory has a complete matrix and a local copy of every episode, so the ordinary `suite replay` command can rebuild the report there. Its `resume.json` lists each pair, the reason for reuse or remeasurement, the previous suite directory and the original location of each reused episode. A second interruption can be resumed from this new directory.

## What qualifies for reuse

The runner writes a completion record after a fixture exits and its files are present. The record binds the episode directory, process return code and file digests to the frozen plan. Resume copies both sides of a pair into temporary storage, compares their bytes with the records and evaluates the copies through the same fixture, policy, treatment and matched-pair checks as a new run. A deliberate authoring control must meet its declared expectation. Either layout can have a verified policy miss. A missing or damaged side sends both sides back through fresh fixtures.

The frozen application revision, registered implementation, launcher selections, toolchain and budget must match before resume creates an output directory. If an installed browser, Playwright or fixture dependency changes in place, differing measured runtimes across reused and fresh pairs make the comparison inconclusive. With concurrent jobs, an interrupt cancels queued fixtures and waits for the active workers to finish. The earlier directory is only read. Suites from a harness that predates the completion records retain their original replay workflow and require a fresh run to establish resumable evidence.

## Measured interruptions and controls

The qualification used two matched pairs from the external course checkout at `f3a27cd30a21f58de714ec40223c8ff621eebfef`. It ran with Python 3.14.2, Node 24.14.0, Playwright Core 1.65.0 and Chrome 158.0.8127.37. An instrumented child ran the ordinary suite command and exited with status 130 just before the next fixture launch, after the previous fixture had already disposed its browser.

| Previous suite | Full structured pair | Reference pair | Fresh fixture launches |
| --- | --- | --- | ---: |
| Interrupted after the first baseline | Reran both sides | Ran both sides | 4 |
| Interrupted after the first complete pair | Reused both sides | Ran both sides | 2 |
| Complete, with one byte-level change to the full candidate trace | Reran both sides | Reused both sides | 2 |
| Requested a different revision or one-look allowance | Request rejected | Request rejected | 0 |

All three finished reports matched the uninterrupted HTML byte for byte, including its decisions, projected views and citations. The full structured policy cleared both layouts at step 1. The reference policy spent 40 looks and left both ticks in place on each layout. For the three resumptions, the qualification compared all 6, 11 and 23 files respectively in their input directories before and after execution. The corruption control added whitespace to a valid JSON trace. Both rejected input changes left the 11-file partial suite intact.

Reproduce the uninterrupted run, both interruptions and the controls with a fresh output directory.

```powershell
python -m percept.suite_resume_demo --adapter $adapter --source $course --playwright $pw --output artifacts/course-resume-check
```

The command writes the results to `qualification.json`, the actual launch counts to logs, and the clean and resumed replays to their respective subdirectories. The recorded run is under `artifacts/m40-resume-02/qualification`.
