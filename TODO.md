# TODO: open work

Start at **NOW**, then read the linked document for scope and acceptance checks. Record results in the document that owns the work and update this index when the item's status changes.

## NOW

- **Explain the existing Undo comparison.** Build an offline report that generates the first design brief from the saved runs. Lead with what to do about Undo, explain which search gains and which loses recovery, and show why the LLM runs provide no placement evidence. [Recommendation requirements](docs/ROADMAP.md#what-a-design-recommendation-must-explain) · [Acceptance checks](docs/ROADMAP.md#1-explain-the-existing-undo-comparison)

## Next

- **Compare one new Undo placement.** Use the report to compare a candidate with native Undo at the default rendering and with enlarged text. Record which design to try or why the current placement is worth keeping. [First release acceptance](docs/ROADMAP.md#2-use-it-for-one-new-design-decision)

## Long-term milestones

- **Offline replay viewer.** Open the step cited in a recommendation and inspect what each policy could see and do. [Replay acceptance](docs/ROADMAP.md#3-replay-and-explain-a-result)
- **Perception and navigation benchmark.** Qualify rendered text, reading limits, visible keyboard focus and policy responses to interruptions against known layout changes. [Benchmark and controls](docs/ROADMAP.md#4-build-the-perception-and-navigation-benchmark)
- **Experiment authoring and DeckLab suite.** Run paired tasks for recovery, guidance and search through the same matrix and report. [Workflows and evidence](docs/ROADMAP.md#5-author-a-suite-of-experiments)
- **Second application.** Qualify two tasks in a different local application and use the port to establish a reusable adapter interface. [Portability acceptance](docs/ROADMAP.md#6-support-a-second-application)
- **Regression history.** Compare pinned revisions, locate a lost milestone and verify its return after a fix. [Mature release acceptance](docs/ROADMAP.md#7-track-design-regressions)

## Completed

- **Commander discovery and search.** Both fixtures qualified, and the deterministic policy passed from an empty editor through search, draft application and Undo in the full structured and foveated reference conditions. [Validation evidence](docs/VALIDATION.md#commander-discovery-from-an-empty-editor)
- **LLM policy.** Both Undo fixtures qualified. The local model exhausted the look budget on both layouts before applying the draft. [Validation evidence](docs/VALIDATION.md#observation-only-llm-undo-experiment)

Further experiment ideas are in [Blue Sky](docs/BLUE_SKY.md).
