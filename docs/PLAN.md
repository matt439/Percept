# Percept v0.1 plan

When an agent has to look around to acquire information, does a change in layout affect what it finds and whether it completes the task? Percept tests this with structured observations, an explicit `look` action, and an independent task evaluator.

The engineering milestones use automated fixture and policy checks. The human pilot is deferred until time and willing participants are available. [Current milestone](../TODO.md#now) · [Completed runs](VALIDATION.md) · [Pilot protocol](VALIDATION.md#deferred-human-validation-pilot)

## 1. Prove the look and action loop

Build a small synthetic scene with two layouts. The task is to apply a temporary change, read the resulting status, and undo the change. In one layout, place **Undo** near the status. In the other, move it farther away. Keep the task, labels, and behavior identical.

The harness holds the full scene privately. The policy receives readable text from its current inspection and coarse, unlabeled cues from permitted peripheral regions. It can look anywhere in the viewport, click at a coordinate, and report its answer. The evaluator uses private state to verify that the change was applied and undone and that the answer was correct.

Use one deterministic, observation-driven policy across a foveated reference and a restricted-field profile. Keep the reading rules, starting gaze, viewport, budgets, and memory policy fixed. Start with CSS-pixel geometry and treat the field settings as engineering parameters.

### Acceptance checks

- A deliberate look can reveal text. Passive refreshes reveal no new text.
- Hidden labels stay out of policy observations and action receipts.
- Stale actions are rejected. A coordinate click uses the requested point.
- The evaluator catches a false completion claim.
- The same seed and configuration reproduce the same trace. Record looks before first reading the target, total looks, errors, and verified completion.

Before locking the message formats, inspect the contract bundle linked from the [prototype design](https://chatgpt.com/space/page_28033dfe689c81919fbd6ff20ced9416).

## 2. Run the first browser task in DeckLab

Start at the synthetic Marwyn Commander draft preview. The policy must report that the draft is incomplete with **98 slots open**, apply it locally, find **Undo**, and restore the original title and card lists. The evaluator checks those milestones and verifies that no deck was saved.

Pin the adapter to DeckLab commit `f2ec34a`. Reuse its disposable fixture and browser isolation through a dedicated screenshot-free entry point. Record structured evidence and cleanup on both success and failure. The existing editor suite captures screenshots on both paths. [DeckLab UI review harness](https://github.com/matt439/DeckLab/tree/f2ec34ac8abacb2693c0648092ccda2ca86f4d6f/decklab/ui_review)

## 3. Evaluate the layout comparison

Once the browser task is reliable, compare two layouts with the same policy and settings. Include a full structured view as an engineering control. Review whether extra looks arise from the layout, a policy choice, or a fixture or extraction failure.

Report look counts as measurements of the policy under the configured profile and budget.

## 4. Add Commander discovery and search

1. Build the experiment-only [synthetic inventory](../contracts/README.md#proposed-decklab-scenario) with one available Marwyn and one available Llanowar Elves. Use it for candidate search, availability and draft responses. Keep the existing preview smoke fixture separate.
2. Start a deterministic policy in the empty deck editor. Let it find the search field and enter a query through bounded `type_text` on its current observed focus. Use the resulting projected views for candidate selection and draft discovery. Continue through preview, temporary apply and Undo.

### Commander discovery acceptance checks

- Case, surrounding whitespace and declared partial-name matches yield the expected candidates. Availability and the resulting draft agree with the inventory. Unmatched queries return an empty result.
- The broker accepts text entry only for the current observed focus and rejects stale or mismatched focus. Constrained profiles acquire newly rendered text through charged looks.
- In a fresh pinned fixture, the independent evaluator verifies that the policy selected Marwyn, read and reported **98 open slots**, applied the draft and restored the original editor. Record fixture qualification and the policy verdict separately. The fixture disposes cleanly with no persistent writes or screenshots.

## 5. Evaluate an observation-only LLM policy

After the deterministic Commander workflow qualifies, run an LLM policy on the existing native and raised Undo layouts with the same observation and action boundary. Keep its task, profile, starting conditions, model settings and budgets fixed within each pair. Use the [process boundary](../contracts/README.md#intended-process-boundary) and [paired experiment](VALIDATION.md#paired-browser-layout-experiment).

### LLM policy acceptance checks

- The policy receives the task, projected views, sanitized receipts and bounded context. The trusted broker validates every action, and the private evaluator checks the stop report against editor state and task evidence.
- Record the model and settings, first reading of Undo, total looks and verified recovery. Leave the paired difference in looks to first reading unset if either layout goes unread. Report fixture qualification separately from each policy outcome.
