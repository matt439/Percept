# Percept

Percept is an experimental usability harness. It asks whether a layout change affects what a policy discovers when the policy must explicitly look around. The policy receives structured text and shape observations, not screenshots or unrestricted DOM/AX data. The task evaluator can see private state; the policy cannot.

Percept's goal is to explain which design to choose and why. A developer should be able to compare layouts for a task in their own app, see which task outcomes support a choice, and open the exact steps that explain it. The first worked example compares Undo placements at default and enlarged text. The [long-term roadmap](docs/ROADMAP.md) develops the perception models, reusable tasks and regression checks that make this advice useful across applications.

| What do you want to decide? | Worked example |
| --- | --- |
| Does sweeping the bin's second column after scrolling recover the farther image? | It read and opened **Lighthouse** on both farther paths (at step 33 with 12 looks left on overlays, step 35 with 11 left with names below) while preserving both adjacent recoveries. Both ran out of looks inside the lightbox before reaching native **Restore** (20 looks). [Follow the second-column looks and Lighthouse clicks](docs/BIN_RETURN.md#does-sweeping-the-bins-second-column-after-a-verified-scroll-recover-the-farther-image). |
| Can the search identify a second thumbnail to scroll after the bin moves? | Yes for scrolling farther, no for restoring Lighthouse. Reacquiring the current tile moved the bin to 1147 px on **Garden** with overlays and to 1430 px across **Orchard**, **Garden** and **Cove** with names below, while preserving both adjacent recoveries. Both farther searches ran out of looks without sweeping the right column. [Follow the post-scroll wheels and remaining looks](docs/BIN_RETURN.md#can-the-search-identify-a-second-thumbnail-to-scroll-after-the-bin-moves). |
| Can scrolling on a named thumbnail reach a farther image? | The bin moved 144 CSS pixels on both layouts. The overlay search then passed over a partly visible named thumbnail, and the search with names below missed the next caption. Both adjacent recoveries still worked. [Follow the wheel and the next visible tile](docs/BIN_RETURN.md#does-scrolling-on-an-identified-thumbnail-recover-the-farther-image). |
| Do names below thumbnails help after returning to a long list of images? | The search read an adjacent Lighthouse in nine looks after Close with its name below, versus eleven with an overlay. Both searches missed Lighthouse farther down the bin. [See where the wheel landed](docs/BIN_RETURN.md#do-names-below-thumbnails-help-after-returning-to-the-longer-bin). |
| Should the image name sit on or below its thumbnail? | Put the plain name below the thumbnail for the caption-row search. It restored only Lighthouse in both bin orders. With the names overlaid it opened neither image. [Compare the same fixation on both layouts](docs/GALLERY_CAPTIONS.md#where-should-names-sit-with-the-caption-row-search). |
| Can a search recover the second image after reading the wrong caption? | Looking along the caption row restored only Lighthouse in both image orders, with either plain or clickable names. Coverage missed the second image on both layouts. [Follow the paid look and the first click](docs/GALLERY_CAPTIONS.md#can-looking-along-the-caption-row-recover-the-second-image). |
| Does making an image name clickable help restore the right drawing? | The reference search saved one paid look when Lighthouse appeared first. With Harbour first, it read Harbour and missed the neighbouring name on both layouts. [Compare the two bin orders and the actual image selected](docs/GALLERY_CAPTIONS.md#should-the-name-below-an-image-open-it). |
| Which Library Preview opens the intended deck on the first click? | Searching by title and row reached the right deck on all six paths with repeated **Preview** buttons and five with named buttons. Searching by label alone produced two wrong first clicks with the repeated button and three misses with the named button. [Compare first clicks, title readings and opened panes](docs/DECKLAB_UI_REVIEW.md#choosing-the-library-preview-button). |
| Does keeping `98 open slots` on one line help a search complete the draft? | At 375 px and default text, all six searches verified the count. Three reached Undo and restored the editor. Both reference searches had seen **Apply** before verifying the count and never read it again. [Compare both footers at both phone widths and text sizes](docs/UNDO_PLACEMENT.md#can-one-footer-work-at-both-text-sizes-if-the-count-stays-on-one-line). |
| Can DeckLab use the same draft preview at default and enlarged text? | Retain the ordinary default preview and use the count above Apply at 125%, with native and raised Undo at both sizes. At 375 px and default text the word-following reader could not join the split count on either preview. At 393 px, only the ordinary preview preserved narrow outward recovery. [Follow the count, Apply and Undo on both previews](docs/UNDO_PLACEMENT.md#can-the-revised-preview-serve-default-text-at-both-phone-widths). |
| Which Undo works after moving the enlarged count above Apply? | At both 375 and 393 px, the outward searches used native Undo and the searches from the top used raised Undo. Only this placement restored all four paths and both full structured controls at each width. [Compare the two widths and replay the decisive steps](docs/UNDO_PLACEMENT.md#does-raised-undo-preserve-recovery-at-both-phone-widths). |
| Does putting the count above Apply leave enough looks for Undo? | [Follow the count from the preview to native Undo](docs/UNDO_PLACEMENT.md#does-putting-the-count-above-apply-leave-enough-looks-for-undo). At 375 px and 125% text, both narrow searches applied with 24 looks left. The outward search restored the editor. The search from the top still missed Undo. |
| Can a shorter button label help when there is one look left? | [Compare “Use this draft” with “Apply”](docs/UNDO_PLACEMENT.md#can-a-shorter-apply-label-make-the-last-narrow-look-actionable). At 375 px and 125% text, both narrow searches applied the draft on their final look. Neither had a look left for Undo. |
| Where should a second Undo go when both text size and phone width can change? | [Compare the heading, changed card row and current raised button](docs/UNDO_PLACEMENT.md). At 375 px and default text, follow the split count through Apply to see why both heading and raised Undo recovered four paths, and why the heading saved 13 looks from the top. |
| Does a second Undo help when reading the enlarged preview consumes most of the search budget? | [Follow the draft count through Apply and Undo](docs/DRAFT_LINE_READING.md). The second button gained a reference recovery. The narrow search from the top had eleven looks left and reached neither button. |
| Did the chosen design work in the app's stylesheet, and which revision first lost it? | [Follow the checklist design through release](docs/VALIDATION.md#following-the-checklist-design-through-release). Compare the fixture prediction with the implemented button, inspect a missed reset and verify the revert. |
| Which of three layouts helps the main task and still preserves a neighbouring task? | [Compare three checklist buttons](docs/NEIGHBOURING_TASK.md) for clearing all ticks or unticking just one item. See which requirement decides the choice and follow the click that changed the saved checklist. |
| What should a screen preserve when someone changes a query, closes a detail or corrects a form? | [Compare pending results, list return positions and form feedback](docs/VALIDATION.md#keeping-context-as-the-screen-changes) in controlled scenes, DeckLab, AuraDream and an external example. |
| Which layout helps a policy find the intended action? | [Compare six measured design choices](docs/VALIDATION.md#recovery-and-finding-the-intended-action), including a checklist button at the reader's size threshold, gallery captions in two image orders and CSV guidance at two text sizes. |
| Would a second control help someone find the same recovery action? | [Compare two routes to Undo or Restore](docs/RECOVERY_ROUTES.md) and inspect which control each policy read and activated. |
| Which of three placements preserves a required recovery path? | [Choose among DeckLab Undo placements](docs/DESIGN_CHOICES.md) using saved runs. Change the required search paths to see when the recommendation changes. |
| How can I compare two designs in my own app? | [Bring a checklist task from another checkout](docs/EXTERNAL_APP.md). Run the app's ordinary control in a disposable browser and verify the persisted result. |
| Did a revision lose something my release must preserve? | [Review named release requirements](docs/RELEASE_REVIEW.md). Inspect the first changed step and the evidence for the required outcome. |

## Run locally

Requires Python 3.10+ and the dependencies in the original contracts bundle.

```powershell
python -m pip install -r contracts/requirements.txt
python contracts/validate_contracts.py
python -m unittest discover -s tests -v
python -m percept.demo
```

The synthetic demonstration applies a temporary setting, reads the new status, and finds Undo. Only Undo's placement differs. The CLI runs an identical rule-based scan policy across each layout with reference, narrow-field and full-structured engineering conditions. Use `--seed 17` to choose a reproducible trace identity; the policy itself is deterministic and this flag does not randomize the scene. Use `--trace <new-file>` for structured evidence. Prefer the ignored `artifacts/` directory.

The profiles are engineering apertures in CSS pixels. This experiment does not predict human behaviour, represent glaucoma, or test a person. The synthetic keyboard, scroll, typed input and external policy adapters are deliberately not enabled. The model of reading uses synthetic word boxes and cumulative acquisition under explicit looks, not measured glyph visibility. The full-structured control is intentionally allowed immediate text. The browser contrast experiment measures opaque text on a uniform background and applies the selected profile's legibility threshold.

The [Validation notes](docs/VALIDATION.md) cover the screenshot-free DeckLab fixture, Commander discovery, paired Undo experiments with deterministic and local LLM policies, and the CSV guidance benchmark. Constrained profiles pay for a new look before reading newly exposed text.

Generate the [row-placement brief and offline replay](docs/VALIDATION.md#undo-beside-the-changed-marwyn-row) to see the outcome for each rendering and open the steps behind the placement recommendation.

The [125% status-reading benchmark](docs/VALIDATION.md#enlarged-status-reading-benchmark) shows which two observations support reading `98 open slots`. In the [repeated placement comparison](docs/VALIDATION.md#undo-placement-after-qualifying-status-reading), the reference policy used those observations to reach Apply on both layouts. The outward search recovered with native Undo. The narrow profile still ended before Apply.

In the [clipped-qualifier benchmark](docs/VALIDATION.md#clipped-status-qualifier-at-125-text), clipping the end of `slots` removed the evidence for answering 98. Restoring the word restored the reference and full structured answers. The narrow profile could read `slots` again, but its aperture still prevented it from reading `open slots` together.

## Compare DeckLab layouts

Use the experiment suite to compare Undo placements, collection import guidance, or the Commander search entry. Preview the conditions and fixture count before running a comparison.

```powershell
python -m percept.suite list
python -m percept.suite preview --scenario csv-guidance --profile reference
python -m percept.suite run --scenario csv-guidance --profile reference --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\csv-placement
```

Open `artifacts/csv-placement/replay/index.html` for the design decision and the projected steps behind it. The [suite validation record](docs/VALIDATION.md#decklab-experiment-suite) gives the results for all three workflows and explains how to run the controls.

## Compare AuraDream layouts

AuraDream's local fake server provides synthetic images and saved setups. One task returns a binned drawing to the gallery. The other loads a saved setup and uses Undo to recover the original composer settings. Select either task in the same suite used for DeckLab.

```powershell
python -m percept.suite list --app auradream
python -m percept.suite preview --app auradream --scenario gallery-restore
python -m percept.suite run --app auradream --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --playwright C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core --output artifacts\aura-layouts
```

Open `artifacts/aura-layouts/replay/index.html` for the paired outcomes and cited steps. The [adapter guide](docs/ADAPTERS.md) covers local dependencies, trusted fixture hooks, and how a new application supplies its task evidence.

## Compare recovery after a wrong turn

The DeckLab comparison starts with a mistyped Commander query and an empty result list. It asks where to put the correction cue and checks which card the policy selects. The AuraDream comparison starts in the gallery with two images in the bin. It asks where to put the bin entry and checks that the requested image returns while the other stays binned.

```powershell
python -m percept.suite preview --scenario commander-correction
python -m percept.suite preview --app auradream --scenario gallery-selection
```

To measure either comparison, use the same scenario with `suite run` and the checkout, fixture Python and output arguments for its application above. The [validation record](docs/VALIDATION.md#recovery-after-a-wrong-turn) gives the design decisions and replay steps. Separate commands compare [timed and persistent Restore](docs/RECOVERY_TIMING.md) and [Undo and Commander entry under unfamiliar searches](docs/HELD_BACK_SEARCH.md).

## Compare recovery after an interruption

Where should Undo or Restore appear when a user returns to a task? Run `python -m percept.recovery preview` to see the ten layout pairs for DeckLab and AuraDream. The [experiment instructions](docs/RECOVERY.md#reproduce-the-experiment) show how to run both apps and open the offline brief at the step where each policy resumed or found recovery.

The [four follow-up comparisons](docs/VALIDATION.md#four-layout-choices-across-decklab-and-auradream) test placing Resume at the previous click, keeping a printing field name on one line, moving the entry to Commander search, and putting setup Undo beside the changed prompt. Each has a reproduction command and a portable replay.

## Track a design regression

The worked example measures a pinned AuraDream revision twice, moves Restore below the lightbox in a disposable Git checkout, then reverts that change. It also repeats the comparison with a different look budget.

```powershell
python -m percept.history_demo --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --playwright C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core --output artifacts\restore-history
```

Open `artifacts/restore-history/regression-vs-original/index.html` to see which revision to keep and inspect the step where the Restore task first diverged. Each comparison carries its own offline replays. The [qualification record](docs/VALIDATION.md#a-lost-restore-milestone-across-revisions) lists the source pins and recovered milestones.

For your own revision pair, run the same suite selection twice and supply the full application commit with `--revision` on each AuraDream run. Save the first matrix, declare the expected change when you compare the second, and accept a new named baseline when you choose to keep it.

```powershell
python -m percept.history save artifacts\first\matrix.json --store artifacts\baselines --name original
python -m percept.history compare artifacts\second\matrix.json --store artifacts\baselines --baseline original --expect application-revision --output artifacts\revision-decision
python -m percept.history accept artifacts\second\matrix.json --store artifacts\baselines --baseline original --name revised --expect application-revision
```

## Run the browser benchmark

Run the perception and navigation benchmark with a local DeckLab checkout that has the pinned Playwright dependency. The command opens disposable offline browser scenes and writes a standalone report. Choose a new output directory for each run.

```powershell
python -m percept.benchmark --decklab C:\Projects\DeckLab --output artifacts\perception-navigation
```

Open `artifacts/perception-navigation/index.html` to compare the original, changed and restored layouts. Each finding links to its projected observation, action and receipt. The [benchmark results](docs/VALIDATION.md#perception-and-navigation-benchmark) cover clipping, sticky covers, keyboard focus, viewport reflow, reading limits and interrupted search. For the overlay, contrast, Restore placement and keyboard decisions, see [Viewing and input conditions](docs/VALIDATION.md#viewing-and-input-conditions).

## Documentation

- [Documentation](docs/README.md) links the original plan, design contracts and exploratory ideas.
- [TODO.md](TODO.md#now) tracks open work.
- [AGENTS.md](AGENTS.md) covers contributor workflow, repo layout and verification.
