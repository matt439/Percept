# Percept v0.1 plan

When an agent has to look around to acquire information, does a change in layout affect what it finds and whether it completes the task? Percept tests this with structured observations, an explicit `look` action, and an independent task evaluator.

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

Start at the synthetic Marwyn Commander draft preview. The policy must report that the draft is incomplete with **98 slots open**, apply it locally, find **Undo**, and restore the original title and card lists. The evaluator checks those milestones and verifies that no deck was saved. Once this path passes, add commander discovery and search using one synthetic inventory to drive search, availability, and draft responses.

Pin the adapter to DeckLab commit `f2ec34a`. Reuse its disposable fixture and browser isolation through a dedicated screenshot-free entry point. Record structured evidence and cleanup on both success and failure. The existing editor suite captures screenshots on both paths. [DeckLab UI review harness](https://github.com/matt439/DeckLab/tree/f2ec34ac8abacb2693c0648092ccda2ca86f4d6f/decklab/ui_review)

## 3. Evaluate the layout comparison

Once the browser task is reliable, compare two layouts with the same policy and settings. Include a full structured view as an engineering control. Review whether extra looks arise from the layout, a policy choice, or a fixture or extraction failure.

Add an LLM policy after the deterministic runs are reproducible. Use a later human pilot to test whether the same layout changes affect discovery, comprehension, and recovery. Report simulated look counts as prototype measurements.
