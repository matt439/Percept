# TODO: open work

Start at **NOW**, then read the linked document for scope and acceptance checks. Record results in the document that owns the work and update this index when the item's status changes.

## NOW

- **Qualify an obscured recovery control.** Use a small browser fixture with a visible recovery control, a sticky element covering it, and the cover removed. Hold the policy and settings fixed. Measure the coverage and check what the policy can read, whether the requested click reaches the control, and whether recovery returns when the cover is removed. [Benchmark acceptance](docs/ROADMAP.md#4-build-the-perception-and-navigation-benchmark)

## Long-term milestones

- **Perception and navigation benchmark.** Qualify rendered text, reading limits, visible keyboard focus and policy responses to interruptions against known layout changes. [Benchmark and controls](docs/ROADMAP.md#4-build-the-perception-and-navigation-benchmark)
- **Experiment authoring and DeckLab suite.** Run paired tasks for recovery, guidance and search through the same matrix and report. [Workflows and evidence](docs/ROADMAP.md#5-author-a-suite-of-experiments)
- **Second application.** Qualify two tasks in a different local application and use the port to establish a reusable adapter interface. [Portability acceptance](docs/ROADMAP.md#6-support-a-second-application)
- **Regression history.** Compare pinned revisions, locate a lost milestone and verify its return after a fix. [Mature release acceptance](docs/ROADMAP.md#7-track-design-regressions)

## Completed

- **Qualify a clipped status qualifier.** At 125% text, clipping the end of `slots` removed the reference and full structured policies' evidence for answering 98. Removing the clip restored both answers. The narrow profile regained the word but still lacked the two-word fragment needed to answer. [Measurements and citations](docs/VALIDATION.md#clipped-status-qualifier-at-125-text)
- **Qualify status reading at 125% and repeat the Undo comparison.** The reference policy cited both fragments, reached Apply on both layouts and recovered with native Undo under the outward search. The narrow profile ended before Apply, leaving the overall enlarged-text decision open. [Reading controls](docs/VALIDATION.md#enlarged-status-reading-benchmark) · [Placement evidence](docs/VALIDATION.md#undo-placement-after-qualifying-status-reading)
- **Replay decisive Undo steps.** Open a step from the brief in the paired offline viewer, inspect the projected views and receipts, and export a finding whose step links work after moving the viewer. [Replay instructions](docs/VALIDATION.md#offline-undo-replay)
- **First comparison of Undo beside Marwyn with native Undo.** The qualified default-text comparison favored native Undo. In this initial run at 125% text, constrained policies ended before Apply. [Original validation evidence](docs/VALIDATION.md#undo-beside-the-changed-marwyn-row)
- **Explain the existing Undo comparison.** The offline brief recommends keeping native Undo under the priority of preserving verified recovery. It links the recovery trade-off, full control and pre-Apply model results to the saved steps. [Generate the brief](docs/VALIDATION.md#offline-undo-design-brief) · [Acceptance checks](docs/ROADMAP.md#1-explain-the-existing-undo-comparison)
- **Commander discovery and search.** Both fixtures qualified, and the deterministic policy passed from an empty editor through search, draft application and Undo in the full structured and foveated reference conditions. [Validation evidence](docs/VALIDATION.md#commander-discovery-from-an-empty-editor)
- **LLM policy.** Both Undo fixtures qualified. The local model exhausted the look budget on both layouts before applying the draft. [Validation evidence](docs/VALIDATION.md#observation-only-llm-undo-experiment)

Further experiment ideas are in [Blue Sky](docs/BLUE_SKY.md).
