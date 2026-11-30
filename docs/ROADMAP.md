# Percept long-term roadmap

**Percept's main job is to explain which design to choose and why.** A solo developer brings a decision about their application, states what needs to work and compares candidate layouts. The first thing they read should be a recommendation they can act on, with a route back to the evidence and a clear account of any trade-off. The first decision is where to place Undo after applying a temporary DeckLab draft.

Two design questions run through the roadmap. Can the task be completed in the default rendering? What changes when someone enlarges text, works in a narrower viewport or navigates by keyboard? Report each actual rendering and input method separately. A policy's aperture, reading allowance and choice of where to look are experimental settings. The evidence can show, for example, that a label wrapped below the fold, that a policy never acquired it, and that moving the label restored task completion. How often people would encounter the same difficulty remains unknown.

## What a design recommendation must explain

Before running a comparison, name the alternatives, the outcome that matters and the conditions the design needs to support. Use those priorities to answer three questions in the brief.

1. **What should I do?** Recommend a candidate when the verified outcomes support that choice. If the designs trade wins, describe which priority favors each. If a required comparison is missing, name the evidence needed to decide.
2. **Why?** Show what changed on screen, what the affected policy could read or do, and which task outcome changed. Link the decisive trace events, including evidence against the recommendation. Mark a proposed explanation as a hypothesis if the run only establishes the outcome.
3. **What would change the choice?** Identify the condition where the recommendation no longer holds or one design change worth comparing next. Keep default and enlarged-text findings visible when the two lead to different choices.

For example, if the goal is to improve recovery without losing a path that already works, the saved Undo runs support **keeping native Undo for now**. Raising it made recovery possible for the top-to-bottom search, but the search starting near Apply stopped finding it. A useful next experiment would place Undo beside the changed card row and check whether both searches recover. [Undo comparison](VALIDATION.md#undo-scan-strategy-comparison)

## Release sequence

| Milestone | What the developer gains |
| --- | --- |
| [1. Explain existing runs](#1-explain-the-existing-undo-comparison) | A trustworthy answer from traces already on disk. |
| [2. Make a layout decision](#2-use-it-for-one-new-design-decision) | A first complete comparison at default and enlarged text. |
| [3. Replay and explain a result](#3-replay-and-explain-a-result) | A local viewer that opens the decisive step cited in the recommendation. |
| [4. Build the perception and navigation benchmark](#4-build-the-perception-and-navigation-benchmark) | A way to check whether the choice still holds under other viewing and input conditions. |
| [5. Author a suite of experiments](#5-author-a-suite-of-experiments) | Reusable experiments for recovery, guidance and search in DeckLab. |
| [6. Support a second application](#6-support-a-second-application) | An adapter and authoring workflow proven outside DeckLab. |
| [7. Track design regressions](#7-track-design-regressions) | A local history that can identify a newly broken workflow and verify the fix. |

The [offline Undo brief](VALIDATION.md#offline-undo-design-brief), [row placement comparison](VALIDATION.md#undo-beside-the-changed-marwyn-row), and [replay viewer](VALIDATION.md#offline-undo-replay) cover the first three milestones. The first enlarged-text runs exposed a status-reading problem. The [perception and navigation benchmark](VALIDATION.md#perception-and-navigation-benchmark) measures reading, recovery and focus changes in controlled scenes. The [DeckLab experiment suite](VALIDATION.md#decklab-experiment-suite) applies paired comparisons to three workflows. The [AuraDream port and revision history](VALIDATION.md#portability-and-revision-history) show the same runner and viewer identifying a lost workflow and verifying its return.

## 1. Explain the existing Undo comparison

Build a local report from the saved matrices, projected traces and independent evaluations. For each layout pair, check that the fixture qualified, the starting state, policy and budgets matched, inputs stayed stable and the intended displacement occurred. Show whether the policy applied the draft, when it first read the recovery control after Apply, and whether Undo restored the editor. Link to the supporting events. Leave the difference in looks to first reading unset if either run missed the target. Include a small sanitized example or instructions to regenerate the inputs on a clean checkout.

The existing runs give the report two acceptance cases.

- In both constrained profiles, searching outward from the previous action recovered only with native Undo. Searching from the top of the page recovered only with raised Undo. The full structured control recovered on both. The brief must give conditional advice and show both outcomes. Swapping the display order of the two layouts must leave the advice intact. [Deterministic comparison](VALIDATION.md#undo-scan-strategy-comparison)
- The local LLM used all 40 admitted looks at its starting point on each layout. It never applied the draft. The report should show that the model had no opportunity to encounter the changed placement. Its saved traces suffice. [LLM comparison](VALIDATION.md#observation-only-llm-undo-experiment)

Check three ways the report could mislead. Identical layouts should qualify with zero displacement and equal deterministic outcomes. A missing treatment check in a constrained pair should make that pair inconclusive even if the full control passed. An unrelated piece of text that says “Undo” must not count as reading the recovery control. The current matrix uses the full pair for its aggregate comparability check, and the browser detector matches the word “Undo”. [Matrix](../percept/matrix.py) · [Target matching](../percept/browser_policy.py)

## 2. Use it for one new design decision

Pick one new placement before looking at its scores. For example, try Undo beside the newly added Marwyn row so someone checking what changed can find recovery there. Compare it with native Undo in the pinned, disposable DeckLab fixture. Keep the label, behavior, two deterministic searches and budgets fixed.

Run each pair at the default rendering and at one documented enlarged-text setting. Verify in the browser what actually grew, wrapped, moved or became clipped. The existing narrow-field profile and fixed mobile viewport provide no measurement of text enlargement. If the enlarged setting fails to take effect, mark it untested. Give each rendering its own result.

**First release.** For each rendering, favor a placement when it adds a verified recovery for at least one tested strategy/profile pair and loses none, with all required pairs qualified and reaching Apply. If the searches favor different placements, show which search each placement helps. If the outcomes match, say that the comparison gives no reason to move Undo. Record the choice or trade-off and the trace that explains it. Keeping the current layout is a valid design decision.

## 3. Replay and explain a result

Build a local side-by-side viewer for completed runs. Define a versioned evidence bundle containing the exact projected views, actions, sanitized receipts, condition settings and separately identified evaluator milestones. Read the existing Undo traces through a compatibility path. Keep raw captures and private selectors outside the portable replay.

Align the two timelines at a verified milestone such as Apply. Let the developer step through fixation, projected regions, acquired words, remaining budgets and actual action outcomes. Distinguish a policy that never acquired the control, one that read it and chose another action, and a click that had no effect. Show a missing event as unknown. Let the developer save a short finding that links back to the exact steps.

**Demonstration.** Open a sanitized bundle on a clean checkout without starting DeckLab or a model. Starting from the summary, locate the first differing Undo observation, show an unread target at budget exhaustion, and explain why the saved LLM pair ended before the treatment. Round-trip a saved finding to the same steps, including after the original working directory is moved.

## 4. Build the perception and navigation benchmark

Make it possible to investigate *why* discovery changes. Develop small browser scenes with known answers before applying each capability to a full workflow. Work through four connected problems.

- **Rendering.** Measure text enlargement, viewport reflow, clipped and wrapped words, and controls covered by a sticky element. Save the rendered geometry. A scene with a partially covered label should admit only the readable fragment under the supported visibility rules. Report uncertainty when the extractor cannot tell.
- **Information acquisition.** Exercise the matched short-reading, text-size-threshold and field-aperture presets in the runtime, one factor at a time. A constrained profile needs a charged look to read a changed label. The full structured control can acquire it immediately within its projection limits. Visually identical controls with different hidden semantics should offer the same visual cues even if a click has a different effect. [Contract presets](../contracts/README.md#matched-persona-presets)
- **Navigation.** Add bounded keyboard traversal and activation with observed focus. Cover a scrollable disclosure, focus moving out of view and focus returning after a dialog closes. Verify the browser received the intended key and that a passive focus change grants a constrained profile no new reading. Keep keyboard and pointer results individually inspectable.
- **Policy behaviour.** Compare the existing sweep strategies with a policy that follows newly observed cues and changes course after no progress. Vary starting fixation, task wording and interruption point independently. Keep policies on the same observation boundary and budgets. Preserve cases where a policy never reaches the layout change. A local model can enter the same comparison when it can reach the changed state in a control task.

**Demonstration.** Plant a clipped qualifier, an obscured recovery control and a focus-order detour in separate fixtures. Supply a matching unmodified case and a reversal for each. Freeze the policy and settings before opening a held-back variant. Publish which changes the harness detected, what it missed and whether restoring the original design restored the original outcome. These cases give the project a repeatable engineering benchmark on one machine.

**Delivered.** The local benchmark runs these three comparisons with observed pointer or keyboard input, independent browser measurements and a portable step-by-step report. The [qualification record](VALIDATION.md#perception-and-navigation-benchmark) includes the held-back result, matched acquisition profiles and interrupted searches.

## 5. Author a suite of experiments

Turn the three DeckLab workflows into reusable task definitions. Each specifies its starting state, policy-facing goal, layouts, renderings, permitted actions and private completion milestones. Separate task-specific checks from the common matrix and report. Give the developer a local command to list scenarios, preview the number of runs and select one comparison. Each episode still gets a fresh disposable fixture.

| Workflow | Design question to qualify | Evidence for success |
| --- | --- | --- |
| Undo recovery | Does placing recovery beside the changed content help after temporary Apply? | Recovery control acquired after Apply and original editor state restored. |
| Collection CSV guidance | Is import guidance easier to find at the point of entry or inside the disclosure? | Correct printing fields supported by observed words, template identified and fixture clean. |
| Commander discovery | Does changing the placement of the search entry help a policy starting in an empty editor? | Valid focused search, intended candidate selected, draft understood, applied and undone. |

The earlier [CSV matrix](VALIDATION.md#second-workflow-empty-collection-csv-guidance) and [Commander runs](VALIDATION.md#commander-discovery-from-an-empty-editor) supplied the native-layout baselines. Each workflow needs a controlled layout pair and its own treatment check. For new authoring, include an example of an unchanged control and a deliberately broken fixture so authors can recognize invalid evidence.

Use the suite to compare several candidate designs against a common baseline. For each candidate, show the conditions in which it adds a verified success, loses one, or leaves the outcome unchanged. When enlargement helps reading but moves a control out of view, link the competing effects to their traces and use a one-change follow-up to test the explanation. The saved decision should tell the developer what to try and which trade-off that choice carries.

**Demonstration.** Run and replay a qualified layout comparison for all three workflows. Add the last task through its definition, policy and fixture hooks with no task-specific edits to the shared matrix or viewer. A deliberately misplaced control must be measurable even when the policy misses it. A broken fixture must be reported separately from a failed policy.

**Delivered.** The shared suite qualified 36 design pairs across four placements and two renderings. Commander uses the same matrix and replay as Undo and CSV. The unchanged control reproduced its trace, and the omitted CSV placement failed qualification even though both policies completed. [Measurements and reproduction](VALIDATION.md#decklab-experiment-suite)

## 6. Support a second application

Port Percept to a second independently maintained web application that runs locally with synthetic data and uses different components. Pick the application when this milestone begins. Select two tasks that matter to that application, such as recovering an unsaved edit and correcting an invalid form submission. Each needs a reversible change, a visible cue and an independently verifiable outcome.

Use the port to establish the adapter boundary. The application supplies reset, capture, ordinary input, treatment checks, state evaluation and disposal. Percept supplies projection, policies, budgets, comparison and replay. Document a small adapter example and a conformance suite covering stale views, rejected and no-effect actions, false completion and cleanup after interruption.

**Demonstration.** A clean checkout runs a worked comparison on each application using the same runner and viewer. The second application's tasks recover their own state without DeckLab routes, vocabulary or selectors in the common code. Re-run the original DeckLab comparisons after the port and account for any change in results.

**Delivered.** AuraDream's gallery and saved-setup tasks qualified across four matched comparisons. All 36 DeckLab design pairs and the two authoring controls reproduced their outcomes after the port. [Adapter example](ADAPTERS.md) · [Results and measurements](VALIDATION.md#portability-and-revision-history)

## 7. Track design regressions

Let the developer save a baseline for a selected task and compare it with a later pinned revision. Record fixture and application revisions, evaluator and policy versions, rendering, budgets and toolchain alongside the results. The developer declares which input is expected to change. An unexplained change to the policy, evaluator or display conditions makes a layout verdict inconclusive.

Report gained or lost milestones per condition, link to the first supported divergence, and retain prior baselines when the developer deliberately accepts a new one. Start with a local command and a portable report. An optional CI invocation can produce the same report for a proposed change. Keep fixture failures, changed task outcomes and first-reading differences distinct.

**Mature release acceptance.** On the second application, run an unchanged revision twice with a deterministic policy, introduce a known layout regression, and revert it. The unchanged case should be stable. Give the resulting brief to the developer choosing between the revisions. From that brief alone they should be able to name the design to keep, which task and condition drove the choice, and what evidence would reverse it. The replay must open on the cited step and the rerun after the revert must show recovery. Repeat with a changed policy budget and verify the reporter explains the incompatible comparison. A solo developer can complete the whole sequence locally. The [original participant pilot outline](VALIDATION.md#deferred-human-validation-pilot) remains available if an opportunity arises.

**Delivered.** The history demonstration reproduced the original gallery runs, located the native Restore loss at step 1, verified its recovery after a Git revert, and identified a changed look budget as incompatible. [Pins, decision and reproduction](VALIDATION.md#a-lost-restore-milestone-across-revisions)
