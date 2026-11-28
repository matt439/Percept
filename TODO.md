# TODO: open work

Start at **NOW**, then read the linked document for scope and acceptance checks. Record results in the document that owns the work and update this index when the item's status changes.

## NOW

- **Explain the existing Undo comparison.** Build the offline report from the recorded deterministic and LLM runs. It must reproduce the scan-order reversal and distinguish a search that missed Undo from a policy that never applied the draft. [Scope and acceptance checks](docs/ROADMAP.md#1-explain-the-existing-undo-comparison)

## Next

- **Compare one new Undo placement.** Use the report to compare a candidate with native Undo at the default rendering and with enlarged text. Record which design to try or why the current placement is worth keeping. [Scope and finish line](docs/ROADMAP.md#2-use-it-for-one-new-design-decision)

## Completed

- **Commander discovery and search.** Both fixtures qualified, and the deterministic policy passed from an empty editor through search, draft application and Undo in the full structured and foveated reference conditions. [Validation evidence](docs/VALIDATION.md#commander-discovery-from-an-empty-editor)
- **LLM policy.** Both Undo fixtures qualified. The local model exhausted the look budget on both layouts before applying the draft. [Validation evidence](docs/VALIDATION.md#observation-only-llm-undo-experiment)

Further experiment ideas are in [Blue Sky](docs/BLUE_SKY.md).
