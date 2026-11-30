# Percept documentation

- The [long-term roadmap](ROADMAP.md#next-release-sequence) leads from comparing layouts in an externally registered app to checking the chosen design across releases. [Current work](../TODO.md#now)
- [Choosing an Undo placement at two phone widths](UNDO_PLACEMENT.md) compares four layouts at default and 125% text. The [375 px follow-up](UNDO_PLACEMENT.md#reading-the-count-at-375-px) follows the split count through Apply and compares what it costs to find either working Undo placement.
- [Follow the draft count through Apply and Undo](DRAFT_LINE_READING.md) compares standard and line-following readers on the enlarged DeckLab preview, then tests two recovery placements under the remaining look budget.
- [Follow the checklist design through release](VALIDATION.md#following-the-checklist-design-through-release) compares predicted and implemented geometry, persisted outcomes and discovery costs. [Select requirements from a baseline](RELEASE_SELECTION.md) · [Set a maximum reading cost](RELEASE_COST.md) · [Find the first measured loss](RELEASE_SERIES.md)
- [Choosing a checklist layout across two tasks](VALIDATION.md#choosing-a-checklist-layout-across-two-tasks) records the three-design choice, the single-item edit, and how the decision reproduced after interrupting the eight-pair comparison. [Author the evidence](EXTERNAL_CITATIONS.md) · [Declare the choices](EXTERNAL_CHOICES.md) · [Resume a suite](SUITE_RESUME.md)
- [Keeping context as the screen changes](VALIDATION.md#keeping-context-as-the-screen-changes) covers stale search results in DeckLab Commander, the return position in a long list and AuraDream's bin, and the placement of a correction on a two-field form. Each comparison includes a reproduction command and a standalone replay.
- Six local decisions cover adding Restore at 640 pixels, wrapping the enlarged draft count, sizing the checklist button, placing image captions and the CSV template, and labelling the focused Commander field. [Measurements, reproduction commands and conditional Undo comparison](VALIDATION.md#recovery-and-finding-the-intended-action)
- [Two routes to recovery](RECOVERY_ROUTES.md) compares keeping one control with adding a second Undo in DeckLab or a second Restore in AuraDream.
- Three local workflows turn measured paths into development decisions. [Choose among Undo placements](DESIGN_CHOICES.md), [author a comparison in a course checkout](EXTERNAL_APP.md), or [check a revision against release requirements](RELEASE_REVIEW.md).
- Four experiments cover correcting a Commander search, restoring the requested gallery image, returning after recovery feedback expires and testing placement advice under unfamiliar searches. [Decisions, controls and offline replays](VALIDATION.md#recovery-after-a-wrong-turn)
- Four local experiments cover banner interception, readable status contrast, Restore placement at different widths and text sizes, and keyboard focus on entering Commander search. [Decisions and reproduction commands](VALIDATION.md#viewing-and-input-conditions)
- Four completed app comparisons cover Resume, CSV printing guidance, Commander entry and saved-setup Undo. Each decision links back to projected steps. [Conditions, results and replay commands](VALIDATION.md#four-layout-choices-across-decklab-and-auradream)
- [Validation notes](VALIDATION.md) cover the synthetic comparison, pinned DeckLab browser runs, recorded results and an optional participant pilot outline.
- [Recovery after an interruption](RECOVERY.md) defines the paired DeckLab and AuraDream experiment, the placement decision rule and the commands for reproducing the offline brief.
- [Application adapters](ADAPTERS.md) covers the built-in and external registrations, reversible tasks and fixture qualification. The [revision history demonstration](VALIDATION.md#a-lost-restore-milestone-across-revisions) walks through a baseline, regression and revert.
- [v0.1 plan](PLAN.md) records the implementation sequence and acceptance checks for local engineering milestones.
- [Design contracts](../contracts/README.md) describe the schemas, the trusted and policy-side interfaces, and offline contract validation.
- [Blue Sky](BLUE_SKY.md) collects ideas for trace replay and future usability experiments.

Start with [TODO.md](../TODO.md#now) for open work or [AGENTS.md](../AGENTS.md) for contributor guidance.
