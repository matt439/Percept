# Using Percept to choose layouts

Percept helps a solo developer decide which layout to try in their own application. Give it two placements for the same control and a task with a verifiable outcome. The report should show which search strategies recovered, where the others got stuck, and what change is worth trying. The first decision is where to place Undo after applying a temporary DeckLab draft.

Two design questions matter here. Is Undo discoverable in the default layout? What happens when someone enlarges the text and the page has to make room for it? Report the two rendered settings separately. Within each one, run the same searches across both placements. The reference and narrow-field profiles describe how much information each policy receives. A result can support a design choice under those conditions. How often people would succeed remains unknown.

## 1. Explain the existing Undo comparison

Build a local report from the saved matrices, projected traces and independent evaluations. For each layout pair, check that the fixture qualified, the starting state, policy and budgets matched, inputs stayed stable and the intended displacement occurred. Show whether the policy applied the draft, when it first read the recovery control after Apply, and whether Undo restored the editor. Link to the supporting events. Leave the difference in looks to first reading unset if either run missed the target. Include a small sanitized example or instructions to regenerate the inputs on a clean checkout.

The existing runs give the report two acceptance cases.

- In both constrained profiles, searching outward from the previous action recovered only with native Undo. Searching from the top of the page recovered only with raised Undo. The full structured control recovered on both. The report should explain the trade-off and leave the placement open. [Deterministic comparison](VALIDATION.md#undo-scan-strategy-comparison)
- The local LLM used all 40 admitted looks at its starting point on each layout. It never applied the draft. The report should show that the model had no opportunity to encounter the changed placement. Its saved traces suffice. [LLM comparison](VALIDATION.md#observation-only-llm-undo-experiment)

Check three ways the report could mislead. Identical layouts should qualify with zero displacement and equal deterministic outcomes. A missing treatment check in a constrained pair should make that pair inconclusive even if the full control passed. An unrelated piece of text that says “Undo” must not count as reading the recovery control. The current matrix uses the full pair for its aggregate comparability check, and the browser detector matches the word “Undo”. [Matrix](../percept/matrix.py) · [Target matching](../percept/browser_policy.py)

## 2. Use it for one new design decision

Pick one new placement before looking at its scores. For example, try Undo beside the newly added Marwyn row so someone checking what changed can find recovery there. Compare it with native Undo in the pinned, disposable DeckLab fixture. Keep the label, behavior, two deterministic searches and budgets fixed.

Run each pair at the default rendering and at one documented enlarged-text setting. Verify in the browser what actually grew, wrapped, moved or became clipped. The existing narrow-field profile and fixed mobile viewport provide no measurement of text enlargement. If the enlarged setting fails to take effect, mark it untested. Give each rendering its own result.

**Finish line.** For each rendering, favor a placement when it adds a verified recovery for at least one tested strategy/profile pair and loses none, with all required pairs qualified and reaching Apply. If the searches favor different placements, show which search each placement helps. If the outcomes match, say that the comparison gives no reason to move Undo. Record the choice or trade-off and the trace that explains it. A reproducible report and one worked design decision complete the first version, including when the owner keeps the current layout.

After that, add a task when there is another concrete design choice to make. The [CSV guidance workflow](VALIDATION.md#second-workflow-empty-collection-csv-guidance) is available if the placement of import help comes up. All planned work can be done locally with the existing deterministic policies. The [original participant pilot outline](VALIDATION.md#deferred-human-validation-pilot) is retained for reference.
