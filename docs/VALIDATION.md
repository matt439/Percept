# Validation notes

## Synthetic comparison

At seed 0, all six runs passed the private evaluator. This is one deterministic policy and two layouts, not six independent users.

| Field condition | Undo near status | Undo farther away |
| --- | ---: | ---: |
| Foveated reference | 2 looks | 21 looks |
| Narrow field | 4 looks | 32 looks |
| Full structured control | 0 looks | 0 looks |

In the synthetic task the first reading of Undo was the final deliberate look. The rule-based policy knows the task's visible action words but not the target locations. These measurements describe the policy and fixture. They do not establish human timing, clinical impairment, or the relative impact of UI layouts in production.

## Pinned DeckLab browser qualification

Supply a DeckLab checkout that already has the review tool's exact Node dependencies and a Python with its fixture dependencies. The command archives only tracked files from the pinned commit; it does not check out a branch or modify the working copy. It starts an owned, separate fixture and disposable browser context, records no screenshot, and has no live household database access. The dry-run API and separately suppressed telemetry are kept distinct from writes.

From Percept on MattPC:

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\decklab-check
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --policy full --output artifacts\decklab-full
```

For an independent trial use a new output directory and `--policy reference` or `--policy narrow`. Every episode starts at the same seeded Marwyn preview. The scripted qualification and policy are separate paths:

- The browser qualifier verifies **98 open slots** from measured DOM word ranges and clicks each control by its actual CSS coordinate. It checks that temporary application and Undo restore the original editor title and card lists, and that no persistent write is requested.
- The policy gets the projected visual observations only and asks the broker to perform bounded point clicks. Its completion claim is checked separately against editor state and the task answer. The full-structured condition relaxes the field but still has schema and projection caps.
- A successful process exit confirms isolation, evidence, and clean disposal; it does not imply the policy passed. Read the separate `policy.evaluation` and `policy.metrics` in `percept-qualification/summary.json`. `policy-trace.json` contains the projected views, actions and receipts. Raw preview/apply/restore captures are separate private evidence and should not be given to a policy.
- Within the open dialog or main editor, the extractor checks viewport bounds and hit-tests each word at its centre. When a word crosses a possible horizontal overflow boundary, it also tests the affected end on the same midline. Glyph visibility, complex backgrounds and assistive-technology output remain unmeasured. The viewport shape and reading limits are engineering settings.

## Paired browser layout experiment

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\decklab-pair
```

The matrix starts six independent fixtures. It verifies the pinned source, cleanup, absence of image artifacts and persistent writes, stable input hashes, and measured Undo displacement. The only treatment is a fixture-local 300 CSS-pixel upward translation of the original Undo node after apply. It does not change its text, width, handler, or the other controls' layout. The treatments use identical rules, starting fixation, seed and 40-look budget; the policy is not told the treatment or the DOM selector. In this prototype, arithmetic differences are withheld when an Undo read is censored.

Final regression results from `artifacts/layout-pair-verified/matrix.json`:

| Profile | Native: looks / outcome | Raised: looks / outcome |
| --- | --- | --- |
| Full structured control | 0 / pass | 0 / pass |
| Foveated reference | 15 / pass | 40 / did not locate Undo |
| Narrow field | 20 / pass | 40 / did not locate Undo |

All six read the correct 98 open slots with observed evidence and applied the draft. All six fixtures disposed cleanly without writes or screenshots. The native Undo box started at y=744; raised at y=444. The constrained scanner begins reorienting from the preview action near the footer. The result shows sensitivity to this policy's search and the distance from its last fixation; it does not show that a real user prefers a footer. Before bounded cue selection and broad coverage were added, the constrained policy ran out of looks even on the native layout. The first successful browser matrix used 13 and 18 looks on native; separating rendered lines and verifying the geometry of the wrap changed those totals without changing the pass/miss pattern.

### Undo scan strategy comparison

Both strategies read the preview and apply the draft using the existing policy. After apply, `coverage` alternates between its fixation-relative sweep and observed cues. `top-to-bottom` visits the same grid points in fixed row-major order, starting at the top left. Row fractions are .06, .19, .32, .45, .58, .71, .84, and .94 of viewport height. Column fractions are .125, .31, .50, .69, and .875 of viewport width. The sweep takes its look points from viewport dimensions and visit history. Both strategies click a readable, permitted Undo control as soon as they observe it.

Run both native and raised Undo for all three profiles, each in a fresh fixture. Use seed 0, the existing 40-look episode budget, and the same evaluator. Record whether Undo was read, the episode look count at first reading, total looks, and whether the original draft was restored. If either layout never reveals Undo, leave the paired difference in looks to first reading unset.

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --scan-strategy coverage --output artifacts\undo-scan-coverage
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --scan-strategy top-to-bottom --output artifacts\undo-scan-top-to-bottom
```

Results from `artifacts/undo-scan-coverage/matrix.json` and `artifacts/undo-scan-top-to-bottom/matrix.json`. Each cell gives total episode looks and the outcome. A pass required reading Undo and restoring the draft.

| Strategy | Profile | Native Undo | Raised Undo |
| --- | --- | --- | --- |
| Coverage | Full structured control | 0 / pass | 0 / pass |
| Coverage | Foveated reference | 15 / pass | 40 / Undo unread |
| Coverage | Narrow field | 20 / pass | 40 / Undo unread |
| Top to bottom | Full structured control | 0 / pass | 0 / pass |
| Top to bottom | Foveated reference | 40 / Undo unread | 34 / pass |
| Top to bottom | Narrow field | 40 / Undo unread | 35 / pass |

All 12 episodes qualified. For each profile, the actions through applying the draft matched across both layouts and strategies. The reference profile spent 13 looks before applying and the narrow profile spent 14. Under the top-to-bottom sweep, both reached raised Undo within the remaining budget and exhausted it before reaching native Undo. The layout with successful recovery changed with the scan order for both constrained profiles.

## Second workflow: empty Collection CSV guidance

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task csv-guidance --output artifacts\csv-guide
```

Run all three observation-policy conditions in fresh fixtures:

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task csv-guidance --output artifacts\csv-matrix
```

The scripted baseline and live policy both start at an empty Collection. The policy finds **Add cards**, opens **Import a list**, expands the CSV help, and reports **set code**, **collector number** and whether it found the blank template control. It reports separately cited text for the two fields and for the template. The evaluator verifies those observations against the actual open disclosure and the template's current measured visibility. The template is never clicked; the trusted wrapper closes the sheet after the episode and checks the original empty view. It verifies no file picker, downloads, persistent writes or screenshots. A qualified matrix means the evidence and isolation checks passed, not that every policy succeeded.

The actor can issue a bounded wheel only at a point within an observed region. Actual browser input moves a nested sheet or the root as appropriate. The broker tracks scroll offsets privately, invalidates acquired text when the scene changes, and does not reveal a new label to a constrained profile until a charged look. A blocked or exhausted wheel is recorded separately from real movement. Long labels can be read from a visible edge, without admitting their remaining text or the rest of the control as a click target. The CSV policy uses a leading-edge/fold scan and can reassemble short adjacent or wrapped fragments, with each observed piece cited. These heuristics are task-informed, not a general purpose reader.

In `artifacts/csv-matrix-verified/matrix.json`, all three profiles passed in independently qualified fixtures:

| Profile | Looks | Wheel attempts / actual moves |
| --- | ---: | ---: |
| Full structured control | 0 | 1 / 1 |
| Foveated reference | 21 | 1 / 1 |
| Narrow field | 35 | 2 / 1 |

## Commander discovery from an empty editor

```powershell
python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task commander-discovery --policy reference --output artifacts\commander-reference
```

Use `--policy full` with a fresh output directory for the full structured control. The fixture starts at an empty Commander editor. Its synthetic inventory has one available Marwyn and one available Llanowar Elves. Case-insensitive substring search collapses whitespace and returns only eligible commanders. Qualification checks mixed case, extra whitespace, partial names, an unmatched query, and agreement between candidate availability and the one-card draft. The original preview smoke has its own routes and starts at the prepared draft.

The policy finds the Commander search field in the visual projection and issues `type_text` for the current observed focus. This workflow admits 1–64 printable characters for the focused search input. The broker rejects unfocused or stale attempts and the browser checks that the same observed field still holds focus immediately before typing. In the reference trace, the passive refresh after typing exposed no candidate text. The first reading of the result followed a charged look.

| Profile | Fixture qualified and cleaned up | Independent policy verdict | Looks | Actions |
| --- | --- | --- | ---: | ---: |
| Full structured control | Yes | Passed | 0 | 9 |
| Foveated reference | Yes | Passed | 27 | 36 |

The evaluator verified the matching query and Marwyn selection, the evidence-backed answer of **98 open slots**, temporary draft application with the two expected cards, and restoration of the original editor by Undo. Both runs recorded zero action errors, no Create activation, no persistent writes, and no screenshots. The evidence is in `artifacts/commander-full-scan-final` and `artifacts/commander-reference-scan-04`.

## Observation-only LLM Undo experiment

Supply a local `llama-server` with the model exposed on an explicit IPv4 loopback port. Pass the same alias to `--model`. If the server uses bearer authentication, provide the key to the launcher as `PERCEPT_LLM_API_KEY`.

The reference run uses llama.cpp build 11206 (`2b129ccfa`) and `Qwen3.5-4B-Q8_0.gguf` (SHA-256 `1b19cef95f45262988c3a82319cc0018022ef4a930ee11182425023587cd2ca5`). The CPU server used one slot, an 8,192-token context, eight generation threads, 12 prompt processing threads, and no GPU offloading. Every model turn used seed 0 with thinking disabled. With `$serverPath` and `$modelPath` set to the local executable and GGUF file, the equivalent server command is:

```powershell
& $serverPath -m $modelPath --alias qwen3.5-4b-q8_0 --host 127.0.0.1 --port 8080 --no-ui --offline -c 8192 -np 1 --jinja --device none --gpu-layers 0 --no-kv-offload --fit off --reasoning off --reasoning-budget 0 --threads 8 --threads-batch 12
```

```powershell
python -m percept.matrix --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --policy-engine llm --profile reference --model qwen3.5-4b-q8_0 --endpoint http://127.0.0.1:8080 --temperature 0 --timeout 60 --max-output-tokens 512 --output artifacts\undo-llm-reference
```

Each model turn receives the same task, its current projected view, the last sanitized receipt, up to eight retained text observations, and the last three actions and receipts. The subprocess uses fresh messages for every turn. The trusted broker validates each submission and the private DeckLab evaluator checks the answer, application and restoration. The matrix verifies independent fixture disposal, matched starting previews and protocol, stable input hashes, and the 300 CSS-pixel Undo displacement. If an episode never applies the draft, the worker can measure the displacement after the policy stops by replaying the scripted path privately. The policy verdict and metrics are recorded before that proof.

| Undo layout | Fixture qualified and cleaned up | Total looks | First reading of Undo | Independent policy verdict |
| --- | --- | ---: | --- | --- |
| Native | Yes | 40 | Unread | Missed before applying the draft |
| Raised | Yes | 40 | Unread | Missed before applying the draft |

Both runs started from byte-identical previews at fixation `(196.5, 426)` in the 393 × 852 CSS-pixel viewport. The model proposed all 60 actions as looks at that same point. The broker admitted 40 looks and rejected the last 20 after the look budget ran out. The private replay verified Undo at y=744 in the native layout and y=444 in the raised layout. Both runs ended before the model encountered Undo, so the paired difference in looks to first reading is unset. Both fixtures recorded clean disposal, no persistent writes, and no screenshots.

The verified results are in `artifacts/undo-llm-qwen35-reference-001/matrix-reviewed.json`. The original `matrix.json` rejected the settings comparison because DeckLab redacted the loopback URL in its summary. The corrected reporter verifies the requested endpoint against the saved trusted policy traces. The reviewed report preserves the original run fingerprints and records the reporting code hash separately.

## Offline Undo design brief

Generate a standalone HTML brief from the saved matrices and their run directories. Open the result locally and follow the step links to inspect the projected observations and action receipts behind the recommendation. The command uses the existing files on disk and starts no browser or model. Keep each matrix beside its run directories so the report can verify the evidence for each pair.

```powershell
python -m percept.report artifacts/undo-scan-coverage/matrix.json artifacts/undo-scan-top-to-bottom/matrix.json artifacts/undo-llm-qwen35-reference-001/matrix-reviewed.json --output artifacts/undo-design-brief.html
```

On a clean checkout, use the pinned fixture prerequisites and the [two deterministic matrix commands](#undo-scan-strategy-comparison) to recreate the first two inputs. These suffice for the deterministic recommendation. To generate the optional model section with fresh evidence, use the [local LLM instructions](#observation-only-llm-undo-experiment) and supply the resulting `artifacts/undo-llm-reference/matrix.json` as the third input. Use a fresh filename when regenerating the brief.

The saved inputs qualified as seven pairs. The four constrained deterministic pairs had one unread layout each, so the brief left those first-reading differences unset. Both full structured pairs had zero differences. The model pair qualified for its fixture and placement checks, and its recorded steps show that both episodes ended before Apply. Offline regression tests also cover zero displacement, omitted treatment evidence in a constrained pair, and a separate control labelled Undo.

## Undo beside the changed Marwyn row

Compare native Undo with Undo beside the added Marwyn row in separate default and enlarged-text renderings. Use the same Marwyn preview, viewport, task, policies, profiles and budgets within each pair. The four matrices each start six disposable fixtures. Run the commands with a fresh output root.

```powershell
$decklab = 'C:\Projects\DeckLab'
$fixturePython = 'C:\Projects\DeckLab\.venv\Scripts\python.exe'
$evidence = 'artifacts\undo-row-comparison'
foreach ($rendering in @('default', 'enlarged')) {
    foreach ($strategy in @('coverage', 'top-to-bottom')) {
        python -m percept.matrix --decklab $decklab --fixture-python $fixturePython `
            --candidate row-undo --rendering $rendering --scan-strategy $strategy `
            --output "$evidence\$rendering-$strategy"
        if ($LASTEXITCODE) { throw "Matrix qualification failed for $rendering with $strategy" }
    }
}
$matrices = @(Get-ChildItem -LiteralPath $evidence -Directory | ForEach-Object {
    Join-Path $_.FullName 'matrix.json'
})
python -m percept.report @matrices --output "$evidence\brief.html"
```

The brief evaluates each rendering separately. Favor the candidate if it adds at least one verified recovery and preserves every existing recovery, with all required pairs qualified and reaching Apply. A first-reading difference requires both runs to read the target after Apply. See the [first release criteria](ROADMAP.md#2-use-it-for-one-new-design-decision).

The enlarged setting uses 125% CSS root font size at the same 393 × 852 CSS-pixel viewport and device pixel ratio of 2. The browser measures both settings against the same open preview. The root font grew from 16 to 20 CSS px and the Apply label from 15 to 18.75 CSS px. The preview explanation wrapped from four to five lines. The `98 open slots` phrase grew from 16 to 20 CSS px, moved down about 132 CSS px and occupied one line instead of two. The measured preview ranges were within the viewport and their overflow clipping bounds. The [November 30 rerun](#undo-placement-after-qualifying-status-reading) repeated this comparison with a policy that can cite two overlapping text fragments on that line.

The fixture moves the original Undo control beside the Marwyn name, with an 8 CSS-pixel gap, after Apply. The trusted geometry records the control and row bounds. Each scripted placement check clicked the moved button at its measured point and verified the original editor state after Undo.

### Results

All 24 fixtures qualified across the four matrices in `artifacts/undo-row-comparison`. All 12 pairs matched their declared starting conditions, rendering, policy settings and budgets. Input hashes matched across the four matrices. All fixtures removed their temporary data, recorded no persistent writes, and produced no screenshots. The table reports the independently verified policy outcomes. The look counts are cumulative within an episode.

| Rendering | Search | Profile | Native Undo | Undo beside Marwyn |
| --- | --- | --- | --- | --- |
| Default | Outward from Apply | Full structured | 0 looks, restored | 0 looks, restored |
| Default | Outward from Apply | Foveated reference | 15 looks, restored | 40 looks, Undo unread |
| Default | Outward from Apply | Narrow field | 20 looks, restored | 40 looks, Undo unread |
| Default | Top to bottom | Full structured | 0 looks, restored | 0 looks, restored |
| Default | Top to bottom | Foveated reference and narrow field | 40 looks, Undo unread | 40 looks, Undo unread |
| Enlarged | Both searches | Full structured | 0 looks, restored | 0 looks, restored |
| Enlarged | Both searches | Foveated reference and narrow field | 40 looks, ended before Apply | 40 looks, ended before Apply |

**Keep native Undo at default text.** The row placement lost both constrained recoveries for the search that starts near Apply and added none. In the foveated reference coverage pair, native Undo was first read and clicked at replay step 17. With Undo beside Marwyn, the policy reached step 42 with its look budget exhausted and Undo unread. The paired difference in looks to first reading is defined only for the full structured control, where it is zero.

**The enlarged-text placement decision is inconclusive.** The full structured control recovered on both layouts. The constrained policies stopped before Apply on both. In the foveated reference replay, steps 12 and 30 show `slots (38` and `98 open` at the same line height in separate observations. The policy requires the complete phrase or a supported cross-line join for the status answer, so those observations never satisfied its Apply prerequisite. The narrow condition acquired only a fragment of the status. The private fixture proof still verified geometry and restoration in a separate replay after each pre-Apply policy stop.

## Enlarged status reading benchmark

Run the standalone scene with the same Chrome and pinned Playwright dependency used for DeckLab. Choose a new output directory. The scene runs in an offline browser context and uses the DeckLab word-range extractor, the normal episode projection and the production status reader. Prescribed look points make text acquisition repeatable independently of search strategy.

```powershell
python -m percept.reading_benchmark --decklab C:\Projects\DeckLab --output artifacts\status-reading-benchmark
```

Both scenes qualified at 393 × 852 CSS px, DPR 2, with the root and status text enlarged from 16 to 20 CSS px. In the continuous phrase, the rendered bounds at y=551 extended from x=68.00 to 89.56 for `98`, 95.03 to 140.30 for `open`, and 145.77 to 186.09 for `slots`. The other scene split the labels with a visible divider on the same line. Chrome 158.0.8127.37 and playwright-core 1.65.0 produced the results in `artifacts/status-reading-benchmark-002`. The directory contains trusted geometry in `captures.json`, policy-visible steps in `projected-traces.json` and the independent verdicts in `summary.json`.

| Paid look (CSS px) | Continuous phrase | Separate labels |
| --- | --- | --- |
| (196, 536) | `slots (38` | `slots (38` |
| (120, 536) | `98 open` | `98 open` |
| (145, 536) | `open slots` in one region | `open` and `slots` in separate regions |

All eight trials met their expected outcomes. The reference policy reported 98 for the continuous phrase after three paid looks in each prescribed order. It cited two distinct views with overlapping text on the same line, including the order that read `open slots` before `98 open`. It left the answer unset for the divided labels. The full structured control read the continuous phrase in its initial projection and left the divided labels unanswered.

For an independent check, a scripted stop claimed 98 using two valid references to the divided labels. The broker accepted the references and the evaluator rejected the claim. The evaluator checks that the cited words occupy consecutive token positions in one source text node in the same scene revision. This also supports a line wrap within that node. A phrase split by inline markup across text nodes is outside this check. Node identity and token indices stay in trusted evidence.

## Clipped status qualifier at 125% text

The status-reading command above also tests whether the policy can support the answer 98 when a horizontal clip cuts through `slots`. The browser captures the intact line, applies the clip, then removes it. The evaluator compares the three renderings at the same viewport and text size. It checks the rendered word ranges against the clipping boundary separately from checking the policy's citations.

Both constrained profiles use the same three prescribed looks at y=536 CSS px, in order at x=104, 167 and 145. The full structured control reads its initial projection. These points and the expected chunks were fixed against the earlier intact capture. The reversal check compares the complete projected trace and the independent verdict with that profile's intact run.

The raw word ranges stayed fixed at y=551. `98` occupied x=68.00–89.56, `open` x=95.03–140.30 and `slots` x=145.77–186.09 CSS px. Setting the frame's horizontal overflow to `clip` put the right edge at x=176.00. This left 30.23 of the qualifier's 40.33 CSS px visible, including its centre. The earlier centre-only extractor admitted the whole word on this same clipped scene. The updated capture admitted only `98 open`. Removing the clip made all seven words visible again.

| Profile | Intact | Clipped | Restored |
| --- | --- | --- | --- |
| Reference, 3 looks | Verified 98 from `98 open` and `open slots` | Read `98 open` and later `open`. No answer | Same citations and verified 98 |
| Narrow, 3 looks | Read `98 open` and later `slots`. No answer | Read only `98 open`. No answer | Same separate fragments, no answer |
| Full structured, 0 looks | Verified 98 from the whole line | Read only `98 open`. No answer | Same whole-line citation and verified 98 |

The narrow profile lost an observation when the qualifier was clipped. Its answer stayed unset in all three renderings because even the intact `open slots` spanned 91.06 CSS px, wider than its 78.60 CSS-pixel aperture. This scene measures whole-word acquisition under one untransformed rectangular clip. The enlarged-text Undo placement decision remains open.

On November 30, 2026, Chrome 158.0.8127.37 and pinned playwright-core 1.65.0 qualified the fixture. All nine policy trials met their expected outcomes, and all three profiles reproduced their intact traces and independent verdicts after restoration. The eight existing continuous-phrase and divided-label trials also passed, and the evaluator rejected the scripted false claim. The offline run saved three JSON files in `artifacts/clipped-status-20261130-benchmark-02`. Inspect `captures.json` for measured word ranges, `projected-traces.json` for paid looks and `summary.json` for citations and verdicts under `clipping_comparison`.

The three pinned DeckLab regression fixtures qualified with the updated extractor. The independent reference policy verified enlarged Marwyn recovery in 20 looks, CSV guidance in 21, and Commander discovery and recovery in 27. Each fixture closed its browser, removed its temporary data, and recorded zero screenshots and persistent writes. Their evidence directories are `artifacts/clipped-status-20261130-marwyn-02`, `artifacts/clipped-status-20261130-csv-02` and `artifacts/clipped-status-20261130-commander-02`.

## Undo placement after qualifying status reading

On November 30, 2026, the enlarged native reference control independently verified 98, temporary Apply and restoration in 20 looks. In its trace, steps 13 and 14 supplied `98 open` and `open slots`, step 16 activated Apply, and step 22 activated Undo. Evidence is in `artifacts/reading-control-20261130-01`.

The [four matrix commands](#undo-beside-the-changed-marwyn-row) were repeated with the same revised policy at both text sizes and a fresh output root, `artifacts/undo-reading-20261130`. All 24 fixtures qualified. All 12 pairs matched starting conditions and verified the layout treatment. Input hashes matched across all four matrices. Each fixture disposed of its temporary data, with zero persistent writes or screenshots. The table gives independent policy outcomes and total episode looks.

| Rendering | Search | Profile | Native Undo | Undo beside Marwyn |
| --- | --- | --- | --- | --- |
| Both sizes | Both searches | Full structured | 0, restored | 0, restored |
| Default | Outward from Apply | Reference / narrow | 15 / 20, restored | 40 each, Undo unread |
| Default | Top to bottom | Reference / narrow | 40 each, Undo unread | 40 each, Undo unread |
| 125% | Outward from Apply | Reference | 20, restored | 40, Undo unread |
| 125% | Top to bottom | Reference | 40, Undo unread | 40, Undo unread |
| 125% | Both searches | Narrow | 40, ended before Apply | 40, ended before Apply |

**Keep native Undo at default text.** Moving it beside Marwyn again lost both constrained recoveries in the outward search and added none. **At 125%, the outward reference search favors native Undo.** Both placements reached Apply at step 16. The native policy read Undo and restored the editor at step 22. The row-placement policy exhausted its budget without reading Undo. The paired difference in looks to first reading is zero for the full controls and unset for every constrained pair.

The overall 125% decision remains inconclusive under the predeclared rule that all required pairs must reach Apply. The enlarged narrow trace read `98 open` and later `slots` in separate views. At 78.60 CSS px wide, its aperture could not fit the 92.66 CSS px span of `open slots` in this preview. Open `undo-design-brief.html` in the new output root for the recommendation and its links to `undo-replay.html`. To regenerate them from the matrices, use the [offline replay commands](#offline-undo-replay).

The reference-profile CSV and Commander regression fixtures both qualified and the independent evaluators passed, using 21 and 27 looks respectively. Their evidence is in `artifacts/reading-csv-regression-20261130` and `artifacts/reading-commander-regression-20261130`.

## Offline Undo replay

Use the same saved matrices to generate a versioned replay bundle, a standalone viewer and a brief whose step links open the viewer. `$matrices` and `$evidence` can come from the commands above. To replay the earlier raised comparison and saved model episode as well, add the three paths from the [original brief command](#offline-undo-design-brief) to `$matrices` before exporting.

```powershell
python -m percept.replay bundle @matrices --output "$evidence\undo-replay.json"
python -m percept.replay render "$evidence\undo-replay.json" --output "$evidence\undo-replay.html"
python -m percept.report @matrices --replay-viewer "$evidence\undo-replay.html" `
    --output "$evidence\undo-design-brief.html"
```

Open `undo-replay.html` locally to compare the views, actions and receipts around verified Apply. The replay includes projected data and separately marked evaluator milestones. It works as a standalone file. Keep the brief and viewer alongside one another when moving both, so the relative step links continue to resolve. The JSON bundle can also regenerate the viewer from another checkout. Use `--findings <path>` with `render` to preload exported findings.

In the default foveated coverage pair, use **First Undo observation** to inspect native Undo at step 17 alongside the row placement at the same point after Apply. The last step in the row placement shows budget exhaustion with the target unread. For the saved model pair, Apply is unknown and the viewer aligns the runs from the episode start. Its last step shows a rejected look after the budget had run out. Enter a note at any paired step and use **Export findings** to save the step links. **Import findings** restores them in a copy of the same viewer.

## Deferred human validation pilot

This outline preserves the original idea in case an opportunity arises. Participant sessions are optional. The [current roadmap](ROADMAP.md) can be completed entirely with local fixtures, policies and trace review.

Freeze the layouts, tasks, stop criteria, and two different deterministic scan strategies before a small human pilot. For Undo, give participants only the task, not the button label's position; use two matched fictional drafts and counterbalance layout order and which draft goes with each layout. For Collection, ask participants to explain which two printing fields they need and point to the blank template without downloading it. Record correct answers, verified recovery, wrong turns and timeouts separately. Only count human fixations if actually measured; policy looks are not human seconds. Treat discrepancies as results: a placement could be hard for this scanner and easy for participants. Use early sessions to fix protocol ambiguities, not to tune the scanner and then score it on the same data. No human validation has been run. The presets are uncalibrated engineering conditions, not simulations of a diagnosis.
