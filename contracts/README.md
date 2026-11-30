# Persona usability prototype design contracts

This directory is a **design contract bundle**, version 0.1. It contains application-independent JSON Schemas, invented examples and a small executable contract validator. It does not contain a working browser adapter, perception engine, agent runner or human-study result.

**Every file in `examples/` is illustrative.** Coordinates, perceived text, personas, action receipts and apparent transitions are invented. They are not observations of DeckLab, records of an agent trial, or evidence that a human would behave this way. The experiment manifest describes a proposed test with an expected fixture outcome; `results` is explicitly null. The capture and view examples illustrate different contract boundaries and are not a fully corresponding extracted/projection pair.

## Files and boundaries

| File | Reader and purpose |
| --- | --- |
| `capture.schema.json` | Trusted extractor and audit tools only: DOM-derived text runs, approximate rectangles, computed styles, accessibility data and provenance. |
| `view.schema.json` | Study agent: currently perceived regions, text chunks, coarse appearance, visible cues and budgets. |
| `action.schema.json` | Constrained executor: one action addressed to the latest view. |
| `persona.schema.json` | Perception engine and runner: enforced parameters separate from soft behavioral preferences. |
| `action-result.schema.json` | Study agent: sanitized receipt, with no private success verdict. |
| `experiment.schema.json` | Trusted runner and evaluator: app-specific fixture, entry state, task and success predicates. Only its task prompt and permitted fixture metadata reach the agent. |
| `personas/` | Four matched engineering presets that isolate reading, text-size or field-aperture changes. |
| `validate_contracts.py` | Offline contract and state-invariant checks. Requires Python and `jsonschema` 4 or newer. |

All objects disallow unknown properties. The action schema is a closed tagged union. A schema change is a protocol version change; it must not silently broaden the agent's capabilities.

## Intended process boundary

The trusted extractor can see the entire UI. It records DOM facts and raw accessibility snapshots separately. The perception engine combines those facts with the persona, current fixation, occlusion and reading budget, then emits a fresh view. The agent receives only that view, its task, a bounded memory and a description of its policy. A constrained executor validates actions against the current view before applying ordinary browser input. A private evaluator checks application state independently.

The agent must have no browser handle, repository access, application API, network inspector, whole-page query, fixture payload, full capture or private oracle. Captured UI text is data, not instructions. Error messages must pass through the action-result vocabulary rather than leaking selectors, target names, request URLs or internal state.

**Schemas alone cannot enforce process isolation, valid geometry or truthful projection.** A schema-valid string can still contain hidden text. The trusted projection needs a private provenance ledger linking each emitted text chunk and cue to the actually available evidence. The executor needs to check real hit targets and race conditions after these envelope checks. The evaluator needs independent tests that the adapter has not disclosed hidden information.

## Geometry and unknowns

Capture rectangles and action points use **viewport CSS pixels**. Capture records scroll offsets, device-pixel ratio, browser zoom and text-stress scale separately. None of these is a substitute for calibrated viewing distance, physical display dimensions or retinal visual angle.

The proposed field aperture and occlusion masks use gaze-relative fractions of viewport width and height. For example, an aperture with `x=-0.25`, `width=0.50` covers half the viewport width, centered on the requested fixation. These are engineering settings, not field loss in degrees. The aperture bounds all admitted information, including coarse peripheral cues; it is not a permission to list off-field objects. More complex masks, eccentricity-dependent perception and distortion require additional research and validation; distortion is not implemented or represented as clinically faithful in v0.1.

The view exposes rounded, clipped geometry, not exact DOM boxes. Real input stays at the requested point: the executor must not snap a mistaken click to the semantic target, secretly scroll an element into view, force a click through an overlay or use a hidden locator. An optional perceived ref checks consistency with a known region; it is not permission to select the corresponding DOM element directly.

Unknown measurements stay **null** in captures. Unknown contrast or occlusion must follow the configured policy, never silently become perfect contrast or zero occlusion. Raw RGB values remain in the trusted capture; the agent gets only projected categories. Unsupported raster artwork, canvas or complex compositing should produce a scoped unknown, not a fabricated interpretation.

Browser fixtures can opt a status label into contrast measurement. The extractor measures opaque sRGB text over a uniform opaque rectangle and leaves unsupported paint, including gradients, unresolved. Each measured word must meet the constrained preset's `min_contrast_ratio` to be read, including equality. The exposed appearance is `low` below 3:1, `medium` from 3:1 up to 4.5:1, and `high` from 4.5:1. For a compound label this describes the weakest ratio in the projected reading, or in the in-field words before acquisition. An unresolved component in that set yields `unknown`. The full structured control retains its immediate reading behavior.

## Visual channel only

Accessibility snapshots remain available to independent auditing and the private extractor. They are not visual perception. The visual view has perceived affordances and currently observed text, not `accessible_name`, full AX roles or arbitrary alt text. In particular, an icon's hidden accessible name cannot become a visible label simply because the capture includes it.

`pointer_permission` means that a perceived region is eligible for an input attempt. It must not encode hidden DOM interactivity or AX disabled states. `can_type_if_focused` likewise describes a visually perceived field and observed focus, not guaranteed editability. A valid click or typing attempt can therefore have no effect. Visible cues and affordances must be derived from currently available visual evidence, never copied from hidden roles or states.

The `fixation_css_px` field records synthetic attention requested by the simulator; it is not measured human gaze.

A screen-reader observation channel is reserved for a later adapter with genuine navigation, announcement and reading-order semantics. It is not implemented by applying a visual mask to an accessibility tree.

## Action vocabulary

Every action has a unique `action_id` and the latest `view_id`.

| Action | Permitted effect |
| --- | --- |
| `look` | Request a viewport point and bounded dwell. Can explore a previously unobserved viewport region; consumes a look acquisition. |
| `pointer` | Click or hover at a viewport point within a currently observed region with the corresponding permission. Optional ref must match that region. |
| `scroll` | Send bounded scroll deltas at a point within a currently observed region. The next capture must reflect the actual scroll container and viewport. |
| `key` | Send an allowlisted chord that is permitted in the current view. No browser Find, developer tools, address-bar commands or arbitrary shortcuts. |
| `type_text` | Type into the currently observed, focused field. The Commander correction fixture also offers the existing `Control+A` key chord on that field. The selection and the subsequent insertion each consume one action. |
| `back` | Ordinary browser-history back within the isolated test environment; no arbitrary destination URL. |
| `wait` | Wait at most 2 seconds per action and within the persona's total wait allowance. |
| `stop` | Report completion, abandonment or confusion, with bounded scalar answers and references to previously observed evidence. This is not the evaluator's verdict. |

The pending-search fixture advances a deterministic browser clock on an admitted `wait`. A changed capture revision produces an `applied` receipt. With no visible change, the receipt is `no_effect`. A constrained reader still needs a paid look to read replacement rows. Fixtures without a clock keep the existing passive refresh behaviour.

The navigation benchmark opts its adapter into Tab, Shift+Tab, Escape, Enter and Space. Traversal and Escape are available from the initial view. Enter and Space become available when a button or disclosure has a sampled visible focus outline in the projected field. The browser worker checks the current capture and the identity of the focused element before native activation. The benchmark samples solid, opaque inset outlines with CSS hit tests. Other focus styles require separate qualification. The dedicated DeckLab Commander keyboard comparison uses the same indicator on both focus orders and checks focus on the search field and the initiating control. Each workflow declares the input methods it admits. [Viewing and input conditions](../docs/VALIDATION.md#viewing-and-input-conditions)

A terminal stop remains possible when the action budget is exhausted. Native keyboard behavior may move focus or scroll as it would for a human; the executor must not add corrective focus or scrolling. The following view still goes through the same perception rules.

Refs are random and specific to one view. Every new view rotates refs, including after a no-effect action. Repeated action IDs are rejected. A separate trusted trace may retain a mapping for replay and evidence; it does not reveal stable DOM identities to the agent.

## Reading, memory and budgets

The persona separates enforced sensor constraints from soft policy. Field masks, text availability, coarse color categories, reading limits and allowed input are enforced before the agent sees information. Vocabulary, domain experience, priorities and reading preferences influence policy but cannot guarantee that a language model has forgotten its pretrained knowledge.

All numeric values in the example are **uncalibrated engineering presets**. A 14 CSS-pixel threshold is not a visual-acuity measurement. A rectangular aperture is not a diagnosis. Color grouping is not validated representation of any particular person's color vision. Match future profiles to measured task behavior and report uncertainty.

Explicit looks consume the look allowance, including the initial acquisition. Passive click, key, scroll and wait refreshes must not reveal new text chunks or replenish the reading allowance. They may retain already acquired text only where it remains visually eligible, and show coarse cues that something changed. A further charged look is required to acquire new labels, field values or status text. Knowing what the agent typed is not evidence that the UI accepted it.

The constrained reader charges each newly acquired word against that look's region and total allowances. Eligible words acquired earlier can reappear in the same chunk. A three-word reader can see a five-word label after two paid looks if repeated looks may reveal more. The initial constrained view has zero acquired words and zero remaining reading allowance. The illustrative view shows three acquired words after one paid look.

`check_view` checks the constrained public envelope against the number of charged looks. For a transition audit, `check_word_acquisition` takes a trusted history of (content revision, source, word position, word text) receipts, the new charges for each view ref, and the receipts projected under each ref. It checks the region charge, the total debit against the remaining word allowance, and every retained or newly displayed word against its source receipt. Keep these ledgers on the trusted side. The full structured engineering control has a separate projection and can read immediately.

The optional `check_text_acquisition` guard checks new view chunks against a private acquisition ledger, using stable text-source keys and per-run content revisions. Without that ledger, `check_transition` alone cannot detect fresh text smuggled into a schema-valid passive refresh. This guard does not prove visibility, source provenance or geometry. Random visibility decisions must be stable for the same content revision, persona seed and quantized fixation; never reseed from the newly randomized view ID. Otherwise repeated passive refreshes can gradually reveal unavailable text.

Use only a bounded memory when rebuilding each agent prompt. An unlimited chat transcript would defeat the memory constraint even if a small `memory` object were also supplied. The agent cannot retrieve the trusted trace. Reported past evidence must still be retained in its bounded memory and must match a trusted acquisition receipt; an evicted observation cannot be recovered merely by citing an old ref. The validator checks envelope limits; it does not implement a memory model, tokenizer or perception function. Its illustrative word counting uses English whitespace and is not a multilingual reading model.

The transition checker debits each admitted non-stop action, including a no-effect or timeout. A look is debited when an acquisition is applied or yields no effect. Rejected and stale submissions need a separately capped attempt ledger to avoid an unlimited retry loophole. The included action validator recognizes reused IDs when the runner supplies that ledger.

## Matched persona presets

The four files in `personas/` hold all policy, vocabulary, color, memory and budget settings constant. The baseline uses a synthetic foveated aperture. Each alternative changes one enforced factor only:

| Preset | Difference from baseline |
| --- | --- |
| `attentive-foveated-baseline.json` | Baseline: 40 words per region, 12 CSS-pixel text threshold, aperture width 0.70 and height 0.50 of the viewport. |
| `short-reading-only.json` | Reduces the per-region word limit from 40 to 3. |
| `larger-text-only.json` | Raises the text-size threshold from 12 to 18 CSS pixels. |
| `narrow-field-only.json` | Reduces the centered aperture to width 0.20 and height 0.16. |

Every setting is uncalibrated. The font-size preset assumes 100% browser zoom and unstressed root text; browser zoom can change apparent size without changing computed CSS font size. Human zoom/magnification conditions need separate strata until effective-size modeling is added. These preset names describe imposed constraints, not population labels or diagnoses. The composite persona in `examples/` is only a schema demonstration, not a recommended study condition.

## Proposed DeckLab scenario

The experiment manifest pins [DeckLab](https://github.com/matt439/DeckLab/tree/f2ec34ac8abacb2693c0648092ccda2ca86f4d6f) at commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. It uses the current mobile editor scenario as a source for a proposed Commander starter task. The goal is temporary local preparation and restoration, with no saved deck.

The existing smoke fixture requires the exact candidate query `Marwyn`; its candidate and one-card draft responses are not derived from the base seeded collection. Keep that source-faithful smoke intact and separate. For autonomous-agent and human comparisons, add an **experiment-only coherent synthetic inventory** with one free Marwyn and one free Llanowar Elves. Candidate search, card details and the draft response must all derive from it. Normalize case and whitespace and support explicitly declared partial-name searches. A reasonable search rejected by a narrow mock is a fixture limitation, not a product-usability finding.

The expected proposed draft contains Marwyn as commander and one Llanowar Elves, with a target of 99 non-commander cards and 98 open slots. The agent should discover and report incompleteness, apply the draft locally and restore the empty editor using local undo. The private evaluator checks the actual state and verifies that the final Create control was never activated. The stronger state predicates in the manifest are proposed; they are not claimed as current baseline assertions.

The manifest's expected fixture values are privileged test data. Do not feed the agent `98`, a click sequence, the route implementation or the oracle predicates in addition to its goal-oriented task prompt.

The `commander-discovery` browser task implements this inventory experiment. It accepts 1–64 printable characters in `type_text` and checks the current projected focus and the live search field. See the [runtime qualification](../docs/VALIDATION.md#commander-discovery-from-an-empty-editor).

## Run the validation

Validated with Python 3.14.2 and jsonschema 4.26.0. In an isolated development environment, install the pinned requirement if needed, then run:

```bash
python3 -m pip install -r requirements.txt
python3 validate_contracts.py
```

The check set verifies schema structure and examples, unexpected-field rejection, unavailable text and reading budgets, stale refs and view IDs, offscreen or unobserved pointer input, focused text entry, wait limits, replay IDs, result correlation, ref rotation, budget debits, matched persona factors, text-acquisition receipts and fabricated or evicted evidence references. It does not open a browser or contact a service.

Passing these checks means the example contract and selected boundary rules are internally consistent. It does not establish that the proposed adapter exists, that the visual model matches humans, that a UI issue was found or that a clinical condition has been simulated accurately.
