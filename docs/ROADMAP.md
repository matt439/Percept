# Percept long-term roadmap

**Percept's main job is to explain which design to choose and why.** A solo developer brings a decision about their application, states what needs to work and compares candidate layouts. The first thing they read should be a recommendation they can act on, with a route back to the evidence and a clear account of any trade-off. The first decision is where to place Undo after applying a temporary DeckLab draft.

Two design questions run through the roadmap. Can the task be completed in the default rendering? What changes when someone enlarges text, works in a narrower viewport or navigates by keyboard? Report each actual rendering and input method separately. A policy's aperture, reading allowance and choice of where to look are experimental settings. The evidence can show, for example, that a label wrapped below the fold, that a policy never acquired it, and that moving the label restored task completion. How often people would encounter the same difficulty remains unknown.

## What a design recommendation must explain

Before running a comparison, name the alternatives, the outcome that matters and the conditions the design needs to support. Use those priorities to answer three questions in the brief.

1. **What should I do?** Recommend a candidate when the verified outcomes support that choice. If the designs trade wins, describe which priority favors each. If a required comparison is missing, name the evidence needed to decide.
2. **Why?** Show what changed on screen, what the affected policy could read or do, and which task outcome changed. Link the decisive trace events, including evidence against the recommendation. Mark a proposed explanation as a hypothesis if the run only establishes the outcome.
3. **What would change the choice?** Identify the condition where the recommendation no longer holds or one design change worth comparing next. Keep default and enlarged-text findings visible when the two lead to different choices.

For example, raising DeckLab's Undo made recovery possible for the top-to-bottom search, but the search starting near Apply stopped finding it. Putting Undo beside the changed card row subsequently lost a working recovery and gained none at default text. A developer who needs to preserve the outward search has a reason to keep native Undo. At enlarged text a line-following reader later reached Apply and showed exactly which recovery path a second button added. [Original search comparison](VALIDATION.md#undo-scan-strategy-comparison) · [After reading the enlarged preview](DRAFT_LINE_READING.md#enlarged-undo-after-apply)

## Next release sequence

### Decide where Undo belongs at 375 px and default text

**Release goal (milestones 51–54).** At 375 × 852 CSS px the ordinary Marwyn preview put `98` at the end of one line and `open slots` at the start of the next. Even full structured saw both fragments and spent its 40 looks before Apply. With the preview and look budget fixed, find out whether a reader can support the count and whether the existing raised Undo or another placement restores the editor on all four required paths. [Original measurements](UNDO_PLACEMENT.md#what-happened-at-375-pixels)

| Milestone | Acceptance check |
| --- | --- |
| **51. Qualify the split reading** | Use an opt-in reader and compare it with the standard reader. Test the wrap with 98 and a different count. Include an unrelated adjacent label whose words could form a plausible answer. Record exactly what each policy cited and whether the independent evaluator accepted the claim. |
| **52. Reach Apply on the ordinary preview** | Use the pinned, disposable DeckLab fixture with native Undo and unchanged default CSS. Record the count citations, verified Apply and remaining looks, or the last supported step, for reference, narrow and full structured. Constrained profiles must pay for newly read text. |
| **53. Compare the four placements** | Compare native alone, native plus raised, native plus heading and native plus Marwyn row. Hold the reader, task, budget and pre-Apply route fixed within each pair. Exercise both searches, the full controls, the unchanged repeat and omitted-button control. For paths that end in the preview, retain the end-to-end failure and identify where evidence about placement ends. Check agreement with the 393 px default baseline. |
| **54. Publish the decision** | Show which controls the policy read and clicked, which editors were independently restored and which fixtures qualified and completed cleanup. Link the decisive steps in a portable offline brief, rebuild it from saved evidence and exercise its relocated links. Record the reproduction commands and results. |

Use the established recovery priority. A placement must restore the editor on the reference and narrow searches both outward from Apply and from the top, with successful full controls. Prefer native alone if it qualifies, then the existing raised placement. Report a faster alternative separately when recovery ties. If all candidates miss a required path, identify that path and the condition in which a narrower recommendation holds. Compute a difference in looks to first reading only when both layouts were read.

**Measured decision.** Under the split-count reader, keep the existing raised Undo for the four default-text paths at 375 px. Heading Undo restored those same paths and saved 13 looks on each search from the top. Native alone and native plus row recovered only the two outward searches. [Count citations, Apply and the route to each button](UNDO_PLACEMENT.md#reading-the-count-at-375-px)

### Choose an Undo placement that survives text enlargement

**Release goal (milestones 46–50).** Give a DeckLab developer a reproducible answer to one question. Where should Undo appear after applying a draft so that both the search from the top and the search outward from Apply can restore the editor? Each search must work for both the reference and narrow profiles. The current raised button preserved all four paths at default text and three at 125%. The enlarged narrow search from the top stopped at y = 272.64 CSS px, above the raised button at y = 444. A button beside the editor heading tests discovery from the top. A button beside Marwyn tests discovery at the content that Apply changed. [Existing measurements and replay](DRAFT_LINE_READING.md#enlarged-undo-after-apply)

| Milestone | Acceptance check |
| --- | --- |
| **46. Qualify four layouts** | Freeze native Undo alone, native plus the current raised button, native plus a button beside the editor heading, and native plus a button beside the changed Marwyn row. In the pinned disposable fixture, measure each placement against its anchor, check native Undo stays in place, and verify an ordinary coordinate click on each installed button restores the original editor from a fresh Apply. An unchanged control must reproduce the route and an omitted button must fail placement qualification even if native Undo works. |
| **47. Find the missing enlarged recovery** | At 393 × 852 CSS px and 125% text, use the qualified wrapped preview, line-following reader and 40-look budget. Compare all four layouts on the four required paths and run the full structured control. Match the observations and actions through Apply within each pair. Record the supported count, verified Apply, first reading of each Undo and its cost in paid looks, actual click recipient and restored editor, or the last verified step. |
| **48. Protect the four default-text paths** | At the same width, repeat the four-layout comparison with the standard reader and default preview. Account for any change from the recorded four recoveries with native plus raised. Give each rendering its own result. Carry forward the enlarged standard reference reader's known loss on the wrapped preview when explaining who can reach Apply. |
| **49. Test a second phone width** | Reserve 375 × 852 CSS px for a repeat at both text sizes. Freeze the placement rules, reader, searches and budgets before inspecting outcomes at this width. Check all four layouts again, including the preview and control geometry. If a search misses the count or Apply, cite that step and leave post-Apply discovery unassessed for that path. |
| **50. Deliver the design decision** | Export one portable offline brief with reproduction commands and step links for gains, losses and ties. Verify the links in a relocated copy. Record fixture qualification, independent recovery verdicts and cleanup, then add the results to the validation notes. |

Recommend a placement for a condition only when a qualified comparison shows all four paths restore the original editor and the full control recovers. Prefer native alone if it meets that requirement. Keep the current raised placement when it meets the requirement and the new placements add no required recovery. If only the new placements qualify and tie, report both. A recommendation across text sizes and widths must meet the requirement in each condition. If none does, the release still finishes with the decisive misses and the conditions where each layout worked. Leave a difference in looks to first reading unset whenever either layout missed that reading.

**Delivered.** Keep the raised button for the four required default-text paths at 393 px. The heading button also recovered all four and saved 13 looks on each search from the top. Neither new placement gained the missing enlarged recovery. At 375 px and default text every policy stopped in the preview, including the full control. The brief links the relevant readings, clicks and missed prerequisites across all 104 episodes. [Decision and reproduction](UNDO_PLACEMENT.md) · [Validation](VALIDATION.md#undo-placement-at-two-phone-widths)

### Completed releases

Milestones 1–45 are complete. The enlarged recovery comparison found that the second Undo preserved three of four required paths with the line-following reader. The preceding release carried the chosen checklist layout into the course stylesheet and located a later loss of the reference reset. [Enlarged recovery](DRAFT_LINE_READING.md) · [Checklist release brief](VALIDATION.md#following-the-checklist-design-through-release)

| Stage | Milestones | Decision or deliverable |
| --- | --- | --- |
| [Finish the recovery comparisons](#finish-the-recovery-comparisons) | 26–28 complete | The extra Restore helped at 640 pixels and default text. After reading the enlarged wrapped count, both narrow searches applied, and only the outward search recovered. |
| [Make the intended action identifiable](#make-the-intended-action-identifiable) | 29–32 complete | The comparisons established the checklist type size, where to put the CSV button at each text size, and where to label the Commander field. The [caption-row comparison](GALLERY_CAPTIONS.md#where-should-names-sit-with-the-caption-row-search) supports plain names below thumbnails in both gallery bin orders. |
| [Keep context as the screen changes](#keep-context-as-the-screen-changes) | 33–37 complete | Clearing cached rows preserved the intended selection. List return depended on the search and image order. Inline corrections were read sooner. |
| [Help another developer compare designs](#help-another-developer-compare-designs) | 38–41 complete | The larger native Clear preserved both checklist tasks. Resuming an interrupted comparison reproduced the same decisions and cited steps. |
| [Follow a decision through release](#follow-a-decision-through-release) | 42–45 complete | The course stylesheet reproduced all four required outcomes and reading costs. The release history bracketed a regression, verified its revert and detected a relapse. |

For each new app comparison, freeze the design priority, required conditions and single intended change before the run. Match task, policy, starting conditions, rendering and budgets within each pair. Verify the treatment, ordinary input, independent outcome and cleanup in fresh pinned fixtures. Cite projected steps for claims about the policy. If it never reaches the changed screen, report the last verified prerequisite. Leave differences in looks to first reading unset if either reading is missing. For new observation or action capabilities, qualify the controlled scene first and review schemas, examples, validation and runtime callers together. [Adapter guide](ADAPTERS.md) · [Observation and action contracts](../contracts/README.md)

Each stage can finish with a reason to keep the existing design, a trade-off, or a specific unanswered question. Record new measurements and reproduction commands in the [validation notes](VALIDATION.md) as the work lands. All five stages use local, disposable fixtures and deterministic policies.

### Finish the recovery comparisons

The [640-pixel Restore comparison](RESTORE_640.md) and [enlarged draft preview](DRAFT_WRAP.md) record the results of 26 and 27. Milestone 28 reproduced both default-text gains from the raised Undo and tested all four constrained paths after the line-following reader applied the enlarged preview.

#### 26. Compare two Restore controls at 640 pixels

At 640 × 720, **moving** AuraDream's single Restore to the upper left saved the reference search 18 looks at default text and cost it two at 125%. **Adding** that button beside the existing route has been measured at 960 × 720 and default text, where both layouts took 14 looks. Neither result answers whether to add it at 640. [Width and text-size measurements](VALIDATION.md#auradream-restore-across-widths-and-text-sizes) · [Two-control baseline](RECOVERY_ROUTES.md)

Start in the lightbox with the binned drawing open. Compare native alone with native plus upper-left at 640 × 720, separately at default and 125% text, using the reference coverage search and full structured control. That gives four design pairs before the unchanged and omitted-button controls. Measure that native stays put, prove each button restores the same drawing from reset, and cite which the policy read and clicked. Decide for each text size by verified recovery first, then paid looks to first reading on successful paths. A tie supports keeping one button. Keep the 960 result visible as a separate decision.

#### 27. Make the enlarged draft count readable

At 125%, `open slots` spans 92.66 CSS pixels in DeckLab's preview. The narrow aperture is 78.60 pixels wide. In a small browser scene, compare the existing line with a deliberate wrap after `98 open` that places `slots` at the start of the next line. Keep the wording, source order, font, reader and aperture fixed. Measure where the browser actually draws each fragment. [App measurement](VALIDATION.md#undo-placement-after-qualifying-status-reading) · [Existing reading controls](VALIDATION.md#enlarged-status-reading-benchmark)

Require citations for the count and qualifier from paid looks and have the evaluator verify that both belong to the same status. Repeat with a different count, unrelated adjacent labels, and the original wrap restored. Take the candidate into the pinned preview with native Undo fixed. Report supported answers and temporary Apply for each narrow search, plus reference and full controls. If a prescribed look can read the status but ordinary search misses it, cite where that search ended.

#### 28. Revisit enlarged Undo from the full preview

The [line-following experiment](DRAFT_LINE_READING.md) qualified the wrapped preview and completed the route comparison below. The standard reference search still required the native preview.

Once milestone 27 establishes a preview in which a narrow search reaches Apply, hold that preview fixed on both sides. Compare native Undo with native plus raised Undo at 125% using both outward and top-to-bottom searches, the reference and narrow profiles, and the full control. Replay the default-text recovery as a separate regression check. Record count, Apply, first reading, activated route and independently restored editor. Require all four constrained paths to support an enlarged-text recommendation covering both profiles and searches. A remaining pre-Apply miss limits the advice to paths that reached the changed draft. [Default and enlarged route evidence](RECOVERY_ROUTES.md)

### Make the intended action identifiable

The [four design decisions](VALIDATION.md#checklist-button-size-and-placement) cover milestones 29–32. The sections below retain the original requirements.

#### 29. Choose a readable size for the course checklist button

Both positions of **Clear the ticks** measured 11 CSS pixels. The reference reader's threshold was 12, and it spent 40 looks without reading either. From the same two-tick start, test the original 11-pixel native button against 12 and 13 pixels with its anchor and wording fixed. Measure the actual font, button bounds and reflow. Check equality at the threshold, restore the original style, and require a cited reading, an ordinary click, an empty saved checklist and a zero tally. If more than one size qualifies and restores the reference path while preserving full recovery, choose the smallest tested size that does so. Repeat the placement comparison at that size to see whether the earlier tie holds. [External course comparison](EXTERNAL_APP.md#measured-comparison)

#### 30. Find the requested image in a bin with similar entries

Compare the existing overlaid thumbnail captions with the same captions directly below their respective thumbnails. Keep Bin entry and native Restore fixed. The earlier ordinary reference search entered the bin but missed Lighthouse. A separate sweep opened it, and a prescribed look at Restore completed the task. Start the design comparison in the gallery with no prescribed look. Reverse the order of Lighthouse and Harbour in a second matched pair. Require evidence for reading the requested caption, opening that image and restoring only it while its neighbour stays binned. A bin-open diagnostic can localize a miss. Prefer a caption layout only if it gains a verified path while preserving the other required order. [Gallery selection and diagnostic starts](VALIDATION.md#finding-a-requested-image-from-the-gallery)

#### 31. Put the blank CSV template where the fields are explained

At default text the constrained readers could cite both printing fields and still missed the template. The entry layout already puts the blank-template button immediately below the guide. Compare that position with aligning the same button beside the guide's first line. Keep the `collector number` wrap treatment, wording and sheet entry fixed. Measure button position, any reflow and clipping. Require citations for both fields and the actual button, and verify that the collection stays empty. Repeat at 125% from the ordinary entry. Use a separate open-sheet start to show what the layout affords if entry is missed. Recommend a move for a rendering only when it preserves the field evidence and improves verified end-to-end guidance. [CSV wrapping and template evidence](VALIDATION.md#decklab-csv-printing-field-across-a-line-break)

#### 32. Identify the focused Commander search field

Focusing search on entry saved the full control one Tab. The reference policy still failed to identify the field that received focus. The keyboard policy currently looks for the name in the focused field's own text. Qualify a rule for associating a separately read label with a visibly focused textbox from their projected positions. Use a second textbox with an unrelated label to test a false association. Freeze that policy, then compare the same label beside the search field or in the sheet heading. Hold focus-on-entry, outline, control order and budgets fixed. Require a paid reading for the reference policy, ordinary typing witnessed in the intended field, Escape and return of focus to Build. Retain the covered-indicator control and a pointer check. Report which layouts support the complete keyboard path. [Keyboard evidence](VALIDATION.md#keyboard-entry-to-commander-search) · [Current keyboard policy](../percept/commander_keyboard_policy.py)

### Keep context as the screen changes

The [five measured comparisons](VALIDATION.md#keeping-context-as-the-screen-changes) cover milestones 33–37. The sections below retain the original requirements.

#### 33. Decide what a result list shows while a new search is pending

Build an offline two-query scene with a deterministic clock. Seed the first query's cached rows and start a refresh, then enter the second query. Compare keeping previous clickable rows on screen with clearing them until the new results arrive. Hold the pending label, response order within each pair and target item fixed. Try an immediate response, a delayed response and a first-query refresh that arrives after the second query's results. Record which rows could be read, which item got the click, and which item actually opened. Reject an action tied to a stale view and require a paid look for replacement text under a constrained profile. Include a wrong-item probe and an unchanged repeat. Use correct selection as the priority and report any delay in reaching it separately. [Clock and delivery controls](RECOVERY_TIMING.md) · [Existing focused query correction](VALIDATION.md#correcting-a-commander-search)

#### 34. Correct a Commander query while results are changing

Use the qualified schedules from 33 in a disposable DeckLab search fixture with a different synthetic card matching each query. Start with cached results for the first query and its refresh in flight, then correct the query through the observed field. Compare the two pending layouts with the same policy and correction cue. Privately record which query produced each response. Check the accepted query, actual opened card and intact editor. Swap the candidate identities and corresponding task names together in a held-back pair. Publish the design to keep when correct selection is required, with the projected step for any wrong selection or missed opportunity. Keep the existing empty-results correction as a regression case. [Commander correction fixture and outcomes](VALIDATION.md#correcting-a-commander-search)

#### 35. Choose where a list resumes after closing a detail view

Build a scrollable list with labelled near-neighbours. From partway down the list, open one item, close its detail view, then select the next named item. Compare returning at the previous scroll position with returning at the top. Keep item order, labels and input method fixed. Verify the browser's scroll offset, accepted close and selected identities independently. After returning, constrained policies must look to acquire newly exposed text. Repeat with all items fitting on screen as a control where both positions coincide. Prefer a return position that preserves both selections, then compare paid looks after close. [Navigation benchmark](VALIDATION.md#perception-and-navigation-benchmark)

#### 36. Return to the right part of the AuraDream bin

Apply 35 to a disposable bin long enough to scroll. The task is to inspect Harbour, close it, then restore Lighthouse while leaving Harbour binned. Compare the two return positions, with labels and Restore fixed, from the same scrolled start. Assess a fixed order and a separately frozen order with the two items farther apart. Verify both lightbox identities, final bin contents and actual scroll position after close. Show whether the scene's advice transfers and link any first differing selection. Use a fresh, identical-layout repeat to check the seeded order and projected steps. [Existing identity checks](VALIDATION.md#finding-a-requested-image-from-the-gallery)

#### 37. Recover from a form error without losing a valid edit

Add a local two-field form to the external examples. Seed one valid edit and one invalid value. Compare showing the same correction text above the form or beside the invalid field. Hold focus, validation timing and the valid value fixed. From an ordinary rejected submission, require the policy to acquire the reason, edit only the intended field and submit the correct pair. Independently check the saved values after a reload. A wrong-field edit and a false completion claim must fail. Swap which field fails in a held-back case and report which placement preserves the valid edit in both cases. [External task authoring](EXTERNAL_APP.md) · [Focused editing precedent](VALIDATION.md#correcting-a-commander-search)

### Help another developer compare designs

The course comparison selected the 12-pixel native Clear for reset alone and for reset plus a selective edit. Eight matched pairs, independently checked state changes and two relocated briefs support those decisions. [Results, interruption checks and reproduction commands](VALIDATION.md#choosing-a-checklist-layout-across-two-tasks)

#### 38. Let an external task cite a reading and the action it caused

The course registration imports evidence helpers from the AuraDream and Undo implementations. Extract the operations that both the checklist and the new form need for a projected reading, an admitted action on the observed control, and a separately verified state change. Let the app keep its own storage and identity checks. Exercise the interface on both tasks from an external checkout. Rebuild the existing checklist report, reject a same-label click on the wrong control, and verify every exported citation after moving the report. The worked registration should use public interfaces for these operations. [Current registration](../examples/manual_course/registration.py) · [Adapter responsibilities](ADAPTERS.md)

#### 39. Choose among three layouts in an externally registered app

The existing three-placement brief knows DeckLab's Undo candidates. Let an app declare its candidates, required conditions and outcome. Use the course's native button, raised button and one measured larger native button from 29. Compare each alternative with the same qualified baseline, including its inputs and starting state. Report whichever designs meet the course requirement. Use saved DeckLab examples and deliberate controls to exercise a unique choice, a tie, an unmet requirement and a missing or incompatible pair. Reordering candidates must preserve both advice and citations. Reproduce the original DeckLab three-placement decisions using the same mechanism. [Existing three-design comparison](DESIGN_CHOICES.md) · [Two-route comparison](RECOVERY_ROUTES.md)

#### 40. Finish an interrupted comparison without losing completed pairs

Let a developer continue a frozen suite in a fresh output directory after an interruption. Inventory complete, verifiable pairs, rerun incomplete pairs in fresh fixtures and identify the source of every reused episode. Interrupt once between the sides of a pair and once after a pair finishes. A damaged trace must force its pair to be rerun. A changed pin or budget must prevent reuse across those inputs. Compare the finished decisions and cited steps with a clean uninterrupted run, and verify that the original evidence is byte-for-byte intact. [Suite runner](../percept/suite_matrix.py) · [Existing fixture cleanup checks](ADAPTERS.md#check-adapter-conformance)

#### 41. Check what the design does to a neighbouring task

Use the course designs from 29 and 39 for two goals on the same checklist. One path clears all ticks. The other unticks only the named item while preserving its neighbour. Verify the final set in the page and storage for each goal. Deliberately untick the wrong item to prove that a tally of one can still fail the selective task. Declare which paths must survive before comparing layouts. From the same saved runs, show the recommendation when reset alone is required and when both goals matter. A loss on the selective edit must appear beside any gain on reset. If no design satisfies both, cite the failed requirement for each. [Course task and seeded state](EXTERNAL_APP.md#measured-comparison)

### Follow a decision through release

The [worked release](VALIDATION.md#following-the-checklist-design-through-release) implements the 12-pixel Clear label in a disposable course revision and tests the outcome against the earlier fixture prediction. The original acceptance checks follow.

#### 42. Select release requirements from a saved baseline

Let a developer inspect the qualified paths and milestones in an offline baseline, select which ones a release needs, and export the requirements accepted by the existing review command. Show the matching replay step or independent completion evidence and flag a path the baseline never established. Distinguish two conditions with the same milestone label. Round-trip a gallery and an external course selection, and reproduce the verdict from the equivalent hand-written requirements. [Current requirements format and review cases](RELEASE_REVIEW.md)

#### 43. Catch a slower recovery that still completes

Extend a named release path with an optional maximum for paid looks to first reading. Require the target reading and independent completion on that path. Exercise a cost exactly at the declared ceiling, one look above, and a slower run still inside it. Include a qualified miss, missing trace evidence, a changed look allowance and a broken fixture. The review must distinguish a measured failed requirement from an inconclusive comparison and link the decisive reading or last step. Existing requirements without a cost ceiling must reproduce their verdicts. [Release outcomes](RELEASE_REVIEW.md) · [Measured discovery costs](VALIDATION.md#auradream-restore-across-widths-and-text-sizes)

#### 44. Locate the first measured loss across several revisions

Review an ordered set of local revision matrices against one accepted baseline. Plant a preserved change, a loss, a recovery and a later relapse in disposable source checkouts. Include a missing or unqualified intermediate revision. Show the last verified pass, earliest verified failure and any unmeasured interval, plus where the path returned and failed again. Open the evidence for each transition and confirm that accepting another named baseline leaves the original intact. [Existing regression and revert demonstration](VALIDATION.md#a-lost-restore-milestone-across-revisions)

#### 45. Carry a course design from comparison to source change

The course launcher currently archives one fixed pin. Extend it to accept, verify and archive an explicit local commit. Prove that each matrix identifies the archived commit with the adapter, policy and evaluator fixed across revisions. Use 39 and 41 to select a checklist treatment. If native wins, take a measured alternative through the exercise. If every design misses a requirement, take one with a documented trade-off and keep the overall decision open. [Course launcher](../examples/manual_course/launcher.py) · [External course setup](EXTERNAL_APP.md)

Implement that treatment in the ordinary course stylesheet on a disposable local revision. Compare its measured geometry and both persisted task outcomes with the fixture prediction. Record any disagreement. Save the implemented revision as a new baseline, plant a loss at the same text size, and use 42–44 to find it and verify the revert. A moved offline brief must identify which design meets the declared priorities, or which requirement remains unmet, with the steps that would support a different choice. [Local revision workflow](RELEASE_REVIEW.md)

## Completed releases

Milestones 1–25 are complete. The first seven delivered comparison, replay and revision-history tools. The next twelve applied them to layout, rendering, input and indirect task routes. Milestones 20–22 used saved comparisons to choose among designs, tested a task from an external app and reviewed a revision against required paths. Milestones 23–25 compared two routes to recovery and delivered a reusable decision workflow. [Four layout decisions](VALIDATION.md#four-layout-choices-across-decklab-and-auradream) · [Viewing and input](VALIDATION.md#viewing-and-input-conditions) · [Indirect task routes](VALIDATION.md#recovery-after-a-wrong-turn) · [Development decisions](VALIDATION.md#using-the-evidence-in-development) · [Two recovery routes](RECOVERY_ROUTES.md)

| Stage | Milestones | What the developer can decide |
| --- | --- | --- |
| [Resolve open layout choices](#resolve-open-layout-choices) | 8–11, complete | Where to place Resume, how to present CSV guidance, where to enter search, and where to recover changed settings. |
| [Qualify more viewing and input conditions](#qualify-more-viewing-and-input-conditions) | 12–15, complete | Whether a control needs to move, become more legible, reflow differently or gain a better keyboard path. |
| [Test longer and less direct routes](#test-longer-and-less-direct-routes) | 16–19, complete | Which designs still work after an error, with a competing target, when feedback expires or when a search takes an unfamiliar route. |
| [Use the evidence in development](#use-the-evidence-in-development) | 20–22, complete | Which of several designs to keep, how to bring a task from another app, and whether a revision lost a required path. |
| [Compare two ways to reach the same recovery action](#compare-two-ways-to-reach-the-same-recovery-action) | 23–25, complete | Whether a second control preserves a required recovery or reduces the search needed to find it. |

### Compare two ways to reach the same recovery action

The two-button DeckLab layout preserved all four required default-text recoveries. The AuraDream decision retained native Restore for the measured 960-pixel lightbox. [Results and reproduction](RECOVERY_ROUTES.md) · [Qualification](VALIDATION.md#two-routes-to-the-same-recovery-action)

#### 23. Preserve both DeckLab Undo searches

At default text, native Undo recovered the draft under the outward search in both constrained profiles. Raising Undo by 300 CSS pixels recovered the draft under the top-to-bottom search in both profiles. Compare native Undo against keeping it and adding an identically labelled button at the measured raised position. Freeze both searches, the reference and narrow profiles, and the existing 40-look allowance. The default-text requirement is independent editor restoration on all four paths. Repeat at 125% text and include the full structured control at both sizes. If a search ends before Apply, cite its last step and leave discovery after Apply unresolved for that condition. [Earlier three-placement comparison](DESIGN_CHOICES.md)

#### 24. Test a second route to AuraDream Restore

Start with the lightbox open on a binned synthetic image. Compare native Restore with native Restore plus a second button at the measured upper-left placement. Use the existing default-text reference search and full structured control. Both former placements already recovered the image separately. First require the design to preserve that recovery, then compare paid looks to the first reading on runs that recovered. A tie gives no measured reason to add the button. [Earlier gallery comparison](VALIDATION.md#auradream-layout-comparisons)

#### 25. Give the developer a reproducible decision for each app

In both apps, measure that native stays in place. Independently click each claimed route in a reset fixture and check the original editor or gallery state. Use identical-layout repeats and a deliberately omitted second control to test qualification. The omitted control must fail the treatment check even when the policy can still finish through native. Keep treatment proof private and attribute policy readings to the measured controls in the projected view. Record the route actually activated, including the case where both controls were readable at the same step.

Produce a portable brief and machine-readable decisions from the saved comparisons. Link the first reading, accepted activation and independently verified recovery or last unsuccessful step. Report gains and losses for each required condition, and leave the difference in looks unset if either reading is missing. Open the moved brief offline and verify its citations against the projected traces. Record the commands, source pins, fixture qualification and measured design decisions in the validation notes.

### Resolve open layout choices

Milestones 8–11 retain their original questions and acceptance checks below. The measured decisions and limits are recorded in the [four-comparison validation record](VALIDATION.md#four-layout-choices-across-decklab-and-auradream).

#### 8. Place Resume where the interrupted action happened

In DeckLab the outward search dismissed the centered notice with four of its 40 looks left. The top-to-bottom search had nine left. Both missed Undo. Test whether placing **Resume at the previous Apply click** on the same blocking notice helps either search restore the editor. Keep native Undo fixed for this comparison. [Measured notice and return paths](VALIDATION.md#recovery-placement-after-an-interruption)

1. Use the saved native Undo traces to check the accounting. The outward search spent 13 looks through Apply, 23 on the notice and four after dismissal. Top-to-bottom spent 13, 18 and nine. Identify the projected steps bounding each phase in the new comparison and check that the three counts add to the episode total.
2. Compare centered Resume with the same 112 × 44 CSS-pixel button centered on the admitted Apply point. Use default text, pointer input and the existing full/coverage, reference/coverage and reference/top-to-bottom conditions. That is three matched pairs. Repeat the three native no-notice episodes separately as controls. The policy receives the ordinary projected notice in each interrupted episode.
3. In the trusted fixture, measure the declared button position, full-screen cover, actual dismissal point and survival of the same applied draft. An unchanged center in the requested moved treatment must fail qualification. Link the projected Apply, first Resume reading, dismissal, first Undo reading and restored editor or last unsuccessful step. Preserve a missed dismissal as its own outcome.

**Decision.** Prefer the moved Resume if it gains a verified recovery and loses none across the required conditions. Report opposing outcomes by search. If recoveries tie and a reference search recovers, keep the centered notice. If neither reference search recovers, report any looks saved finding Resume and leave the recovery decision open. Repeat with raised Undo as a separate follow-up only if testing the interaction would change the choice.

#### 9. Keep the CSV printing fields readable across a line break

With DeckLab's entry placement at default text, the full control saw the template but the reader failed to join `collector` and `number` across lines. At 125% it saw the phrase together. The reference policy had a different failure at default text and never identified the template. [CSV evidence and replay steps](VALIDATION.md#qualified-suite-on-30-november-2026)

Hold the entry placement and reader fixed. Compare the current wrap with keeping that field name together. Verify line boxes, wording, field order and template position, recording any consequential reflow. Cite the printing fields and template separately and verify the collection stays empty. Restore the wrap to reproduce the original case. Recommend the copy layout only for conditions where it improves verified guidance. A trial that ends before opening the sheet cannot answer the wrap question.

#### 10. Find the route into Commander search at enlarged text

At 125% the worker verified that raising the search field moved it 90 CSS px. In the native-layout traces both constrained policies exhausted their allowances without a pointer action in the empty editor. Compare the native **Build from my cards** button with the same button immediately below the editor heading. Keep the subsequent Find commanders action and search field fixed. [Commander suite results](VALIDATION.md#qualified-suite-on-30-november-2026) · [Task stages](../percept/browser_policy.py)

Qualify the button's displacement and ordinary click, then report opening the build options, reaching the search field, selecting the intended card and restoring the draft for default and enlarged text. Use a separate search-sheet-open control to check the downstream path. A gain confined to that control leaves the end-to-end recommendation open.

#### 11. Put setup recovery beside the changed composer field

AuraDream's reference policy used 32 of its 40 looks before loading the saved setup at step 33. It spent its remaining eight looks without reading Undo in either tested position. Compare the native control with the same Undo beside the changed prompt field. Keep the saved setup, original prompt and seed, wording and search policy fixed. [Saved-setup comparison](VALIDATION.md#auradream-layout-comparisons)

Measure the anchor after load and confirm that the ordinary button still operates. Require a projected Undo reading after load and an independent match to the original composer values with an empty generation queue. Retain the full structured success as a control. If both placements still go unread, link the final searches and leave the first-reading difference unset.

### Qualify more viewing and input conditions

The original experiment questions and acceptance checks below are retained with their [measured outcomes and reproduction commands](VALIDATION.md#viewing-and-input-conditions).

#### 12. Distinguish a covered label from a blocked click

The current sticky strip is opaque and intercepts pointer input. Build a scene that independently varies opacity and pointer interception over the same button. An opaque overlay can hide words while passing a click through. A transparent overlay can leave the words legible while receiving the click. [Current measurement limits](VALIDATION.md#measurement-limits)

Measure label intersection and the recipient of a real coordinate click independently. Use a trusted input probe for a location the constrained policy cannot acquire. Report readable words, whether the policy attempted activation, and verified state change. Restore the original scene and test a held-back offset before using these results to choose between moving a banner and changing its pointer handling.

#### 13. Measure text contrast on solid backgrounds

The original browser adapter supplied unknown contrast for captured text. Start with opaque text on uniform backgrounds and compare two otherwise identical status messages on opposite sides of one preset's contrast threshold. Derive the expected ratios independently from the planted colors and test equality at the threshold. [Browser projection](../percept/browser_adapter.py) · [Geometry and unknowns](../contracts/README.md#geometry-and-unknowns)

Require the constrained reader's paid looks and citations to agree with its declared contrast rule. A gradient or unresolved background must exercise the configured unknown path. Keep raw colors in trusted measurements. Then compare a single contrast change to a status label in an app fixture and check whether the policy can answer the task from what it read. Scope the finding to the tested rendering and profile.

#### 14. Separate the costs of width and text enlargement

AuraDream's gallery has a default 960 × 720 baseline where native Restore took the reference search three fewer looks. Run the same two placements at two declared widths and two text sizes. Keep height, input method, search and aperture preset fixed. A smaller viewport also changes the CSS-pixel extent of a viewport-relative aperture, so record its actual extent. [Gallery baseline](VALIDATION.md#auradream-layout-comparisons)

For each of the four renderings, verify actual viewport, font size, wrapping, clipping and hit-tested control position. Compare layouts within that rendering. Use comparisons at fixed width or fixed text size to explain any reversal. Report a failed rendering or treatment check as an unqualified cell. When both runs reach the lightbox and only one finds Restore, show the one-sided outcome and leave the first-reading difference unset.

#### 15. Qualify keyboard recovery in an application

The navigation scene exercises Tab, Shift+Tab, Escape, Enter and Space. The pinned DeckLab workflows have qualified pointer and focused typing paths. Port observed-focus navigation to one reversible app workflow, starting with opening the Commander sheet and returning to the initiating control. [Keyboard scene and app regressions](VALIDATION.md#pinned-decklab-regressions)

Compare native focus order with a single change that brings the search input earlier while preserving visual order. Record native focus movement, any viewport scroll, the visible focus evidence and the recipient of activation. Verify that closing the sheet restores focus and leaves the editor intact. A visually obscured focus indicator is a negative control for activation. Keep keyboard and pointer outcomes separate and require a paid look for newly exposed text on constrained profiles.

### Test longer and less direct routes

#### 16. Recover from an unsuccessful Commander query

Start both fixtures with the same mistyped search and empty result set. Compare the same no-results guidance beside the focused field and below the results. The current task establishes a successful query path and uses a coherent disposable inventory. Reuse its inventory and independently witnessed selection. [Commander task](../percept/decklab_tasks.py) · [Current search qualification](VALIDATION.md#commander-discovery-from-an-empty-editor)

First qualify correcting previously entered text through bounded input on an observed, focused field. Trace the no-match response, acquisition of the guidance, corrected query and intended selection. Check that a different card or an uncorrected query cannot satisfy completion and that the editor remains unsaved. Distinguish failure to read the cue from reading it and repeating the same query.

**Measured decision.** Keep the correction cue below the empty results for the reference search at default text. Both layouts supported selection in the full structured control. [Focused editing, controls and replay steps](VALIDATION.md#correcting-a-commander-search)

#### 17. Restore the right image from the gallery

The existing AuraDream task starts inside the lightbox on the intended binned image. Start this task in the gallery, with two distinguishable synthetic images in the bin and observable text identifying the requested one. Compare native bin entry with moving that entry beside the gallery heading. Fix Restore at its native location throughout. [Existing start and evaluator](../percept/auradream_tasks.py)

Verify the entry placement and cite the route into the bin, the observed identifying text and the Restore input. Pass only when the requested image returns and the other stays binned. Exercise the evaluator with a wrong-image restoration. Show where a search lost the path and retain the lightbox-start comparison as a separate diagnostic.

**Measured decision.** Moving Bin beside the heading saved the reference search two looks finding the entry. Neither placement produced an unassisted restoration. A separate guided control read the requested caption and restored the correct image on both layouts. [Gallery route, controls and replay steps](VALIDATION.md#finding-a-requested-image-from-the-gallery)

#### 18. Decide whether recovery feedback should persist

Build a controlled scene where an otherwise identical recovery cue either expires or stays until used. Give the fixture a deterministic clock and specify which actions advance it. Independently record when the cue appears, when it expires and whether recovery is still possible. A look count alone cannot establish display duration.

Probe immediately before, at and after expiry, including a delayed first look and an unchanged repeat. Separate a cue that expired before acquisition, one read while actionable, and a late click with no effect. Carry one verified timing condition into a disposable app task. Favor persistence if it preserves a verified recovery the timed cue loses under the declared schedule. Report the schedule with the decision.

**Measured decision.** Persist native Restore for a gallery return at 2001 ms. At 1998 ms both lifetimes allowed recovery. [Clock boundaries and gallery outcomes](VALIDATION.md#timing-the-recovery-cue)

#### 19. Check whether a design choice survives unfamiliar searches

Transfer the benchmark's cue-following policy to an app task, including its switch back to a sweep after an unproductive look. Freeze it alongside the existing searches. Before opening held-back fixtures, declare which outcome should survive a change in starting fixation, one paraphrase of the task, or one distractor. Vary one factor per comparison. [Existing searches and held-back benchmark](VALIDATION.md#perception-and-navigation-benchmark)

Use one recovery decision and one guidance or selection decision. Preserve all conditions, including policies that never reach the changed layout. Publish predicted and observed outcomes, citations for disagreements and any narrower scope the design advice now needs. If a policy is revised after a miss, assess the revision on a fresh held-back case.

**Measured decision.** Sixteen of 18 held-back pairs repeated the observed baseline outcomes. A corner start prevented both earlier successful Undo searches from reaching Apply. Only the native entry supported Commander selection under the outward search. [Frozen predictions, observed outcomes and replays](VALIDATION.md#testing-a-placement-under-unfamiliar-searches)

### Use the evidence in development

The original acceptance checks below are accompanied by three reproducible demonstrations. [Three Undo placements](DESIGN_CHOICES.md) · [External checklist task](EXTERNAL_APP.md) · [Review required paths](RELEASE_REVIEW.md)

#### 20. Choose among three designs from their saved comparisons

The suite has native, raised and row-adjacent Undo evidence. Let the developer specify required renderings, searches and the outcome to preserve, then generate one offline brief across the candidates. Match the native baseline, task, policy, budgets and input provenance before joining pairs. Show what each placement gains or loses and link the supporting and opposing steps. [Qualified comparisons](VALIDATION.md#qualified-suite-on-30-november-2026) · [Current pairwise reporting](../percept/suite_report.py)

Demonstrate the default-text decision with preserving outward recovery as the priority. Change the priority to preserving both search paths and show which requirement each measured layout misses. Include the pre-Apply narrow runs at 125%. Reorder candidates, remove a required condition and substitute an incompatible baseline. Order must leave the advice stable, while missing or mismatched evidence must limit it. Identify a missing direct comparison when it could settle the choice, or propose a new placement when every measured candidate loses a required path.

#### 21. Author a comparison from another application's checkout

Let an app owner supply a trusted local adapter and catalog alongside their application. The current registry explicitly names DeckLab and AuraDream. Define the smallest external registration that supports listing, preview, run, conformance and offline replay. Choose a third local app when a synthetic reset and independent evaluator are available. Use one reversible task such as correcting an invalid form. [Current registration and authoring workflow](ADAPTERS.md#connect-the-app-to-the-suite)

From clean checkouts, author a native/candidate pair, an unchanged control and an omitted-treatment control without editing the shared runner or viewer for that task. Demonstrate a false completion claim, a policy miss on a qualified fixture, and cleanup after interruption. Open the moved report with no app running. Record the app-specific code and setup the author still needed.

#### 22. Review a revision against the paths a release must preserve

Use the local history command and a named set of required tasks to generate a change-review result suitable for a developer or an optional CI job. Distinguish a lost required milestone, an unchanged outcome with different projected steps, a broken fixture and an incompatible budget or toolchain. The DeckLab repeat preserved all 76 verdicts while three projected traces changed. [Repeat evidence](VALIDATION.md#decklab-after-the-port) · [Existing revision and revert](VALIDATION.md#a-lost-restore-milestone-across-revisions)

Specify the exit behavior for each outcome and produce a machine-readable result and portable brief from the same evidence. Exercise an unchanged repeat, a compatible pair with a trace-only difference, the planted AuraDream loss and its revert. Exercise three inconclusive cases by omitting a requested treatment, leaving out a required task and changing the look budget in separate comparisons. Link the first divergence and the milestone that drives the decision, even if they occur at different steps. Verify that running the review preserves the accepted baseline and that a developer can explicitly accept a new one afterward.

### Optional extensions

- **Local model comparison.** The recorded model spent all 40 looks at its initial position on both Undo layouts. Qualify a control in which a model reaches the changed state, then freeze model settings, prompts, bounded context and action allowances before paired repeats. Report how many episodes reached the treatment alongside verified recovery. Reuse saved transcripts for offline replay. [Model baseline](VALIDATION.md#observation-only-llm-undo-experiment)
- **Participant comparison.** If participants become available, select one frozen decision, use counterbalanced fictional tasks and record correct outcomes, wrong turns and timeouts. Keep participant results separate from policy looks and fixture qualification. All planned releases above can be completed locally without a participant study. [Deferred pilot protocol](VALIDATION.md#deferred-human-validation-pilot)

## Release sequence

Milestones 1–7 are complete. Their original scope and acceptance cases follow.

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
