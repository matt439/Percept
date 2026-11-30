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

Keep the registration, catalog and fixture launcher together in the application's checkout. Pass the registration file explicitly to load its Python code. DeckLab and AuraDream also have built-in registrations selected with `--app`. The example registration compares two placements of the clear button in a practice checklist. [Worked registration](../examples/manual_course/registration.py) · [Adapter API](../percept/suite_adapters.py)

```python
from percept.suite_adapters import ApplicationAdapter
from .catalog import SCENARIOS
from .launcher import PIN

ADAPTER = ApplicationAdapter(
    id="my-app", title="My application", pin=PIN, evidence_dir="percept-qualification",
    scenarios=SCENARIOS, primary=("clear-placement",), launcher="launcher.py",
    conformance_task="clear-checklist",
    fixture_files=("worker.cjs",), policy_files=("policy.py",),
    evaluator_files=("catalog.py", "worker.cjs"), accepts_playwright=True,
)
```

Give the registration a unique application ID and a full lowercase Git commit for the fixture's source. Use relative imports for modules beside the registration. List the files that influence each measurement role, including imported helpers. Patterns are relative to the registration directory. A pattern beginning with `percept/` names a shared Percept dependency. The runner also fingerprints the registration and launcher. Saved inputs use relative names so a clean copy in another directory can reproduce the run.

The launcher receives `--source`, `--revision`, `--task`, `--layout`, `--rendering`, `--policy`, `--scan-strategy`, `--fixture-python` and `--output`. It runs with Percept and the launcher's sibling modules importable. Archive the pinned application source, set up disposable state, run the ordinary browser input path and write the evidence described below. A qualified fixture exits zero even if its policy misses. For the deliberately omitted treatment, honor `--broken-fixture`, record the stationary control and exit one. Declare support for optional Playwright and look-limit flags on the descriptor when the launcher implements them.

Select the registration with `--adapter PATH` for suite listing, preview, execution, replay and conformance. Supply the app checkout with `--source CHECKOUT` when starting a fixture. The course example includes the commands from a fresh clone through opening the moved report. [Reproduce the external comparison](EXTERNAL_APP.md#reproduce-the-comparison)

The conformance run selects the registered task's full structured profile and baseline layout, calling the launcher with `--conformance`. Run the shared five-action probe against the ordinary adapter and record its dispatches. A second run adds `--interrupt-after-ready`. Interrupt once the browser and temporary fixture are live, clean them up through the ordinary disposal path, and exit 130. Record the pin and cleanup in `run.json`, plus `interruption.before` and `interruption.after` maps of observed resource liveness. Include `browser`, `temporary_data` and each other owned resource. Conformance checks that every resource was present before interruption and gone afterward.

### Compare two controls for the same action

Declare the decision rule on the main `Scenario`. Use `route_priority="recovery"` when every required search must recover, or `route_priority="recovery-then-looks"` when the number of paid looks to the first reading breaks a tie. Give its native repeat and intentionally omitted second control the same `control_for` value as the main scenario ID. `suite preview --scenario <id> --controls` lists the selected design and its controls. The suite saves these declarations with the frozen plan. [DeckLab catalog](../percept/decklab_tasks.py) · [AuraDream catalog](../percept/auradream_tasks.py)

The app supplies a private `fixture_evidence` check. From the same starting state, exercise each installed button separately with a real coordinate click. Record its bounds in viewport CSS pixels, which button actually received the event, whether the expected state returned, and whether cleanup succeeded. Also record the click that restored state in the policy episode. A trusted probe has its own episode and cannot stand in for this click.

In the task's evidence function, call `recovery_route_steps(trace, proof, labels=..., after=..., restored=...)`. `proof["boxes"]` maps `native`, and `secondary` when installed, to their measured bounds. `proof["activation"]` is either `None` or the actual route, dispatched click ordinal (`pointer_index`) and requested `x` and `y`. Pass the independently measured policy-episode restoration as `restored`. Pass the step that exposed recovery as `after`, zero if the fixture starts there, or `None` if the policy never reaches it. The helper returns the per-route citations, the first reading of either control, and the witnessed activation. Include the citations under `routes` in the normal task-evidence result. Steps and look counts use the same numbering as the suite replay. [Evidence helper and both worked calls](../percept/route_evidence.py)

Supply the trusted registration to the offline decision command as well as to the suite. For example, `python -m percept.route_choice artifacts/my-run/matrix.json --adapter path/to/registration.py --output artifacts/my-decision` rebuilds the decisions and replay from the app's own checks. [Built-in comparison commands](RECOVERY_ROUTES.md#reproduce-the-comparisons)

Regenerating the viewer from raw external evidence requires the matching trusted registration. Opening the finished `index.html` works from a moved directory with the application closed.

For each task, specify the starting state, policy-facing goal, placements, action types, supported conditions and independent completion checks. The task's `evidence(trace, evaluation, summary)` function returns milestones and their one-based trace steps, whether the policy reached the changed screen, and when it first acquired the target. Set `treatment_at_start=True` if the placement is already different in the policy's first view. The runner then matches the measured scene before treatment and the initial fixation and budgets. A scenario picks one candidate from the task's layouts. Include it in the app's `SCENARIOS` catalog to make it available to `list`, `preview` and `run`. [Task and scenario types](../percept/suite_types.py) · [Worked AuraDream tasks](../percept/auradream_tasks.py)

### Choose among layouts across tasks

Use a separate scenario to compare each alternative against the same baseline. For the course checklist, one pair moves Clear into the left margin and the other enlarges it beside the tally. Both start with the original 11-pixel button and the same two ticks. Repeat those pairs for each task the design must support.

A `ChoiceTask` names the scenarios, required rendering/profile/search conditions and the milestone that establishes the outcome alongside independent completion. Register a `DesignChoice` in `ApplicationAdapter.choices` to name the tasks to show and which ones must pass. The course declares two choices over the same evidence. One requires reset and shows the single-item edit alongside it. The other requires both. [Course declarations](../examples/manual_course/choices.py)

Run `python -m percept.suite list --adapter PATH` to see the choice IDs and their scenario flags. Use those flags in `suite preview` and `suite run`. Then pass the saved matrix, the same registration and `--choice ID` to `python -m percept.candidate_choice`. Open the resulting `index.html` and keep the replay subdirectories with it when moving the brief.

## Read the evidence

For a task that changes state through a labelled control, use `control_path` to connect the first projected reading to the admitted click on that control. The app supplies the actual recipient and verifies what changed in the page or storage. The checklist and form examples cover a same-label click on the wrong button and a Save that preserved both field values after reload. [Public interface and worked examples](EXTERNAL_CITATIONS.md)

A task can supply `fixture_evidence(summary, episode_directory)` to recheck its private measurements during qualification and replay. For Commander correction, this verifies the focused-edit scene, the cue geometry and the correct-card, wrong-card and unchanged-query controls. Its separate task evaluator checks what happened in the policy's own episode. [Worked fixture checks](../percept/commander_correction_checks.py)

The default treatment check measures how far the target moved. For a change such as enlarging a label at a fixed anchor, supply `treatment_check(summary)` on the task. It returns two booleans indicating whether the measurements establish the requested change and whether they establish a deliberate omission. The course adapter checks the actual font size, button bounds and anchor against its saved captures, then verifies checklist completion separately. [Checklist typography check](../examples/manual_course/button_size.py)

The matrix checks that both fixtures started under matched conditions and that the intended placement occurred. Inspect fixture qualification before interpreting the policy verdict. An unchanged placement in the deliberately broken DeckLab control fails qualification even when its policy completes. If either policy missed the target, the paired difference in looks to first reading is unknown. [Authoring controls](VALIDATION.md#authoring-a-comparison)

Each episode writes `run.json` for the source pin and cleanup. Inside the adapter's evidence directory, `suite-start.json` records the measured starting scene, `summary.json` records placement, rendering and evaluation, and `policy-trace.json` records projected views, actions and receipts. With these files in their original relative positions, rebuild the portable viewer with `python -m percept.suite replay artifacts\auradream-gallery\matrix.json --output artifacts\auradream-replay`.

## Check adapter conformance

Run the conformance policy against the real fixtures using the same checkout paths as above.

```powershell
python -m percept.conformance --app decklab --source $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\decklab-conformance
python -m percept.conformance --app auradream --source $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\auradream-conformance
```

Read `conformance.json` for the results and the path to the projected trace. It checks an old view, an old ref in a current view, a dispatched wheel input with no visible effect and a premature completion claim. The AuraDream run also interrupts a live fixture and checks that its browser, worker, server, listener and temporary directory are gone. [Conformance checks](../percept/conformance.py)
