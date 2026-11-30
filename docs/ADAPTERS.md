# Compare layouts in another application

An application adapter lets Percept run the same task against two placements in a real interface. The app owns the fixture, browser input and success checks. Percept owns the policy's view, action and reading budgets, matched comparisons and offline replay.

## Try a worked comparison

Use a local Git checkout containing the pinned source for each app, Node and a Chromium browser. DeckLab supplies its review dependencies and fixture Python environment. AuraDream supplies its fake server and Python 3.13 development environment. On a fresh AuraDream checkout, install those dependencies with `uv sync --frozen --group dev` from its root. The example below reuses DeckLab's installed `playwright-core@1.65.0`. A separate installation of the same version also works. The Percept interpreter uses `psutil==7.2.2` to track fixture processes through cleanup.

From the Percept repository root, select an application, scenario and profile. Each side of a pair gets a fresh fixture. Choose a new output directory for every run.

```powershell
python -m pip install psutil==7.2.2
$deck = 'C:\Projects\DeckLab'
$aura = 'C:\Projects\AuraDream'
$pw = Join-Path $deck 'decklab\ui_review\node_modules\playwright-core'
python -m percept.suite run --app decklab --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --scenario csv-guidance --profile reference --rendering default --output artifacts\decklab-csv
python -m percept.suite preview --app auradream --scenario gallery-restore --profile full --rendering default
python -m percept.suite run --app auradream --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --scenario gallery-restore --profile full --rendering default --output artifacts\auradream-gallery
```

Open `replay/index.html` under the run's output directory. The brief links to the policy's projected observations, actions and receipts. Each launcher archives tracked files at the pinned commit. AuraDream serves its real interface on a new loopback port with a fake backend and a temporary gallery. It disposes the server, browser and scratch directory when the run ends. [DeckLab fixture prerequisites](VALIDATION.md#pinned-decklab-browser-qualification) · [AuraDream launcher](../percept/auradream.py)

## Author a task

Start with a decision that the application can check independently. In AuraDream the lightbox opens on a planted binned image. Compare the native and alternate placements of **Restore**. To establish the first reading, the evidence function checks the target word in the projected view and counts charged looks up to that step. To establish recovery, it matches the accepted point click to the fixture's record of the image returning to the gallery. An early completion claim can therefore fail evaluation. [Gallery task and evidence](../percept/auradream_tasks.py)

In the full structured example above, open **Step 1** on either side. The policy read Restore immediately and clicked the button at its observed position. The evaluator verified the same image returned to the gallery in each fixture. To see how explicit looks affect discovery, run the same command with `--profile reference` and a fresh output directory.

| Application responsibility | What to measure |
| --- | --- |
| Reset | Start at a pinned application revision with known synthetic records in disposable storage. Record the initial state and capture the scene before applying the placement. |
| Capture | On the trusted side, measure control bounds and rendered words in viewport CSS pixels. Percept projects those measurements through the selected profile. |
| Input | Apply an admitted action to the browser at the requested point. Report whether the scene changed. Keep the browser handle, selectors and private state inside the adapter. |
| Placement and rendering | Measure the original control before and after the change, plus the font and viewport used. AuraDream's alternate Restore and Undo controls must move to the declared anchor, 16% of the measured viewport width from the left and 18% of its height from the top. Their size must be preserved, their whole box must fit on screen and their centre must receive pointer input. [Placement check](../percept/auradream_capture.cjs) |
| Evaluation | Read application state to check the intended transition. Tie each claim about what the policy saw or did to the corresponding projected step. |
| Disposal | Close the browser and fixture, remove temporary data and record cleanup. Exercise this path after interruption as well as ordinary completion. |

A constrained policy acquires new text through a charged `look`. A passive refresh may retain eligible words already acquired. The full structured control can acquire words immediately within its projection limits. Policies act on the current view's references and CSS-pixel coordinates. A click on a stale view, a rejected action and an admitted click with no visible effect have distinct receipts. [Episode implementation](../percept/core.py) · [Observation and action contracts](../contracts/README.md)

## Connect the app to the suite

The AuraDream registration below connects the launcher and task catalog to the shared runner. For another app, add its ID to `APPLICATIONS` and return its descriptor from `get_adapter`. The runner calls `python -m percept.<id>` with that app's checkout, task, layout, rendering, profile, strategy and output directory. The file lists let regression history detect changes in how a fixture was run or scored. [Adapter registry](../percept/suite_adapters.py)

```python
from percept import auradream, auradream_tasks
from percept.suite_adapters import ApplicationAdapter

adapter = ApplicationAdapter(
    id="auradream", title="AuraDream", pin=auradream.PIN,
    evidence_dir=auradream.SUITE, scenarios=auradream_tasks.SCENARIOS,
    primary=auradream_tasks.PRIMARY_SCENARIOS,
    fixture_files=("auradream.py", "auradream_server.py", "auradream*.cjs"),
    policy_files=("auradream_policy.py", "auradream_tasks.py", "browser_policy.py"),
    evaluator_files=("auradream*.cjs", "auradream_tasks.py", "auradream_policy.py",
                     "auradream_selection_evidence.py", "auradream_selection_fixture.py", "auradream_viewport.py"),
    accepts_revisions=True, accepts_look_limit=True, accepts_playwright=True,
)
```

For each task, specify the starting state, policy-facing goal, placements, action types, supported conditions and independent completion checks. The task's `evidence(trace, evaluation, summary)` function returns milestones and their one-based trace steps, whether the policy reached the changed screen, and when it first acquired the target. Set `treatment_at_start=True` if the placement is already different in the policy's first view. The runner then matches the measured scene before treatment and the initial fixation and budgets. A scenario picks one candidate from the task's layouts. Include it in the app's `SCENARIOS` catalog to make it available to `list`, `preview` and `run`. [Task and scenario types](../percept/suite_types.py) · [Worked AuraDream tasks](../percept/auradream_tasks.py)

## Read the evidence

A task can supply `fixture_evidence(summary, episode_directory)` to recheck its private measurements during qualification and replay. For Commander correction, this verifies the focused-edit scene, the cue geometry and the correct-card, wrong-card and unchanged-query controls. Its separate task evaluator checks what happened in the policy's own episode. [Worked fixture checks](../percept/commander_correction_checks.py)

The matrix checks that both fixtures started under matched conditions and that the intended placement occurred. Inspect fixture qualification before interpreting the policy verdict. An unchanged placement in the deliberately broken DeckLab control fails qualification even when its policy completes. If either policy missed the target, the paired difference in looks to first reading is unknown. [Authoring controls](VALIDATION.md#authoring-a-comparison)

Each episode writes `run.json` for the source pin and cleanup. Inside the adapter's evidence directory, `suite-start.json` records the measured starting scene, `summary.json` records placement, rendering and evaluation, and `policy-trace.json` records projected views, actions and receipts. With these files in their original relative positions, rebuild the portable viewer with `python -m percept.suite replay artifacts\auradream-gallery\matrix.json --output artifacts\auradream-replay`.

## Check adapter conformance

Run the conformance policy against the real fixtures using the same checkout paths as above.

```powershell
python -m percept.conformance --app decklab --source $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\decklab-conformance
python -m percept.conformance --app auradream --source $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\auradream-conformance
```

Read `conformance.json` for the results and the path to the projected trace. It checks an old view, an old ref in a current view, a dispatched wheel input with no visible effect and a premature completion claim. The AuraDream run also interrupts a live fixture and checks that its browser, worker, server, listener and temporary directory are gone. [Conformance checks](../percept/conformance.py)
