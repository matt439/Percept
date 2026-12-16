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
- Within the open dialog or main editor, the extractor checks viewport bounds and hit-tests each word at its centre. It also tests the affected end at a possible horizontal overflow boundary and checks both midline ends for an intercepting sticky or fixed element. Glyph visibility, complex backgrounds and assistive-technology output remain unmeasured. The viewport shape and reading limits are engineering settings.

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

## Perception and navigation benchmark

From the repository root, run the benchmark against the Playwright version in the pinned DeckLab lockfile. Use a new output directory. Pass `--browser <executable>` to select a local Chromium installation. The scenes run offline in disposable contexts using HTML and synthetic state supplied by Percept.

```powershell
python -m percept.benchmark --decklab C:\Projects\DeckLab --output artifacts\perception-navigation
```

Open `index.html` in the output directory. The first table compares original, changed and restored outcomes. Follow a fixture link and a cited step to inspect the actual projected view and receipt. Previous and next step links stay inside the HTML file when it moves. Each component also writes its policy-facing steps in `projected-traces.json`, its checks and independent evaluations in `summary.json`, and separate trusted browser measurements.

The runner writes `frozen-inputs.json` before the first scene, including source and preset hashes, the browser dependency pin, and the predicted result for the held-back strip position. It checks those hashes after running the development cases and again after the held-back comparison. `--development-only` runs the controls without opening the held-back scene. The complete command returns a nonzero exit code for failed qualification, inconsistent policy evidence or changed inputs. A measured policy failure, such as a verified inability to recover, can be an expected benchmark result.

### Qualified comparisons on 30 November 2026

All six components qualified in `artifacts/percept-benchmark-20261130` with Chrome 158.0.8127.37, Playwright 1.65.0, Node v24.14.0 and Python 3.14.2. The first run's frozen manifest had SHA-256 `46b725be8d299b35ee39f364264d14c10320b4478ca78300cda9bca334b29d5f`. The reference, narrow and full controls used the same policy across each layout comparison. A full control can read immediately within its projection limits.

| Planted change | What changed in the episode | What reversal established |
| --- | --- | --- |
| Clip the end of `slots` at 125% text | The reference and full policies lost the evidence to answer 98. The narrow policy lost the word too, but its original aperture already prevented a supported answer. | All three original projections, actions, receipts and evaluations returned. |
| Move a sticky strip over the middle of Undo | It covered 58.3% of the button and all of `change` in `Undo change`. All three policies read `Undo` but had no permitted button to click. An independent click at (200, 300) actually hit the strip. | Removing the strip restored the original traces and verified recovery for all three. |
| Put a detour in the disclosure's Tab order | Reference keyboard recovery took three forward Tabs and five looks, up from two Tabs and four looks. The full keyboard control took the extra Tab and used zero looks. Both pointer traces matched their originals. | All 12 navigation policy episodes restored the edit and closed the dialog. The four restored-layout traces matched their originals exactly. |
| Shift the strip away from the click point (held back) | It covered 22.2% of the button and 9.0% of the word `change`. The reference and full policies lost that word but recovered. The narrow policy missed the visual change because it already read only `Undo`. The independent center click reached the button. | Removing the offset strip reproduced the three original traces and evaluations. |

The independent keyboard probe used forward and backward Tab, Space, Enter and Escape. Scrolling the disclosure hid the active Review control and the broker rejected Enter before browser dispatch. Scrolling back exposed the focus outline. Escape closed the native dialog and returned focus to Review. Browser events recorded the actual key and modifier. Constrained policies needed a paid look to read newly focused text.

**Rendering and acquisition.** A seven-word label occupied one line at a 660 CSS-pixel viewport, wrapped to two at 330, and returned to one when restored. At 16 CSS px, the reference policy read all five words of `We can see it now` on its first look. The short-reading profile read three words then five across two looks. The narrow profile acquired only `can see it` and the 18-pixel threshold suppressed the label. Across ten trials, visually identical Apply buttons produced the same observations through the requested click. Only the working button changed Ready to Saved. Full structured saw the changed status on refresh, while each constrained profile needed its next paid look. The evaluator checked the final state and the observed word supporting the answer.

**Search and interruption.** The thirty search episodes held the budget at ten looks and 24 actions. From the center, coverage recovered only with Undo beside Apply and top-to-bottom recovered only with upper Undo. The cue-following policy recovered both, reading Undo after two and four looks respectively. The report links the upper-layout step where an unproductive cue led it back to the sweep. Alternate wording reproduced these outcomes. Moving the starting fixation to the upper corner caused all six episodes to end before Apply. Interrupting after one paid look preserved the baseline recovery pattern. Interrupting after two removed the top-to-bottom policy's upper-layout recovery. Across the 15 matched pairs, the first-read difference remains unset wherever either policy missed Undo.

**Repeat and replay.** A second complete run in `artifacts/percept-benchmark-20261130-repeat` reproduced all 93 projected trial and probe traces, all six component summaries and the standalone HTML byte for byte. Both manifests matched all 29 current input hashes. A browser check opened a moved copy of the report by itself, checked all 1,582 internal links, and stepped backward and forward from the held-back reference finding. Its only request was for the local HTML file.

### Pinned DeckLab regressions

The enlarged Marwyn coverage matrix, native CSV matrix and Commander full/reference runs used fresh disposable fixtures under `artifacts/navigation-decklab-20261130-02`. All 11 qualified at the [pinned DeckLab revision](#pinned-decklab-browser-qualification). Each closed its browser and removed its temporary data with zero screenshots and persistent writes. The independent policy evaluator verified eight task completions. The three misses matched their earlier qualified runs.

| Workflow | Full structured | Reference | Narrow |
| --- | --- | --- | --- |
| Marwyn at 125%, native / row Undo | Both recovered with 0 looks | Native recovered in 20. Row exhausted 40 after Apply | Both exhausted 40 before Apply |
| CSV guidance | Verified in 0 looks | Verified in 21 | Verified in 35 |
| Commander discovery | Verified in 0 looks | Verified in 27 | Outside this regression run |

All three Marwyn pairs matched starting conditions and qualified the placement after Apply with independent controls. The paired first-read differences were zero for full structured and unset for reference and narrow. The CSV and Marwyn matrices retained stable input hashes. Commander retained observed-focus typing in both profiles. The opted-in keyboard benchmark supplied the new key chords. These DeckLab runs offered none.

### Measurement limits

The original sticky-cover fixture uses an opaque, pointer-intercepting rectangle. Its extractor samples a word at its midline center and checks its ends for an intercepting sticky or fixed element. The independent fixture measures rectangle intersections and records the recipient of a real pointer event. The [later overlay experiment](#viewing-and-input-conditions) crosses opacity with pointer interception. Each result applies to its declared paint model, word geometry and click point. The keyboard fixture uses a painted solid inset outline whose sampled points must reach the projection before the policy can activate the focused control. Other focus styles require their own controls.

The task wording comparison uses two prompts recognized by the deterministic policy's small declared vocabulary. The interruption is a temporary modal presented after a specified paid look. The settings and results describe these policies on this browser. Participant evidence remains [deferred](#deferred-human-validation-pilot).

## DeckLab experiment suite

List scenarios or preview exactly which pairs will run. Each pair uses two independently started fixtures at the [pinned DeckLab revision](#pinned-decklab-browser-qualification). The default selection compares Undo beside the changed row, CSV guidance at the import entry, and Commander search above the instructions. Select `raised-undo` to compare a second Undo candidate with the same native baseline. The two authoring controls use the full structured profile at default text unless another condition is selected.

```powershell
python -m percept.suite list
python -m percept.suite preview --scenario commander-discovery --profile reference
python -m percept.suite run --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --scenario undo-recovery --scenario raised-undo --scenario csv-guidance --scenario commander-discovery --controls --jobs 4 --output artifacts\decklab-suite
python -m percept.suite replay artifacts\decklab-suite\matrix.json --output artifacts\decklab-suite-replay
```

Use fresh output directories. `run` produces `matrix.json` and `replay/index.html`. To regenerate the HTML, keep the matrix and each episode's `percept-qualification/policy-trace.json` and `summary.json` at their original relative paths. The exporter verifies the trace hash, independent verdict and step citations. The resulting HTML can be moved or opened offline on its own. Its step links expose the exact projected words, action and receipt. The episode directories contain additional trusted measurements and raw captures and are intended for local inspection.

For each rendering, the design priority is to preserve a verified completion and gain one where possible. Compare candidates within the same profile and strategy. Give conditional advice if different strategies favor different placements. A policy that stops before the changed screen gives no evidence about discovering the target there. A paired difference in looks requires a supported reading in both episodes.

### Authoring a comparison

In [the task catalog](../percept/suite_tasks.py), define the starting state, goal, candidate layouts, available conditions, permitted actions and evidence required for success. The policy operates on projected observations. The browser fixture owns the ordinary input, independent evaluation and measured placement. Each task's [evidence function](../percept/suite_evidence.py) links its milestones to the projected steps. Commander uses the shared matrix and viewer through these definitions, its search policy and its [private placement hook](../percept/commander_treatment.cjs).

Use `--scenario unchanged-control` to compare two fresh native CSV fixtures. Use `--scenario broken-fixture` to request the entry placement while deliberately leaving the native layout in place. The runner evaluates the policy and measures the placement independently. A successful task on the broken example can therefore have an unqualified fixture and an inconclusive layout verdict.

### Qualified suite on 30 November 2026

The full command above produced 38 pairs in `artifacts/decklab-suite-20261130-02` on Chrome 158.0.8127.37 and pinned Playwright 1.65.0. All 36 design comparisons qualified and both authoring controls gave their expected results. All 76 fixtures closed their browsers and removed temporary data, with zero screenshots and persistent writes. The independent evaluator verified 36 of 72 design episodes and all four control episodes. The frozen manifest SHA-256 was `b3c111ec1f585406d9cc369adac1c531ee5861a2bc119d7e6f693eb08315efdc`.

| Decision | Default text | 125% text |
| --- | --- | --- |
| Native Undo or Undo beside Marwyn | Keep native. Coverage recovered only with native for reference and narrow. Moving Undo to the row added no recovery. | Reference coverage still recovered only with native. Both narrow strategies ended before Apply on both layouts. |
| Native Undo or Undo raised 300 CSS px | The scan direction changes the choice. Coverage recovered only with native, and top-to-bottom recovered only with raised Undo for both constrained profiles. | The same trade-off held for reference. The narrow policy never reached Apply. Full structured recovered with every Undo placement at both sizes. |
| CSV guidance inside the disclosure or at the import entry | Keep the disclosure for verified completion. Full, reference and narrow all completed native and missed at the entry. Reference and narrow substantiated both printing fields on the changed layout but missed the template. | Full structured completed both. It first read the template after 14 looks inside the disclosure and immediately at the entry. Reference and narrow ended before reaching the import sheet on both layouts. |
| Commander search below or above the instructions | Moving search up 72 CSS px gave no completion gain. Full structured and reference completed both. Reference identified search after nine looks and completed in 27 on each. Narrow never opened the search sheet. | Private input checks confirmed a 90 CSS-pixel rise and a functioning search on the changed layout. Full structured completed both. Reference and narrow exhausted their budgets before reaching search. |

**What the CSV traces explain.** Hold the entry layout and full structured policy fixed and change only the text rendering. At default size, step 3 shows the template and splits `collector` from `number` across lines. The policy's fragment rule failed to join them and it exhausted its 40 looks. At 125%, the same step shows `collector number` together and the policy submits a verified answer with zero looks. Open `#pair-25-candidate-3` and `#pair-26-candidate-3` in the replay. The reference default comparison gives a different failure. The native policy acquired the original template label at step 14 after nine looks. In the changed layout the template measured 480 CSS px higher, but its words never reached that policy together or across supported readings. See `#pair-27-baseline-14` and `#pair-27-candidate-46`. Its paired look difference is unset.

**Authoring controls.** The native CSV repeat reproduced its projected trace, verdict and stationary template. In the broken example both policies completed, but the private check measured the template at y=944 CSS px in both layouts. It rejected the requested move to y=464 with `requested-placement-absent`. The broken candidate was the only unqualified fixture. Its outcome contributes no design recommendation.

An earlier development run exposed DeckLab restoring a dirty draft from browser storage after reload. The final Undo and Commander placement checks use a fresh guarded browser context after the policy verdict. A policy can therefore leave its draft applied while the private check independently verifies the treatment and exercises the original control.

**Offline replay check.** Regenerating from the matrix, summaries and traces in a clean directory produced byte-identical HTML. Opening the renamed HTML alone in offline Chrome reproduced all 2,019 projected steps. All 6,429 internal links resolved and 76 sampled citations opened the expected steps. The report fit a 390 CSS-pixel viewport and made zero external requests. The report's SHA-256 was `b4da3fb5d1ab5bd3358158842ff532eacf4bab6333b9b83c2d082dc0749d12a6`. These measurements describe deterministic policies. Participant validation remains deferred.

## Portability and revision history

### AuraDream layout comparisons

AuraDream runs its own web interface against its loopback fake server at application revision `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`. The gallery starts with one of two synthetic drawings in the bin. The saved-setup task starts with a different prompt and seed in the composer from those in the selected setup. Each episode owns its storage, server and browser. The fixture reads gallery membership, composer settings and the generation queue to check the result. The deterministic actor receives the projected regions, visible words and sanitized action receipts. [Fixture and adapter guide](ADAPTERS.md)

Run both tasks through the shared suite. The examples use a local AuraDream development environment, an installed Chromium browser and DeckLab's local Playwright package. The adapter guide includes the prerequisites for a fresh installation.

```powershell
$aura = 'C:\Projects\AuraDream'
$pw = 'C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core'
python -m percept.suite run --app auradream --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\aura-layouts
python -m percept.suite replay artifacts\aura-layouts\matrix.json --output artifacts\aura-replay
```

| Task at 960 × 720, default text | Full structured policy | Foveated reference policy |
| --- | --- | --- |
| Return the binned image to the gallery | Read Restore at step 1 and restored the drawing on both placements. | Recovered on both placements. First read took 14 looks with native Restore and 17 with upper-left Restore. |
| Load the saved setup and undo it | Loaded the setup at step 1 and recovered the original composer at step 2 on both placements. The generation queue stayed empty. | Loaded the setup at step 33 after 32 looks. Its eight remaining looks never revealed Undo on either placement. The paired first-reading difference is unset. |

All four pairs qualified in `artifacts/auradream-portability-release`. Six of the eight independent policy runs completed. On the alternate placement the original button's top-left corner measured (153.59, 129.59) CSS pixels, within one pixel of the prescribed (153.6, 129.6). The check also verified size, viewport containment and that the button received input at its center. The relocated offline report exposed 129 projected steps and all 417 links resolved in Chrome at a 390-pixel viewport.

The gallery comparison gives no completion advantage for moving Restore. Under the reference search, native placement needed three fewer looks. For the setup decision, moving Undo did not recover the path that the reference policy missed. These comparisons cover desktop pointer input under the two stated profiles.

### DeckLab after the port

The full DeckLab command in [DeckLab experiment suite](#decklab-experiment-suite) produced `artifacts/decklab-portability-release` on Chrome 158.0.8127.37 and Playwright 1.65.0. All 36 design pairs qualified. Both controls met their expectations, including the omitted CSV placement where the policy still completed. All 76 fixtures disposed their temporary data and browsers. There were zero screenshots. The frozen manifest SHA-256 was `8af872a9cfde3c9d38249241bfea43e27ee792fd966da6671b7abfe91ce0fa9b`.

Compared with the pre-port suite, all 76 independent verdicts and all milestone citations, first readings, look counts and measured displacements matched. The same 36 of 72 design episodes and all four control episodes completed. Of 76 projected traces, 73 had identical hashes. In three enlarged-text, full-structured episodes of the raised-Undo comparison, step 2 included an extra dropdown arrow beside Create. Create shifted left and one more word was acquired. The accepted actions, receipts and evaluation matched. The separate unchanged CSV control reproduced its trace exactly.

### Adapter conformance

The [conformance commands](ADAPTERS.md#check-adapter-conformance) exercised both live browser workers. Each rejected an expired ref in the current view and returned a stale receipt for an expired view. Neither input dispatched a click. An admitted wheel input reached the browser and produced no motion. Both evaluators rejected a premature completion claim even though the episode accepted the stop action. In a separate AuraDream interruption check, the browser, worker, server, listening socket and disposable directory were observed live before interruption and gone after exit code 130. The projected probe and interruption evidence are under `artifacts/decklab-conformance-20261130-01` and `artifacts/auradream-conformance-20261130-02`.

### A lost Restore milestone across revisions

Use the same fixture paths as above. The command prepares a disposable Git clone, creates the planted stylesheet revision and its revert, and saves the two commits in `restore-revisions.bundle` with the original AuraDream pin as prerequisite. It runs five fresh pairs. The history store retains named baselines, replay pages and parent snapshot hashes. [Implementation](../percept/history_demo.py) · [Commands for your own revisions](../README.md#track-a-design-regression)

```powershell
python -m percept.history_demo --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\restore-history
```

**Keep native Restore in the visible lightbox.** The comparison used the gallery task, full structured profile, default desktop rendering and coverage policy. At the original pin the native button began at (662, 620). Step 1 contains its projected word and the accepted click, and the evaluator verified that the selected drawing returned to the gallery. Adding `transform: translateY(130vh)` to the native Restore rule moved it to y=1556. The policy missed it throughout the episode. There is no paired difference in looks to first reading. Choose the changed revision if a matched rerun preserves recovery on both placements and demonstrates an additional verified gain.

| Saved comparison in `artifacts/restore-history-release` | Result |
| --- | --- |
| `repeat-vs-original` | Both layouts reproduced their projected steps, verdicts and geometry at `59c4bc4f68d0`. |
| `regression-vs-original` | At `0bab3786cec0`, native lost the first reading and verified image recovery. Its first divergence was step 1 and its final failure evidence was step 41. The upper-left alternative kept its measured anchor and recovered the image. |
| `revert-vs-misplaced` | The revert at `eca210337a41` returned the native button to y=620 and regained both milestones. |
| `revert-vs-original` | Both placements matched the original outcomes. Git verified that the full reverted source tree equals the original tree. |
| `changed-budget-vs-original` | With the regressed source and a look allowance reduced from 40 to 1, the reporter identified the changed budget and left the revision verdict inconclusive. |

All ten fixtures qualified and cleaned up. Open `regression-vs-original/index.html`, then **Open baseline step** and **Open current step** under the native layout. Both links opened the exact cited observation after moving the brief and its two replay directories. All five briefs passed this offline check with zero external requests. The history store retained the original, misplaced and restored entries after both acceptances. Each retained its own verified replay.

### Clean-checkout verification on 30 November 2026

The release suites and revision demonstration ran from a new Git checkout of the proposed Percept sources, with evidence written outside that checkout. All 115 source, documentation and test files matched the input snapshot byte for byte. The checkout stayed clean. Both apps used the same suite entry point and replay exporter. The DeckLab report had 2,019 projected steps and 6,429 internal links. The relocated revision brief opened native step 1 on each revision and step 41 at the end of the missed run. Percept passed 83 contract checks, 171 unit tests, the six synthetic demo conditions and the full perception/navigation benchmark, including its held-back cover case. These are engineering measurements from deterministic policies on one machine.

## Recovery placement after an interruption

The [experiment plan and reproduction commands](RECOVERY.md) fix the two placements, the moment the notice appears and the decision rule. The qualified release is in `artifacts/recovery-interruption-release`. Open `report/index.html` there for both decisions. The brief and its two app replays can travel together as three HTML files.

| App and search | Uninterrupted result | Interrupted result |
| --- | --- | --- |
| DeckLab, full structured | Both placements restored the original editor at step 2. | The control clicked Resume at step 2 and restored the editor at step 3 on both layouts. |
| DeckLab, reference outward | Only native Undo recovered, at step 17 after 15 looks. | On both layouts the search clicked Resume at step 38. It had four looks left, spent them and ended at step 43 without reading Undo. |
| DeckLab, reference top-to-bottom | Only raised Undo recovered, at step 36 after 34 looks. | The search clicked Resume at step 33 on both layouts. It had nine looks left and ended at step 43 without reading Undo. |
| AuraDream, full structured | Both placements returned the selected image to the gallery at step 1. | The control clicked Resume at step 1 and Restore at step 2 on both layouts. |
| AuraDream, reference outward | Both placements restored the image. Native Restore took 14 looks to first reading, upper-left Restore took 17. | Both searches clicked Resume at step 2. Native Restore was read and activated at step 17 after 15 looks, upper-left Restore at step 20 after 18 looks. |

**DeckLab.** Raising Undo did not improve verified recovery after the interruption. Keep native if preserving the uninterrupted outward search is the priority. The raised placement preserves the uninterrupted top-to-bottom search. The brief links to the four resumed reference episodes in which the full 40-look allowance ran out before the policy read Undo. The paired difference in looks to first reading is unset for each reference comparison.

**AuraDream.** Keep native Restore. All eight episodes returned the selected drawing to the gallery. Moving the control added no recovery, and the native placement needed three fewer looks under the reference policy in each condition.

**Qualification on 30 November 2026.** All ten pairs qualified with stable inputs, matching starts and the predeclared placements. The browser verified the blocking notice, trusted dismissal and surviving workflow state in all ten interrupted episodes. All twenty fixtures disposed their browser and temporary data with zero screenshots or unexpected writes. Independent evaluators verified recovery in 6 of 12 DeckLab episodes and 8 of 8 AuraDream episodes. DeckLab used the pinned revision `f2ec34ac8aba` at 393 × 852 CSS px. AuraDream used `59c4bc4f68d0` at 960 × 720. Both used Chrome 158.0.8127.37 and Playwright 1.65.0. The initial development run changed an input during execution and was excluded from these results.

Regenerating the brief from the saved matrices and fixtures produced three byte-identical HTML files. After relocation, offline Chrome at 390 and 1280 CSS px resolved all 1,459 links, opened all 42 distinct step citations from the brief, and matched all 409 displayed steps to the original projections, actions and receipts. The report made zero external requests. The decision page's SHA-256 was `b4ea9184fca6e68e40f2799a8be6daf93f6e35f738f46e0f6aa5340757dd2e5d`. Percept also passed 83 contract checks, 190 unit tests and all six synthetic demo conditions. These results cover one centered notice and deterministic policies at default text size. No participant sessions were run.

## Four layout choices across DeckLab and AuraDream

These comparisons answer four questions left by the earlier suites. Each controls one design change and measures its effect within the same task, profile, search, rendering and budget. The [acceptance checks](ROADMAP.md#resolve-open-layout-choices) specify which outcomes can change each decision.

| Design question | What must change for the policy | Independent outcome |
| --- | --- | --- |
| Should Resume follow Apply? | Read and dismiss the blocking notice with enough of the original 40-look allowance to find native Undo. | Undo restores the original DeckLab editor after dismissal. |
| Should `collector number` stay together? | Acquire the printing fields and identify the blank template from the entry guidance. | The cited answer satisfies both requirements and the collection stays empty. |
| Should Build from my cards follow the editor heading? | Find the entry, open the build options and reach Commander search. | The selected card is Marwyn, its temporary draft is applied, and Undo restores the original editor. A search-sheet start measures the downstream path separately. |
| Should setup Undo sit beside the changed prompt? | Read Undo after loading the selected saved setup. | Undo restores the original composer values and the generation queue stays empty. |

Use the [local fixture prerequisites](ADAPTERS.md#try-a-worked-comparison) and a fresh output directory for each command below. The fixed viewport is 393 × 852 CSS px in DeckLab and 960 × 720 in AuraDream.

```powershell
$deck = 'C:\Projects\DeckLab'
$aura = 'C:\Projects\AuraDream'
$pw = Join-Path $deck 'decklab\ui_review\node_modules\playwright-core'
python -m percept.resume run --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\resume-example
python -m percept.csv_wrap run --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\csv-wrap-example
python -m percept.suite run --scenario commander-entry --scenario commander-sheet --decklab $deck --fixture-python "$deck\.venv\Scripts\python.exe" --output artifacts\commander-entry-example
python -m percept.suite run --app auradream --scenario setup-prompt-undo --auradream $aura --fixture-python "$aura\.venv\Scripts\python.exe" --playwright $pw --output artifacts\setup-prompt-example
```

Open `report/index.html` for Resume and `replay/index.html` for the other three comparisons. Each page contains the projected observations, actions and receipts used in its findings.

### DeckLab Resume at the Apply point

**Place Resume at the previous Apply click when the priority is restoring the editor.** This gained one verified outward-search recovery and preserved the full control's recovery. The top-to-bottom search could dismiss the centered notice but missed the moved button entirely. If dismissing the notice under both searches is required, neither placement satisfies that requirement together with editor recovery. [Experiment rule and offline replay command](RECOVERY.md#compare-resume-at-the-apply-point)

| Default text, native Undo | Centered Resume | Resume at Apply | No notice |
| --- | --- | --- | --- |
| Full structured | Dismissed at step 2, restored at 3. | Dismissed at 2, restored at 3. | Restored at 2. |
| Reference outward | Applied at 14, dismissed at 38, ended at 43 without reading Undo (13 / 23 / 4 looks). | Applied at 14, dismissed at 16, read Undo and restored at 19 (13 / 1 / 2 looks). | Restored at 17. |
| Reference top-to-bottom | Applied at 14, dismissed at 33, ended at 43 without reading Undo (13 / 18 / 9 looks). | Applied at 14, ended at 42 with the notice still open (13 / 27 / 0 looks). | Missed Undo. |

The three counts are admitted looks through Apply, on the notice, and after dismissal. Both notices used the same 112 × 44 button. Its center moved from (196.5, 426) to the reference policy's actual click at (196.5, 818). The outward search saved 22 looks finding Resume. Its difference in looks to first Undo reading is unset because the centered run never read Undo.

The three pairs and three no-notice controls qualified in `artifacts/resume-placement-release`. Five of those nine episodes restored the editor. A tenth fixture deliberately left Resume centered when the Apply-point placement was requested. Its policy restored the editor, and the placement check rejected it. All ten fixtures cleaned up.

### DeckLab CSV printing field across a line break

**Keep `collector number` together for the full structured reader at default text.** This reader saw the template at step 3 on all three layouts. With the original wrap the word tops were 583 and 607 CSS px, and the reader stopped without a complete answer after 40 looks. A nonbreaking space put both words at 607. At step 3 the same reader could cite both printing fields and the blank template, with zero looks. Restoring the original space restored the split and reproduced the miss. The wording and field order matched across the three runs. The guide still occupied four lines, and the template stayed at y=689.

At 125% text the words already shared a line at y=548.75. The full reader completed on all three layouts. At default text the reference and narrow policies cited both fields on every layout but never identified the template. At 125% neither opened the sheet, leaving the effect of wrapping unmeasured for those policies. The full reader's paired first-template-reading difference was zero at each text size. The constrained differences are unset.

All six original / protected / restored comparisons qualified in `artifacts/csv-wrap-final`. The collection stayed empty in all 18 episodes. The original and restored episodes reproduced the earlier entry-guidance traces in all six conditions. Open the first condition in the replay for the default full reader's field and template evidence at step 3. Rebuild the page with `python -m percept.csv_wrap replay artifacts\csv-wrap-final --output artifacts\csv-wrap-rebuilt` and a fresh output path.

### DeckLab entry to Commander search

**Keep Build from my cards in its native position.** Moving it below the heading lost the default-text reference policy's path to a restored editor and gained none at 125%. In the native default run the policy read and clicked Build at step 3, opened search at 6, identified the field at 12, selected Marwyn at 17, and restored the editor at 35. The moved run spent all 40 looks and stopped at 41 without activating Build. At 125%, the reference policy missed both entries. The narrow policy missed both at both sizes. The full control recovered on all four layouts and renderings.

The same Build button moved from (112.22, 615) to (16, 174) at default text and from (95.41, 650.38) to (16, 198.75) at 125%. Both positions placed it four CSS pixels below the heading. A coordinate click opened the original options, and the Find commanders button and search field retained their measured boxes.

**Search-sheet diagnostic.** Starting inside the sheet let the default reference policy identify the field at step 6, select Marwyn at 11 and restore the editor at 29, after 23 looks. It did this on both layouts. At 125% it still missed the field from this start. The narrow policy also missed it at both sizes. The enlarged-text path therefore still needs changes downstream of Build.

All 12 pairs in `artifacts/commander-entry-release` qualified and all 24 fixtures cleaned up. Independent evaluation passed in 5 of 12 empty-editor episodes and 6 of 12 sheet-start episodes. Replay pairs 3 and 4 cover the default and enlarged reference comparisons. Pairs 9 and 10 cover the same conditions from the open sheet.

### AuraDream Undo beside the changed prompt

**Keep native Undo for now.** The prompt-adjacent placement gained no verified recovery. In both reference episodes the policy loaded the setup at step 33, spent its remaining eight looks, and reached step 42 without reading Undo. The paired first-reading difference is unset. Both full structured controls loaded at step 1, read and clicked Undo at step 2, and restored the original composer, including the prompt and seed 49. All four generation queues stayed empty.

The same 40.28 × 19 CSS-pixel button moved from (281.72, 155) to (339, 198). The fixture measured the new position again after the policy loaded the setup. Its left edge was eight pixels to the right of the prompt, with their centers aligned vertically. An ordinary coordinate click operated the button on both layouts. Both matched pairs qualified. A separate full-control episode that omitted the move failed its placement check even though it recovered the composer.

The saved release is `artifacts/setup-prompt-undo-release`. In the replay, pair 1 links to both recoveries at step 2. Pair 2 links to the setup loads at step 33 and the final searches at step 42. The omitted-placement evidence is in `artifacts/setup-prompt-omitted-release`.

### Offline replay and regression checks

The qualified runs used DeckLab `f2ec34ac8aba`, AuraDream `59c4bc4f68d0`, Chrome 158.0.8127.37 and Playwright 1.65.0. The offline contract validator passed all 83 checks, the unit suite passed 211 tests, and all six synthetic demo episodes verified recovery.

The four portable HTML files were moved away from the fixture outputs and opened in offline Chrome at 390 and 1280 CSS pixels. At each width, all 5,106 links resolved and all 207 distinct cited steps opened. The 1,627 displayed steps matched the projected views, actions and receipts in the 55 exported episodes. The pages fit both viewport widths. Chrome recorded no page errors or requests outside the relocated files.

The six centered or uninterrupted Resume controls, twelve original or restored CSV runs, six native Commander entry runs and two native AuraDream setup runs reproduced the earlier projected traces and evaluator outcomes. The two earlier portability suites and the earlier interruption brief also rebuilt byte-for-byte, including their offline replays. These comparisons used deterministic policies in disposable pinned fixtures. No participant sessions were run.

## Viewing and input conditions

These four experiments cover roadmap milestones 12–15. Each fixes a design priority before comparing the layouts. The evidence records what the fixture rendered, what the policy observed and whether the evaluator verified the task outcome. Step numbers refer to the view immediately before the action, so the words acquired by a look appear in the following step.

### Overlay and text contrast

Run the local perception benchmark from the repository root with a new output directory. It exercises the two controlled scenes alongside the earlier reading, navigation and search controls. The runner records the offset prediction before opening the development fixtures and checks input hashes before opening the held-back positions.

```powershell
python -m percept.benchmark --decklab C:\Projects\DeckLab --output artifacts\viewing-benchmark
```

Open `index.html` in the output directory. The overlay compares the same Undo button under an opaque or fully transparent rectangle, with pointer interception switched on or off. A separate browser probe always clicks the same coordinates, including when the policy cannot read Undo. The contrast scene keeps the label at the same location and changes a single gray level across the reference reader's threshold.

For a centered transparent banner, let pointer input pass through if Undo beneath it must work. At (200, 300) the reference policy read the whole label after one look. When the banner intercepted its click, the receipt was `no_effect` and the temporary edit remained. Making the banner opaque removed both words. Passing the click through then restored the item for the coordinate probe, but the policy had no reading to justify a click. Move an opaque banner clear of Undo if the task requires discovering it. With the banner shifted 112 CSS px right, opaque paint still covered 9.03% of `change`, but all three policies read `Undo` and restored the item. Removing the banner reproduced both original traces and outcomes at both positions. This capture path measures one explicitly registered foreground rectangle at zero or full opacity.

The reference reader's threshold was 3:1. With identical word boxes on white, gray 148 measured 3.033:1 and gray 149 measured 2.995:1. The former let the reader cite `98 open slots` after one look. The latter left it without a supported answer. Restoring the original gray reproduced the trace. Black on white passed the exact 21:1 equality control. A gradient returned unknown contrast and the same paid look produced different readings under the two declared unknown-contrast policies.

All nine components qualified in `artifacts/viewing-input-release`. For the reference opaque pass-through miss, open `index.html#component-7-run-7-3`. Compare the transparent blocking click at `#component-7-run-10-2` and the offset opaque-blocking recovery at `#component-9-run-4-2`. The above- and below-threshold answers are at `#component-6-run-1-2` and `#component-6-run-2-2`. All 36 overlay policy episodes and 12 independent probes passed their evidence checks. All 48 contexts closed.

### Status contrast in DeckLab

Start the pinned fixture with a temporary Marwyn preview at 125% text. The comparison uses the same two fixations from the earlier enlarged status-reading task in both layouts. The deterministic reader answers from the saved browser capture. Its evaluator requires the count and qualifier in the projected evidence.

```powershell
python -m percept.status_contrast --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --output artifacts\decklab-status-contrast
```

**Use the stronger foreground for this preview and reader.** On the planted white backing, changing the status text from gray 170 (2.323:1) to gray 68 (9.740:1) gained a verified answer of 98. The muted run finished after two paid looks without acquiring the count or its qualifier. With the stronger foreground the first look exposed `98 open` and the second exposed `open slots`. In `artifacts/m13-app-03/index.html`, open `#component-1-run-1-3` for the muted result and `#component-1-run-2-2` and `#component-1-run-2-3` for the cited fragments. The paired first-reading difference is unset.

The preview measured 393 × 852 CSS px at DPR 2, with 20 CSS px status text. Both fixtures represented the sheet's generated grab handle with an equivalent empty element so its non-overlapping bounds could be measured. Captured words, source positions and geometry, including the control bounds, matched the untreated enlarged preview. The two treated captures differed only in the status foreground and its ratio. The original editor state survived both runs and both fixtures cleaned up.

### AuraDream Restore across widths and text sizes

The two explicit gallery scenarios hold height at 720 CSS px and use the same reference coverage search and pointer input for each placement. Previewing both scenarios lists four pairs and eight fresh application fixtures.

```powershell
python -m percept.suite preview --app auradream --scenario gallery-restore-960 --scenario gallery-restore-640
python -m percept.suite run --app auradream --scenario gallery-restore-960 --scenario gallery-restore-640 --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --playwright C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core --jobs 2 --output artifacts\gallery-width-text
```

Both placements restored the correct image in all four qualified renderings. To minimize this reference search's looks to first reading, use the native position at 960 px. At 640 px the choice depends on text size. Each cell below gives paid looks followed by the decisive replay step in parentheses. Open `artifacts/m14-gallery-release/replay/index.html` and select the corresponding pair.

| Pair | Width | Restore font | Native | Upper-left | Fewer looks |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 960 px | 14 px | 14 (step 15) | 17 (step 18) | Native by 3 |
| 2 | 960 px | 17.5 px | 14 (step 15) | 17 (step 18) | Native by 3 |
| 3 | 640 px | 14 px | 35 (step 36) | 17 (step 18) | Upper-left by 18 |
| 4 | 640 px | 17.5 px | 15 (step 16) | 17 (step 18) | Native by 2 |

Narrowing the viewport changed the lightbox from a row to a column and reduced the measured aperture from 672 × 360 to 448 × 360 CSS px. The Restore label wrapped from one line to two at the narrower width. It stayed unclipped and its center hit the button in every cell.

The two native 640 px trials explain the reversal. At step 16 both fixations were at (544, 648), with the reading area starting at x=454.4. The default-size word ended at x=449.09, outside that area. After enlargement and reflow it spanned x=455.11–513.06, entirely inside. The upper-left placement took 17 looks at both sizes. Compare `#pair-3-baseline-16` with `#pair-4-baseline-16`. All eight browsers closed and their fixture data was removed.

### Keyboard entry to Commander search

The task starts at default text with keyboard focus on **Build from my cards** in the empty editor. After opening the build options and choosing **Find commanders**, the policy must observe the focused search input, close the sheet and find focus back on the original Build button. One treatment focuses search when its sheet opens. Both arms use the same instrumented focus outline and visual order.

```powershell
python -m percept.commander_keyboard run --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 2 --output artifacts\commander-keyboard
```

**Focus search on entry to save one Tab for the full structured policy. The focus-order decision remains open for the reference reader.** The full control reached observed search in three forward Tabs on native and two with search focused on entry. Escape closed the sheet, focus returned to the same Build button and the editor matched its original state in both trials. In `artifacts/m15-commander-keyboard-01/replay/index.html`, compare `#keyboard-run-3-6` and `#keyboard-run-4-5`, then advance one step to inspect the return.

Both reference policies read and activated Build at step 3 and Find commanders at step 15. On the changed sheet the browser focused the search field, but the policy never identified it in its projected reading. On native the field never took focus. Both stopped after 40 paid looks at step 45. The separate indicator test left the original Build button focused and its label readable, then covered its outline. The proposed Enter was rejected at `#keyboard-run-5-10` and the browser received no key event. All five fixtures qualified. Their independent pointer checks reached the intended four recipients and left the editor intact. No key changed a measured scroll offset. The results apply from the declared Build-focused start with the common solid inset indicator.

### Release verification

The runs used Chrome 158.0.8127.37 and Playwright 1.65.0 with DeckLab `f2ec34ac8aba` and AuraDream `59c4bc4f68d0`. All six original benchmark components reproduced their earlier summaries and all 93 projected trial and probe traces. Eight fresh reference-policy application fixtures reproduced the previous outcomes, all 244 projected steps, actions and receipts, including both expected misses. They closed their browsers and removed temporary data. The older 38-pair DeckLab and four-pair AuraDream reports rebuilt byte-for-byte.

Each of the four new reports opened as a renamed standalone file in offline Chrome at 390 and 1280 CSS px. All 2,793 links resolved. Across the four files, 163 cited steps resolved and 950 displayed steps matched their 134 source traces. The reports made zero off-file requests. The AuraDream and Commander keyboard reports also rebuilt byte-for-byte from saved evidence. The offline validator passed 83 contract checks, the unit suite passed 231 tests and all six synthetic demo episodes verified recovery. These outcomes describe the declared deterministic policies in local fixtures.

## Recovery after a wrong turn

These comparisons ask whether a layout still supports the task after an unsuccessful search, a competing choice or a delay. The held-back experiment checks how far two earlier placement decisions extend when the policy has to find a different route. Each result applies to its declared start, policy and budgets.

### Correcting a Commander search

Both DeckLab fixtures start with `Marwym` in the focused search field and no results. They display the same correction cue, `Try Marwyn`. The comparison moves the cue from below the results to beside the field. The evaluator checks the query received by the fixture, the card actually opened and the unsaved editor.

**Keep the cue below the empty results for this reference search.** At step 14 the policy read the empty response and the cue together after 13 paid looks. It reacquired the focused field, selected its text at step 40, entered `Marwyn` at step 41 and opened **Marwyn, the Nurturer** at step 43. Beside the field, the same policy read the empty response at step 14 but used all 40 looks without reading the cue or correcting the query. The paired first-reading difference is unset. The full structured control selected the intended card at step 3 on both layouts.

Run `python -m percept.suite run --scenario commander-correction --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --jobs 2 --output artifacts\commander-correction` with a fresh output directory. In the measured `artifacts/m16-commander-correction-release-01/replay/index.html`, compare `#pair-2-baseline-14` and `#pair-2-candidate-14`, then inspect the successful selection at `#pair-2-baseline-43` and the other episode's stop at `#pair-2-candidate-41`.

All four fixtures qualified. The cue moved 257 CSS px right and 157 CSS px up at 393 × 852. Each run first qualified bounded native editing in a controlled scene, then exercised an unchanged typo, a wrong-card selection and a correct selection in disposable editors. An additional full structured run completed the task even when the fixture deliberately omitted the requested move. Qualification rejected that run.

### Finding a requested image from the gallery

Both AuraDream fixtures start in the gallery. The recycle bin contains two synthetic images, labelled Lighthouse and Harbour in both layouts. The policy must enter the bin, identify Lighthouse, open it and activate the native Restore button. The evaluator checks the identity of the image returned and the image left in the bin.

**Moving Bin beside the gallery heading helped the reference policy enter the bin, but gave no reason to move it for end-to-end restoration.** The reference policy entered at step 5 on native (four looks) and step 3 beside the heading (two looks). Both runs ended at step 42 after 40 looks without acquiring Lighthouse. Both full structured runs omitted Bin within their 32-region projection limit and ended at step 41 without reading it. The reference first-reading difference is −2 looks and the full structured difference is unset.

In the separate reference thumbnail sweep, the policy read Lighthouse and opened the right lightbox at steps 34 and 32, then exhausted its budget before Restore on both layouts. A positive control added one prescribed look at the known native Restore location after opening Lighthouse. The control restored the requested image at steps 36 and 34, with Harbour still binned. In a separate diagnostic starting with the lightbox already open, the ordinary reference search recovered with native Restore after 14 looks. All eight gallery-start episodes also exercised a real wrong-image restoration, which the evaluator rejected.

```powershell
python -m percept.suite run --app auradream --scenario gallery-selection --scenario gallery-thumbnail-sweep --scenario gallery-route-control --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --playwright C:\Projects\DeckLab\decklab\ui_review\node_modules\playwright-core --jobs 3 --output artifacts\gallery-repeat
```

In `artifacts/indirect-gallery-02/replay/index.html`, compare entry at `#pair-2-baseline-5` and `#pair-2-candidate-3`, the thumbnail reading at `#pair-3-baseline-34`, and the guided Restore at `#pair-4-candidate-34`. Both placements used the same synthetic captions over the native thumbnails. To make room for Bin beside the heading, the View control shifted 52 CSS px to the right and remained clickable. Restore stayed fixed. The first run had an unmatched reference pair because AuraDream showed different host disk space. Fixing that one status value at 512.0 GiB in the disposable fixture produced eight byte-identical pre-placement captures in the qualified repeat.

### Timing the recovery cue

The timed and persistent controls appear at virtual time zero. The timed control expires at 2000 ms. The browser clock advances separately for observation and pointer delivery, so the experiment can distinguish a cue that expired before the policy read it from a click that arrived after expiry. [Clock schedules and reproduction command](RECOVERY_TIMING.md)

**Keep Restore available until used when the gallery must support the delayed return.** With the first observation at 1998 ms, the AuraDream reference search read Restore after 14 paid looks and the 1999 ms click returned the image under both lifetimes. With observation delayed to 2001 ms, the timed run ended at step 41 after 40 looks without reading Restore. The persistent run still read it after 14 looks and restored the image at 2002 ms. The paired first-reading difference is unset. In `artifacts/indirect-timing-release/index.html`, compare `#component-2-run-3-41` with `#component-2-run-4-15`.

In the controlled scene, the policy read Undo at 1999 ms, but when its click arrived at exactly 2000 ms the backdrop received it and the temporary edit remained. Open `#component-1-run-7-2` for the `no_effect` receipt. All 12 scene episodes, six independent point probes and four fresh application fixtures qualified. Repeating the delayed scene reproduced its state and projected trace. The 14 looks in the gallery all took place at one virtual clock reading. They measure search effort within that schedule.

### Testing a placement under unfamiliar searches

The two DeckLab decisions are whether to raise Undo and whether to move **Build from my cards** beside the heading. The outcomes of interest are restoring the original editor and selecting Marwyn, respectively. Each is tested under outward, top-to-bottom and cue-following searches. Starting fixation, task wording and an on-screen distractor each vary in a separate comparison with the original conditions.

**Keep native Undo for outward recovery and raised Undo for top-to-bottom recovery from the centered start.** The paraphrase and the additional distractor preserved that split. From the corner starting point, all six episodes used 40 looks and ended at step 41 before Apply. The cue-following policy also missed Apply in the other three conditions. In `artifacts/heldback-search-release/reviewed-replay/index.html`, open the opposing recoveries at `#pair-1-baseline-17` and `#pair-2-candidate-36`, and the corner-start miss at `#pair-4-baseline-41`. [Frozen predictions and reproduction commands](HELD_BACK_SEARCH.md)

**Keep the native Build entry to preserve Commander selection for the outward search.** Only that layout and search selected Marwyn across all four conditions. With the corner start, the moved entry did open Build at step 12, but the search stopped before opening the Commander sheet. Compare `#pair-16-candidate-12` with the verified native selection at `#pair-16-baseline-17`. Neither placement established a selection with the other two searches. The cue-following policy's switch back to a sweep appears at `#pair-24-candidate-2`.

All 24 pairs qualified. Ten matched the outcome predicted for both layouts, including seven of the 18 pairs under held-back conditions. Compared with the *observed* baseline, 16 of those 18 pairs repeated both layouts' outcomes, including cases where neither layout succeeded. Only the corner-start outward and top-to-bottom Undo outcomes changed. The top-to-bottom strategy sweeps at Undo or Build and uses outward coverage for other stages. Reapplying the checkout's policies to the 48 saved traces reproduced all 1,883 actions and the recorded explanations for choosing where to look.

### Verification of the indirect-route experiments

The four final reports opened as renamed standalone files in offline Chrome at 390 and 1280 CSS px. All 7,550 links resolved. All 2,422 displayed steps matched their 76 source timelines, with 307 distinct cited steps and 220 checked annotations. The reports made zero off-file requests. A fresh Commander correction run reproduced all 93 projected steps and its HTML byte-for-byte. Repeating the timing comparison from a separate source copy reproduced its decision, all 122 projected steps and its HTML byte-for-byte.

Five earlier layout pairs across DeckLab and AuraDream reproduced all 328 projected steps and the six verified successes and four expected misses. All ten fixtures cleaned up. Nine existing benchmark components reproduced 135 traces and 751 steps. All five previous Commander keyboard cases reproduced their 114 projected steps and outcomes. Three private event sequences differed in the relative order of adjacent close and key-up events, with the same target and effect. Both adapters passed conformance checks, including cleanup after interrupting a live AuraDream fixture. The offline validator passed 86 contract checks, the unit suite passed 285 tests and all six synthetic episodes verified recovery. These are engineering measurements from the pinned fixtures and deterministic policies.

## Using the evidence in development

| Developer question | Measured result |
| --- | --- |
| Which Undo placement preserves the required search? | At default text, outward recovery selected native Undo. Requiring top-to-bottom recovery as well left all three placements short. At 125% text the narrow searches ended before Apply. These results came from 24 saved matched pairs. [Decisive steps and five controls](DESIGN_CHOICES.md) |
| Can an app owner run a reversible task from their own checkout? | A pinned Manual Transmission Course checkout supplied the checklist, adapter and catalog. The full structured policy cleared both layouts at step 1. The reference policy did not read the 11 px label under its 12 px minimum. The omitted placement failed qualification even though the policy cleared the ticks. [Fixture controls, interruption and moved replay](EXTERNAL_APP.md) |
| Does this revision preserve required recovery? | Moving AuraDream Restore by 12 CSS px changed the reference projection at step 13 and preserved recovery at step 15. Moving Restore below the lightbox lost native recovery. The revert restored it. Missing tasks, omitted treatments and a changed look budget produced inconclusive reviews. [Seven-case demonstration and exit codes](RELEASE_REVIEW.md) |

The seven release cases reproduced from 26 fresh AuraDream fixtures in `artifacts/m20-22-regression-01`. All disposed their temporary data. The accepted baseline files retained their original hashes. An independently repeated full structured course comparison also preserved its required native reset through the external registration.

The built-in DeckLab CSV and AuraDream gallery reference comparisons ran through the updated suite. All four fixtures qualified and disposed their temporary data. Their 107 projected steps, milestone citations and independent verdicts matched the earlier portability suites. Both built-in conformance checks passed, including disposal after interrupting AuraDream. The offline checks passed 305 unit tests, 86 contract checks and all six synthetic recovery episodes.

## Two routes to the same recovery action

The pinned DeckLab and AuraDream comparisons at `artifacts/recovery-routes-release-02` ran 18 matched pairs in 36 fresh, screenshot-free browser fixtures. All 14 design pairs qualified. Each app also reproduced its native repeat and rejected a deliberately omitted second control even though the policy recovered through native. All 36 fixtures recorded cleanup. [Decisions and reproduction commands](RECOVERY_ROUTES.md)

| App | Application commit | Frozen manifest SHA-256 |
| --- | --- | --- |
| DeckLab | `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f` | `7de2cee44ed21e1bcfe5b7adcc43e232da2d2fe78240572a22e1da67c2275954` |
| AuraDream | `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` | `c7497e5d3a3ab86694d242ebca6a88ec00247b418c4b49523bd295eaa0a127bc` |

At default text, DeckLab native Undo recovered on two of the four required constrained paths. With the second Undo it recovered on all four. In `decision/source-2/index.html`, the previously missed top-to-bottom recoveries are `#pair-6-candidate-36` (reference) and `#pair-10-candidate-37` (narrow). Both used the raised button. Outward searches still used native. At 125% the reference top-to-bottom policy recovered at `#pair-8-candidate-38`. Both narrow policies ended at step 41 before Apply under either layout. First-reading differences remain unset for the pairs whose baseline never read Undo. For AuraDream, compare `#pair-2-baseline-15` and `#pair-2-candidate-15` in `decision/source-1/index.html`. Both activated native Restore after 14 looks and returned the requested image. The full structured candidate read both controls at step 1 and activated only native. Across the ordinary design pairs the independent evaluator recorded 17 successful DeckLab policy episodes out of 24 and four successful AuraDream episodes out of four.

To exercise a visible but inert button, run `python -m percept.decklab --decklab C:\Projects\DeckLab --fixture-python C:\Projects\DeckLab\.venv\Scripts\python.exe --task undo-routes --layout native-plus-raised --policy full --inert-secondary --output artifacts\inert-undo-control`. In the measured control at `artifacts/dual-undo-inert-01`, the trusted coordinate click arrived at the second button and failed to restore the editor. The fixture rejected that treatment while the full policy completed via native. In separate offline decision checks, removing a required path or the omitted-button control made the advice inconclusive. Substituting a newly measured five-look reference pair into the 40-look AuraDream study also made it inconclusive. Reassigning a recorded native activation to the secondary button in the matrix failed verification against the trace.

The relocated decision opened in offline Chrome at 390 and 1280 CSS pixels. All 2,269 HTML links and 210 JSON links resolved. All 93 distinct cited steps opened, and all 612 projected views, actions and receipts matched the saved traces. No request left the report directory. A separate rebuild reproduced all four exported files byte-for-byte. The five earlier DeckLab decision cases and the earlier AuraDream gallery replay also reproduced byte-for-byte from their published matrices. All 323 unit tests, 86 contract checks and six synthetic recovery episodes passed.

Fresh reference pairs for the earlier DeckLab raised-Undo and AuraDream relocated-Restore scenarios also qualified. Their four policy verdicts and all 95 projected steps matched the corresponding prior suites. An earlier development run of the new DeckLab comparison correctly flagged inputs that changed while it was running. The recorded decisions above use the fresh `release-02` matrices with stable inputs.

A separate local registration for a practice checklist exercised the same workflow with independently named app, task and scenario IDs. Two Clear buttons invoked the course's ordinary reset. The full structured policy cleared the saved ticks through native, and the reference policy missed both layouts. All eight fixtures cleaned up. The `route_choice` command, given that app's registration, reported that neither layout met the reference requirement. [Register another route study](ADAPTERS.md#compare-two-controls-for-the-same-action)

## Recovery and finding the intended action

### Two Restore controls at 640 pixels

Add upper-left Restore alongside native in AuraDream's 640 × 720 lightbox at default text if the priority is a quicker verified recovery under the reference search. The policy restored the drawing after 35 paid looks through native alone (step 36) and after 17 through the extra button (step 18). At 125% text, keep native alone. Both layouts restored the drawing through native at step 16 after 15 looks. At 960 × 720 and default text the earlier comparison also favored one button, with 14 looks on both layouts.

The four design pairs qualified. Both full structured comparisons restored the drawing at step 1. The unchanged repeat reproduced the native trace, and deliberately omitting the second control failed treatment qualification even though the policy independently recovered. All 12 fixtures recorded cleanup. The saved suite is `artifacts/restore-640-01/matrix.json`. Open its `replay/index.html` at `#pair-3-baseline-36`, `#pair-3-candidate-18` and `#pair-4-candidate-16` to see which button received the click. [Reproduction commands and the separate 960-pixel comparison](RESTORE_640.md)

### Enlarged draft count and Undo

Keep the original wrap in DeckLab's 125% preview. A deliberate break after “98 open” let two prescribed narrow looks acquire the count and qualifier from the same status. The ordinary narrow policy spent all 40 looks and stopped at step 41 before Apply on either layout. The changed wrap also lost the reference policy's working path. On the original preview it supported the count at steps 13–14 and applied the draft at step 16.

The controlled scene exercised 98, a held-back count of 47, unrelated labels and restoration of the original wrap. The evaluator rejected counts assembled from unrelated labels. The pinned preview comparison covered five matched pairs with native Undo held fixed. Both ordinary narrow searches missed the prerequisite, so the proposed enlarged-text comparison of one versus two Undo buttons remains conditional. The separate default-text regression preserved recovery on both outward searches and regained both top-to-bottom recoveries with the raised button. [Measurements, controls and reproduction commands](DRAFT_WRAP.md)

### Checklist button size and placement

Use **12 CSS px** for the course's “Clear the ticks” button under the tested reference profile. At the native position both 12 and 13 px let the policy read the label and clear the two saved ticks after 27 paid looks. At the original 11 px it spent 40 looks without reading the label. Restoring that style reproduced the miss. The full structured control cleared the list at all three sizes.

At 12 px, raising the button reduced the reference search from 27 to six looks. In `artifacts/m29-course-size-01/qualification/placement/replay/index.html`, compare `#pair-2-baseline-28` with `#pair-2-candidate-7`. Each click left the page and saved checklist empty and the tally at zero. The 24 fixtures covered size, placement, reversal and authoring controls. All recorded cleanup. [Sizes, button bounds, reflow and reproduction commands](COURSE_BUTTON_SIZE.md)

### Gallery bin captions and image order

**The original coverage search left the placement choice open across both image orders.** With Lighthouse first, the reference search read the below-thumbnail caption at step 18, opened Lighthouse at step 19 and restored it at step 22. Harbour stayed binned. With the order reversed, it entered the bin at step 5 and missed Lighthouse under both placements. The full structured control stopped before entering the bin on all four layouts. All four design pairs qualified and both authoring controls met expectations. [Original placement study](GALLERY_CAPTIONS.md#conditions-and-qualification) · [Placement with the caption-row search](#caption-placement-with-the-row-search)

### Blank template beside the printing fields

At default text in DeckLab's collection import, put the blank-template button beside the first guide line. The reference policy read both printing fields and identified the button after 17 paid looks. The full control still completed and the narrow reader kept its field evidence. At 125% text, keep the button below the guide. The full reader finished on that layout. Beside the guide, the four-line button label was visible, but the policy ended without the cited answer. Neither constrained policy reached the sheet from the collection at that size.

The 12 design pairs covered both renderings, three profiles and two starts. All qualified. Four additional pairs tested unchanged and deliberately omitted treatments. All 32 fixtures retained the empty collection and recorded cleanup. In `artifacts/csv-template-qualified01/replay/index.html`, compare `#pair-3-candidate-20` (default reference answer), `#pair-2-baseline-3` (125% full answer) and `#pair-2-candidate-45` (125% full stop). [Measurements, diagnostic starts and reproduction commands](CSV_TEMPLATE.md)

### Keyboard label for Commander search

Place “Commander search” beside the focused field for the tested keyboard path. With the label there, the reference policy read “search” at step 19 and “Commander” at step 20. It typed Marwyn at step 21. The first Escape cleared the native search input, the second closed the sheet, and the policy verified focus back on Build at step 29. The full control completed at step 8. With the label in the sheet heading, both policies read it but failed to associate it with the focused field within 40 looks.

The controlled scene included a second textbox with an unrelated label, reversed rows and a label immediately above the intended field. The fixture checked input delivery to the real search field and pointer access. Covering the focus indicator prevented Enter from activating Build. Deliberately omitting the move failed placement qualification. [Controlled trials, keyboard replay and reproduction commands](COMMANDER_FIELD.md)

### Verification of the six design decisions

The recorded studies and default Undo regression used 112 disposable app fixtures. All recorded cleanup. An independent audit checked 2,404 projected steps against the public schemas and verified look and action debits, focus for typing, current-view input and the absence of new words before the first paid look under the constrained profiles. The reading and keyboard scenes separately exercised 27 and ten controlled trials. The app fixtures used DeckLab `f2ec34ac8aba`, AuraDream `59c4bc4f68d0` and Manual Transmission Course `f3a27cd30a21`. These measurements describe the tested policies.

The unit suite passed 359 tests, the contract validator passed 86 checks, and all six synthetic demo episodes verified recovery. The recorded Commander field, bin-caption and course placement reports rebuilt byte-for-byte from their saved inputs. The earlier DeckLab and AuraDream portability reports and the original course placement report also rebuilt byte-for-byte, using the course registration archived with its original measurements.

A final run from the integrated worktree repeated the Restore comparisons at 640 and 960 pixels and both CSV starts. All 26 matched pairs reproduced their qualification or expected control outcome, independent policy verdicts, decisive steps and look counts. All 52 projected traces matched their earlier runs exactly. The matrices are in `artifacts/m26-32-verification/restore-widths` and `artifacts/m26-32-verification/csv-template`.

## Keeping context as the screen changes

These comparisons follow an action that changes the screen. For search, the outcome is which item actually opened after a query change. For list navigation, it is whether the policy opened both named items in order. For form correction, it is whether both intended values survived a reload. Each experiment measures the rendered change separately from the result of the policy's own inputs.

### Pending search results

**Clear the previous query's clickable rows if choosing the first readable result must open the right item.** In the controlled scene, immediate responses let both layouts open Cedar at 1 ms. With a delayed or out-of-order response, keeping the rows let the first-result policy open Birch at 1 ms. Clearing them made it wait until Cedar arrived at 100 ms. A policy that checked the name opened Cedar with either layout. A late Birch response at 200 ms left Cedar in place. These times are points on the fixture clock. [Schedules, stale-click control and reproduction command](PENDING_SEARCH.md)

**Keep DeckLab Commander's existing behaviour of clearing the list on a query change.** All 16 name-checking episodes opened the requested card and preserved the unsaved editor, including the pair with the two cards swapped. The first-available policy exposed the difference. After changing the query to Marwyn, it opened Azami at 1 ms when the old row stayed clickable. With the list cleared, it opened Marwyn at 100 ms. Both episodes reported completion. The actual card heading, detail request and trusted click identified the wrong selection. [Commander comparison and decisive replay steps](COMMANDER_PENDING.md)

### Return to a scrollable list

**Restore the previous position in the 14-row scene.** After closing Harbour, the reference policy read and opened Lighthouse in one paid look from its previous position of 240 CSS pixels. Returning to the top took nine looks and two wheel inputs. The full structured control opened the right item both ways with zero paid looks, but also needed the two wheel inputs from the top. When all four rows fit, the paired traces were identical for each profile. [Scene, replay steps and reproduction command](LIST_RETURN.md)

**In AuraDream, restoring the previous position helped one search when the images were neighbours.** The primary reference search reopened the bin at 859 or zero CSS pixels, depending on the treatment, and missed Lighthouse from both positions. A second search that swept the viewport opened Lighthouse at step 19 from the previous position and restored it at step 40, leaving the other 17 images binned. Starting at the top, that search ended at step 39 without opening Lighthouse. Moving Lighthouse farther from Harbour removed the demonstrated advantage. Neither return position established recovery across both orders. Separate fixture controls verified the complete route in all 14 episodes. [Bin orders, search strategies and replay](BIN_RETURN.md)

### Correction text on an external form

**Putting the message beside the invalid field helped the reference policy read it, but neither layout established a complete correction for that policy.** It took nine paid looks to read the message beside the field and 19 above the form, for either invalid field. It then used the remainder of its 40 looks without editing. The full structured control corrected and saved both field assignments on both layouts. Reload confirmed both the new value and the previously valid edit. A real wrong-field edit and a premature completion claim each failed the evaluator. [External example, replay and reproduction commands](FORM_CORRECTION.md)

## Choosing a checklist layout across two tasks

**Keep Clear beside the tally and enlarge its label from 11 to 12 CSS pixels.** This was the only one of the three layouts on which both the full structured and reference policies cleared the checklist. Requiring both policies to untick just “Radio off, phone away” and preserve shoes gave the same choice. The external course registration declared both priorities before the comparison. All eight pairs qualified at the default text setting in a 960 × 720 viewport. The fixtures started at the bottom of the same checklist with shoes and radio ticked. [Choice declarations and reproduction commands](EXTERNAL_CHOICES.md)

| Required path | Native 11 px | Raised 11 px | Native 12 px |
| --- | --- | --- | --- |
| Clear all ticks, full structured | Cleared at step 1 | Cleared at step 1 | Cleared at step 1 |
| Clear all ticks, reference | Both ticks remained after 40 looks | Both ticks remained after 40 looks | Cleared at step 28 after 27 looks |
| Untick radio and keep shoes, full structured | Only shoes remained, step 12 | Same, step 12 | Same, step 12 |
| Untick radio and keep shoes, reference | Only shoes remained, step 17 | Same, step 17 | Same, step 17 |

Selecting shoes by mistake also produced a tally of one. The evaluator rejected that edit because the page and storage retained radio after reload. A separate same-label control received an admitted click on a duplicate Clear button, left both ticks in place and failed the reset requirement. The public evidence interface also verified Save on the external form against the two values read after reload. [Selective edit and wrong-item probe](NEIGHBOURING_TASK.md) · [Reading, click and state evidence](EXTERNAL_CITATIONS.md)

**Reproducing the decision after interruption.** A separate run stopped after its third fixture, with one complete pair and the baseline of the next. The resume command requalified and copied the complete pair and ran 14 fresh fixtures. All 19 files in the interrupted directory retained their hashes. Both decisions, their HTML briefs and their cited replays were byte-identical to the uninterrupted eight-pair run. The dedicated controls also exercised a damaged trace, a changed revision and a changed look allowance. The integrated comparison is under `artifacts/m38-41-integration-01`. [Resume commands and controls](SUITE_RESUME.md)

After moving the two finished briefs, offline Chrome at 390 and 1280 CSS pixels resolved all 941 links in each package. Each brief’s 32 citations opened the intended steps, and all 284 displayed projections, actions and receipts in its replay matched the saved suite. The external source pin was `f3a27cd30a21f58de714ec40223c8ff621eebfef`. The shared candidate comparison also reproduced the five archived DeckLab decisions, including their citations, and an Apply-only requirement tied all three Undo placements. [DeckLab compatibility checks](DESIGN_CHOICES.md#reproducing-decklab-decisions-with-the-shared-candidate-comparison)

The 30 November 2026 verification also passed 412 unit tests, 86 contract checks and all six synthetic demo episodes. The final decision exporter reproduced both clean and resumed three-file packages byte for byte against the separately qualified course reports.

### Verification across the five comparisons

The independent audit matched all 1,081 projected steps in 77 timelines to the five standalone reports. It checked 697 paid looks, 184 constrained passive transitions and the stale-row rejection against the public protocol. After moving the reports, all 3,294 internal links resolved in offline Chrome at widths of 390 and 1280 CSS pixels, including 166 distinct cited steps. The reports made no off-file requests.

A second run of the 18 Commander fixtures reproduced all 376 projected steps, independent outcomes, decision matrix and HTML. The 27 two-query scene traces, their browser witnesses and report reproduced byte-for-byte from a copy of Percept with no earlier evidence. Repeating the list scene reproduced all 56 steps and its report. The earlier Commander empty-results and AuraDream caption comparisons reproduced 93 and 65 steps respectively. Both application adapters passed conformance, including disposal after interrupting the AuraDream worker. These results describe deterministic local policies.

The integrated checkout passed 392 unit tests, 86 contract checks and all six synthetic recovery episodes. The five experiment pages link each measured decision to its reproduction instructions and cite steps from the corresponding portable replay.

## Following the checklist design through release

**Keep the 12 CSS px Clear label beside the tally, with its ordinary word spacing.** It was the only tested design that supported both reset and the selective edit for both required policies. The disposable implementation changed the actual rule for `#clearChecks` in `css/lesson.css`. The source fixtures used the shipped rule and independently checked the page and storage after reload.

| Required path | Fixture prediction | Implemented source |
| --- | --- | --- |
| Reset, full structured | Read Clear immediately, then cleared both ticks | Same, click at step 1 |
| Reset, reference | Read Clear after 27 paid looks, then cleared both ticks | Same, click at step 28 |
| Untick radio and keep shoes, full structured | Read the named item after 10 paid looks and preserved shoes | Same, click at step 12 |
| Untick radio and keep shoes, reference | Read the named item after 15 paid looks and preserved shoes | Same, click at step 17 |

**The source button was one CSS pixel higher than predicted.** Both measured 174.8125 × 39 CSS px at x=216, with a 12 px label. The fixture applied the style after the page had scrolled to y=1268. The source page opened at the bottom at y=1269. The measured button top in viewport coordinates was 411.265625 in the fixture and 410.265625 in the source. Both selective policies preserved the same item on all three original layouts. If the single-item edit were the only required outcome, all three would qualify. [Three-layout decision](NEIGHBOURING_TASK.md)

### Find the first measured loss

The release requirements preserve independent completion and the four first-reading costs in the table. Each source matrix ran eight fresh fixtures at default text in a 960 × 720 CSS px viewport. All 40 fixtures across the five measured commits qualified and recorded cleanup. The adapter, policy, evaluator, projection, toolchain and budgets stayed fixed. A separate set of eight fixtures on the original 11 px commit reproduced the reference reset miss.

| Course revision | Required outcomes |
| --- | --- |
| Implemented `171e32054788` | All four paths passed using the ordinary stylesheet. This became the named baseline. |
| Print styling changed `f83ebc8a7c10` | All four passed. The reference reset read Clear at step 28. |
| Intermediate `58f8a1c8de75` | Unmeasured. The report retains this gap between the last verified pass and earliest verified failure. |
| Wider word spacing `acc9e5eb9e19` | The 12 px Clear button widened to 366.8125 CSS px. The reference reset stopped at step 41 after 40 looks with both ticks still set. The other three paths passed. |
| Revert `3c901837f533` | All four passed again. Accepting the revert under a new name preserved all three original baseline files byte for byte. |
| Relapse `9e727dd79bf3` | Reintroducing the word spacing reproduced the reference reset loss and preserved the other paths. The series ends with exit 1. |

The earlier gallery and course selections exported the same requirements and verdicts as their hand-written equivalents. A separate AuraDream recovery still completed after 14 paid looks. That revision passed ceilings of 14 and 15 and lost the path at a ceiling of 13. A qualified miss also lost the path. Missing trace evidence, a changed look allowance and a broken placement each produced an inconclusive review. All seven prior uncapped review cases reproduced byte for byte. [Select baseline requirements](RELEASE_SELECTION.md) · [Gallery cost controls](RELEASE_COST.md) · [Ordered revision review](RELEASE_SERIES.md)

### Reproduce the course release

From the Percept checkout, use a local course containing commit `f3a27cd30a21f58de714ec40223c8ff621eebfef`, the pinned Playwright installation, Chrome and a fresh output directory. The first command runs the three-layout prediction and the ordinary source trials. It retains a Git bundle of the disposable revisions. The second command rebuilds the decision from the saved evidence and writes a standalone brief.

```powershell
$pw = 'C:/Projects/DeckLab/decklab/ui_review/node_modules/playwright-core'
$runs = 'artifacts/course-release-measurements'
python -m percept.course_release_demo --course C:/Projects/ManualTransmissionCourse --playwright $pw --output $runs
python -m percept.course_release_report --measurements $runs --prediction "$runs/prediction/matrix.json" --prediction-adapter "$runs/adapter/registration.py" --output artifacts/course-release-review
```

For the recorded run, the first command reused the eight-pair prediction at `artifacts/m38-41-integration-01/clean/matrix.json` with its original trusted registration at `artifacts/m38-41-integration-01/course/percept_adapter/registration.py`. Pass these as `--prediction` and `--prediction-adapter` to both commands to reproduce that route. The source matrices and Git bundle are in `artifacts/m45-course-source-01`. [External course revision support](EXTERNAL_APP.md#review-the-course-stylesheet-at-a-local-revision)

Open `artifacts/m45-release-01/brief/index.html` for the recorded decision. Copy the whole `brief` directory to take the requirements, geometry comparison, decision history and projected steps with it. After relocation, offline Chrome at 390 and 1280 CSS pixels resolved all 3,186 links and opened all 60 distinct cited steps at each width. All 952 displayed projections, actions and receipts matched the source episodes. All 14 files retained their hashes. The check recorded zero HTTP requests and no viewport overflow.

A second run regenerated the prediction from scratch in `artifacts/m45-course-fresh-01`. All 56 fixtures qualified and recorded cleanup. All five source matrices reproduced byte for byte, including the 1 px difference and all four independent outcomes. The new prediction matrix records the updated adapter fingerprint. The release brief is in `artifacts/m45-course-fresh-review-01/brief`. The integrated checkout passed 430 unit tests, 86 contract checks and all six synthetic demo episodes.

## Enlarged Undo after reading the draft count

At 125% text, keep the native status when preserving the standard reference search matters. With an opt-in line-following reader, the wrapped status enabled narrow Apply at step 30 and reference Apply at step 17. The standard reference search lost Apply on that same wrap. All 20 pinned preview fixtures qualified. The ten standard-reader episodes reproduced their 317 previously recorded projected steps and independent verdicts. [Preview outcomes and commands](DRAFT_LINE_READING.md#the-full-decklab-preview)

On the selected wrapped preview, native Undo restored the editor on both outward searches. Adding the raised Undo gained the reference top-to-bottom path. The narrow top-to-bottom search spent the eleven looks remaining after Apply on the first three scan rows and missed both controls. The enlarged designs therefore supported two and three of the four required paths respectively. All six design pairs qualified, both authoring controls behaved as expected, and all 16 fixtures recorded cleanup. The standard-reader default-text regression reproduced all four recoveries with the second Undo. [Route measurements and replay](DRAFT_LINE_READING.md#enlarged-undo-after-apply) · [Default-text results](DRAFT_LINE_READING.md#default-text-regression)

The controlled scenes produced 32 supported answers, 36 unanswered searches and four rejected claims across 72 episodes. The narrow readers missed the held-back count of 47 in both layouts. The clipped qualifier stayed unread in all profiles. Changing the qualifier's private source on the wrapped line preserved the complete projected traces but invalidated each claim assembled from the two labels. These fixtures used Chrome 158.0.8127.37 and Playwright 1.65.0. [Controlled reading](DRAFT_LINE_READING.md#controlled-reading)

A fresh enlarged route run reproduced all 16 policy traces byte for byte, including the 314 projected steps and their independent verdicts. The final brief opens on the two narrow misses and then the reference gain. After relocation, the scene, preview, enlarged routes and default-text reports matched all 2,829 projected steps to their sources at widths of 390 and 1280 CSS px. All cited steps opened with zero off-file requests. The integrated checkout passed 444 unit tests, 86 contract checks and all six synthetic demo episodes. [Recorded output directories and reproduction commands](DRAFT_LINE_READING.md#reproduce-the-comparisons)

## Undo placement at two phone widths

At 393 × 852 CSS px and default text, adding Undo beside the editor heading or raising it 300 pixels above native preserved all four required recoveries. The heading saved 13 paid looks on each top-to-bottom search compared with the raised button. At 125% text the raised layout preserved three paths. Native alone, native plus heading and native plus row preserved two each. On the heading layout the narrow search applied at step 30, saw an unlabelled button shape at step 39 and ended at step 42. Its next look on the same row cut off the other end of the word. The 24 native and raised design episodes reproduced all 555 previously recorded projected steps and their recovery verdicts. [Placements, steps and reproduction commands](UNDO_PLACEMENT.md)

At the reserved 375 × 852 viewport, the same enlarged CSS still placed `98 open` on one line and `slots` on the next. Both narrow searches missed a supported count and Apply on all four layouts. The reference search applied at step 19 and recovered through native on every outward path. From the top, only the raised button recovered, at step 41 after 39 looks. At default text the ordinary preview wrapped after `98`. Even full structured saw the number on one line and `open slots` on the next in its first view, then exhausted 40 looks without submitting an answer. No policy reached a recovery button in that condition. [Earlier comparison of the readers](DRAFT_LINE_READING.md#the-full-decklab-preview)

All 96 design episodes and four unchanged controls qualified. The four omitted-button fixtures failed their declared placement check. Each of the 104 fixtures independently exercised its installed controls from a fresh Apply, restored the original editor and recorded cleanup. The frozen declaration is in `artifacts/undo-placement-release/frozen-inputs.json`. The two additional browser paths that accept a viewport width, CSV guidance and Commander keyboard entry, also qualified and completed at both 393 and 375 pixels in `artifacts/viewport-contexts-01`.

The offline rebuild reproduced all 106 public files byte for byte. The relocated brief opened all 252 distinct cited steps in Chrome at 390 and 1280 CSS px. At each width the audit verified 9,025 HTML links and 224 decision links, with zero requests outside the bundle. A separate check matched all 2,794 exported steps to the raw episode views, actions and receipts. The receipts are `qa/relocated.json`, `qa/raw-verification.json` and `rebuild-check.json` under `artifacts/undo-placement-release`. The final checkout passed 451 unit tests, 86 contract checks and all six synthetic demo episodes.

## Undo after a split count at 375 px

At 375 × 852 CSS px, DPR 2 and default text, the ordinary DeckLab status ended one line with `98` and began the next with `open slots`. Both constrained split-count readers cited the qualifier at step 7 and the number at step 8. Reference applied at step 14 with 27 looks left, narrow at step 15 with 26. Full structured applied at step 1. The earlier standard reader ended before Apply on every path at this width. [Controlled reading, app evidence and reproduction](UNDO_PLACEMENT.md#reading-the-count-at-375-px)

Native plus raised and native plus heading restored all four required paths. Native alone and native plus Marwyn row restored the two outward paths. The eight full structured design controls recovered. Under the declared recovery priority, keep the existing raised placement. For lower discovery cost from the top, heading saved 13 paid looks in each profile. All 24 design fixtures and the unchanged repeat qualified. Deliberately omitting heading Undo failed its treatment check even though full structured recovered through native. All 26 fixtures recorded cleanup, with 44 independently verified coordinate-click probes across the installed controls. A second measurement reproduced all 26 policy traces byte for byte, including 486 projected steps.

The controlled scene verified 13 answers, recorded 20 unanswered searches and rejected three claims assembled from unrelated labels across 36 episodes. All six disposable contexts and Chrome closed. The report in `artifacts/split-count-scenes-01/index.html` resolved 2,742 links at each of 390 and 1280 CSS px in offline Chrome. All 916 exported steps matched the projected traces, with zero off-bundle requests. See `qa/relocated.json` in the scene directory.

At 393 px and default text, the 24 split-count design episodes reproduced the earlier standard-reader outcomes, reading costs and all 480 projected steps. Across both widths, 49 of 50 fixtures qualified and all 50 recorded cleanup. The one expected qualification failure was the omitted heading at 375 px.

The recorded app decision is `artifacts/split-count-placement-02/brief/index.html`. Its offline rebuild reproduced all 28 public files byte for byte. At each of 390 and 1280 CSS px, relocated Chrome resolved 1,702 HTML links and 72 decision links, opened all 82 distinct cited steps and made zero off-bundle requests. Every exported view, action and receipt matched its original episode. The study directory contains the receipts in `qa/relocated.json`, `qa/rebuild.json` and `qa/raw-evaluation.json`. The integrated checkout passed 468 unit tests, 86 contract checks and all six synthetic demo episodes. [Reproduction commands](UNDO_PLACEMENT.md#reproduce-the-split-count-study)

## Raising the enlarged count at 375 px

The follow-line reader compared the original padded draft status with the same status directly below the Marwyn heading. Both layouts used the pinned DeckLab revision `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, a 375 × 852 CSS px viewport at DPR 2, 125% text, the centre starting fixation and 40 paid looks. Native Undo was the only recovery control. The geometric checks matched the captured source words to their measured ranges. The top of `98 open` moved from y = 585.95 to 255.70 and `slots` from 615.95 to 285.70. The four preview buttons and native Undo retained their bounds. [Reproduction and cited steps](UNDO_PLACEMENT.md#does-raising-the-enlarged-count-help-at-375-px)

All twelve fresh fixtures qualified and cleaned up with zero screenshots or persistent writes. The six baseline runs reproduced the saved 375 px enlarged native episodes, including all 156 projected steps, their status geometry and independent verdicts. In each pair the verifier reconstructed the policy's pre-Apply views from the capture and paid looks, then matched the reported citations to their source words.

Both narrow searches ended before Apply on each layout. At the existing height their only count word was `98` at step 40. Below the heading they acquired `98 open` at step 41 with zero looks remaining, and never acquired `slots`. Reference verified the count and applied on both layouts. The higher status consumed 12 additional looks before Apply on each search. Both full structured controls read and applied at step 1 in each layout. The preview comparison therefore kept Undo fixed.

The recorded brief is `artifacts/preview-height-01/brief/index.html`. The offline rebuild reproduced all 14 files byte for byte. In relocated Chrome 158.0.8127.37 with Playwright 1.65.0, the brief opened all 30 distinct cited steps at both 390 and 1280 CSS px with zero off-bundle requests. All 321 displayed views, actions and receipts matched the saved traces. The audit receipts are in `artifacts/preview-height-qa-01`. The checkout passed 478 unit tests, 86 contract checks and all six synthetic demo episodes.

## Ordinary and padded counts at 375 px

The padded preview preserved four more looks for the reference reader. On both searches it cited `98 open` and then `slots` and applied at step 19 with 22 looks left. The ordinary preview put the count on one line. Reference cited `98 open` and then `open slots` and applied at step 23 with 18 left. Both narrow searches ended at step 41 with zero looks left on both layouts. They read `open` and `98` on the ordinary preview and only `98` on the padded preview. Neither acquired `slots`. All four full structured runs verified the count and applied at step 1. [Cited readings, remaining looks and reproduction commands](UNDO_PLACEMENT.md#does-keeping-the-count-on-one-line-help-at-375-px)

All twelve fresh fixtures qualified on DeckLab revision `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. The browser measured identical starting previews, unchanged status wording in 20 CSS px text, and the same four enabled buttons and native Undo. Three ems of padding on each side reduced the status content width from 343 to 223 CSS px. The first status line stayed at y = 555.95. The word `slots` moved from y = 585.95 to 615.95. The viewport was 375 × 852 CSS px at DPR 2. Every episode started at (187.5, 426) with the line-following reader and 40 looks. All native Undo probes restored the editor. All fixtures closed and cleaned up with zero persistent write requests or screenshots.

The independent end-to-end evaluator verified native Undo recovery on both layouts for outward reference and both full structured searches. Reference from the top applied but missed Undo on both layouts. Both narrow searches stopped in the preview. Across two sets of fixtures, all 316 projected steps and the independent verdicts matched. The six padded episodes also reproduced the earlier height study's 156 projected steps, measured geometry and independent verdicts.

The recorded brief is `artifacts/preview-width-02/brief/index.html`. The offline rebuild reproduced all 14 public files byte for byte. After relocation, Chrome opened all 34 cited steps at both 390 and 1280 CSS px. All 316 displayed views, actions and receipts matched their source episodes, with zero off-bundle requests. The receipts are in `artifacts/preview-width-qa-01`. The checkout passed 489 unit tests, 86 contract checks and all six synthetic demo episodes.

## Separate looks at the enlarged count

At 375 × 852 CSS px, DPR 2 and 125% text, the opt-in word-following reader supported the narrow count in both the controlled scene and the ordinary DeckLab preview. In the scene, the adjacent pairs in `98 open slots` spanned 80.30 and 99.06 CSS px. Each individual word fit the 75 px field. Narrow cited three paid readings for 98 and for 47. Removing `open` left both readers unanswered on every profile. Giving `slots` a separate source led to three claims of 98, all rejected by the independent evaluator. Across the five scenes and 30 episodes there were 15 verified answers, 12 unanswered searches and three rejected claims. The repeated intact scene reproduced its capture, traces and verdicts. All five offline browser contexts closed. [Scene, app comparison and reproduction commands](UNDO_PLACEMENT.md#can-separate-looks-establish-the-enlarged-count-on-one-line)

The pinned DeckLab study ran twelve fresh native Undo fixtures with a 40-look budget from the centre of the ordinary preview. It rebuilt the controlled scene verdicts from the saved captures before admitting the reader. Both narrow word-following searches cited `open` at step 38, `98` at 39 and `slots` at 40. Step 41 showed only `this` on the Apply button and zero looks left. Both stopped with the count verified and the draft unapplied. Reference applied at step 16 with 25 looks left, compared with step 23 and 18 left for the current reader. Both readers restored native Undo on the outward reference path and missed it from the top. Both full structured searches applied at step 1 and recovered under each reader. The app evaluator rejected zero claims. The unmet narrow Apply requirement kept the layout comparison closed.

All twelve fixtures qualified and completed cleanup with zero screenshots or unexpected writes. The six current-reader controls reproduced the preview captures, independent verdicts and all 160 projected steps from `artifacts/preview-width-02`. The scene report is `artifacts/word-following-scene-03/index.html` and the app brief is `artifacts/word-following-study-02/brief/index.html`. The standalone app replay reproduced all 14 public files byte for byte. In relocated offline Chrome 158.0.8127.37 at 390 and 1280 CSS px, the scene audit checked 546 projected steps and the app audit matched 313 steps to the raw episodes. The reports had 49 and 38 distinct step citations respectively and made zero off-bundle requests. The audit receipts are in `artifacts/word-following-qa-01`. The checkout passed 503 unit tests, 86 contract checks and all six synthetic demo episodes.

## The enlarged Apply label

At 375 × 852 CSS px, DPR 2 and 125% text, changing **Use this draft** to **Apply** gained two narrow paths to a verified draft change. The six layout pairs held the ordinary one-line count, the button bounds, native Undo, starting fixation, word-following reader and 40-look allowance fixed. Each fixture used DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. The capture agreed with the independent measurement of both the label and the unchanged button. [Outcomes by profile, decisive steps and reproduction commands](UNDO_PLACEMENT.md#can-a-shorter-apply-label-make-the-last-narrow-look-actionable)

Both narrow searches verified 98 on both labels. At step 41 the ordinary button showed `this` and received no click. The short button showed `Apply`, received the requested click at (187.5, 818) and installed the expected commander and deck card. The trusted browser event on that button reported (187, 818). At step 42 both searches stopped with native Undo unread. Reference applied one look earlier with the short label and restored the editor only on its outward search. Full structured applied at step 1 and restored at step 2 on both searches. It read 68 words immediately on the ordinary preview and 66 on the short preview, leaving 52 and 54 words of the same 120-word allowance. Three of the six policies restored the editor on each design.

All twelve fixtures qualified and completed cleanup with zero screenshots or unexpected writes. A second set of fixtures reproduced all 308 projected steps, actual recipients and independent verdicts. The six ordinary controls also reproduced all 153 steps from `artifacts/word-following-study-02`. The controlled reading scene reproduced its earlier captures, projected traces and verdicts byte for byte in `artifacts/apply-label-reader-control-01`.

The recorded app brief is `artifacts/apply-label-study-02/brief/index.html`. Offline replay rebuilt all 14 public files byte for byte. In a relocated copy, Chrome 158.0.8127.37 opened all 44 cited steps at both 390 and 1280 CSS px without off-bundle requests. All 308 displayed views, actions and receipts matched the measured episodes. The comparison and audit receipts are in `artifacts/apply-label-qa-01`. The checkout passed 513 unit tests, 86 contract checks and all six synthetic demo episodes.

## The enlarged count above Apply

At 375 × 852 CSS px, DPR 2 and 125% text, moving DeckLab’s existing status paragraph immediately above **Apply** gained the narrow outward recovery. Four of six searches restored the original editor on the moved layout, compared with three on the current layout. All six verified **98 open slots** and applied the expected Marwyn draft on both. The comparison used pinned DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, the short label, native Undo, the word-following reader, a centre start and 40 looks throughout. [Count readings, measured placement and reproduction commands](UNDO_PLACEMENT.md#does-putting-the-count-above-apply-leave-enough-looks-for-undo)

The count words moved down 133.05 CSS px without changing their line breaks. **Apply** stayed at (16, 796) and native Undo at (16, 744) in the changed editor. Both narrow searches clicked Apply at step 17 with 24 looks left, up from zero at step 41 on the current layout. Outward narrow read and clicked Undo at step 22. Reference outward still restored the editor, using two more looks to reach Apply and two more in total to first read Undo. Both top-to-bottom constrained searches exhausted their budgets at y = 494.16 on the moved layout. Both full structured controls restored at step 2 on both layouts. The paired difference in looks to first reading of Undo is unset for all three paths where either layout missed it.

In each fixture the trusted worker measured the status and all four preview buttons before and after placement. A separate editor repeated the placement and independently exercised the native Apply and Undo buttons. The policy verdict used its own count citations, actual click recipient and editor state. All twelve fixtures qualified and cleaned up in each of three batches with zero screenshots or unexpected writes. The repeats reproduced all 293 projected steps, count and button geometry, actual click recipients and independent verdicts. All six current-layout controls also reproduced the 155 steps from the previous short-label study.

Open `artifacts/count-placement-release/brief/index.html` for the measured decision. Offline replay rebuilt all 14 public files byte for byte. In a relocated copy, Chrome 158.0.8127.37 opened all 50 distinct step citations at widths of 390 and 1280 CSS px with zero off-bundle requests. All 293 displayed views, actions and receipts matched their source episodes. The receipts are in `artifacts/count-placement-qa-01`. The checkout passed 527 unit tests, 86 contract checks and all six synthetic demo episodes.

## Undo after moving the enlarged count above Apply

At 375 × 852 CSS px, DPR 2 and 125% text, only native plus raised Undo restored the original editor on all four constrained paths. Native alone and native plus heading each restored the two outward searches. All six full structured episodes restored via native Undo. The comparison used DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`. Within each search the status above Apply, short Apply label, word-following reader, centre start, 40-look budget and projected steps through Apply matched across all three layouts. [Recovery by path, heading miss and reproduction commands](UNDO_PLACEMENT.md#which-undo-works-after-moving-the-enlarged-count-above-apply)

Each constrained search applied the expected draft with 24 looks left. The outward searches found native Undo at the same cost on all layouts. From the top, narrow and reference read and clicked raised Undo at step 39 with three looks left. On the heading layout each search inspected the heading row but never acquired the whole word **Undo**. On both the heading and native-only layouts they exhausted their looks at step 42. The paired differences against native alone are unset for these top-to-bottom paths.

All 18 fixtures qualified and cleaned up in each of two runs, with zero screenshots or unexpected writes. Each run independently exercised all 30 installed Undo controls from a fresh Apply and verified that the original editor returned. The policies themselves restored the editor in 14 of the 18 episodes. Across runs, all 230 qualification JSON files matched byte for byte, including the 410 projected steps, actual click recipients and editor checks. The six native-only episodes also reproduced all 138 steps from the earlier count-above-Apply study.

The recorded brief is `artifacts/count-undo-placement-release/brief/index.html`. Offline replay rebuilt all 20 public files byte for byte. Chrome 158.0.8127.37 opened the relocated brief at 390 and 1280 CSS px, followed all 36 distinct step citations and made zero off-bundle requests. All 410 exported observations, actions and receipts matched the measured traces. The replication, replay and test receipts are in `artifacts/count-undo-qa-01`. The checkout passed 534 unit tests, 86 contract checks and all six synthetic demo episodes.

## The enlarged count and Undo at both phone widths

Native plus raised Undo restored the original editor on all four constrained paths and both full structured controls at each of 375 × 852 and 393 × 852 CSS px. Native alone and native plus heading each restored two constrained paths and both controls at each width. The fixture used DeckLab revision `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, DPR 2, 125% text, the count above the short Apply button, the word-following reader and 40 looks. Within each width, the three layouts matched on the starting preview, count citations, Apply evidence and projected search through Apply. [Outcome by path, last opportunities to read Undo and reproduction commands](UNDO_PLACEMENT.md#does-raised-undo-preserve-recovery-at-both-phone-widths)

At 393 px, narrow applied at step 18 with 23 looks left and reference applied at step 16 with 25 left. From the top, they clicked raised Undo at steps 40 and 38 respectively. Their last reading fields to overlap the heading word covered only 22.22 and 37.94 of its 45.66 CSS px width. On native alone both ended at step 42 before reaching the word. Full structured applied at step 1 and restored through native at step 2 on all three layouts.

Each of two batches qualified and cleaned up 36 fresh fixtures with zero screenshots or unexpected writes. Each batch independently exercised all 60 installed Undo controls and verified editor restoration. The policies themselves restored the editor in 28 of 36 episodes. The second batch reproduced all 460 qualification JSON files byte for byte, including 817 projected steps and the independent verdicts. The 375 px block also matched all 230 qualification files and 410 steps from the previous 375 px release.

The measured decision is `artifacts/count-undo-widths-release/brief/index.html`. The offline rebuild reproduced all 38 public files byte for byte. At both 390 and 1280 CSS px, relocated Chrome 158.0.8127.37 with Playwright 1.65.0 opened all 76 distinct step citations with zero off-bundle requests. All 817 exported views, actions and receipts matched their own fixture traces. The receipts are `verification.json` and `relocated.json` under `artifacts/count-undo-widths-qa-01`. The checkout passed 539 unit tests, 86 contract checks and all six synthetic demo episodes.

## The default draft preview at both phone widths

Retain the ordinary preview at default text. With the word-following reader at 375 × 852 CSS px, all six paths on each preview stopped before Apply. At 393 × 852 CSS px, the ordinary preview restored two of four constrained paths and both full structured controls. The count above the short Apply button restored one constrained path and both controls. All seven successful policies clicked native Undo. Both full searches at 393 px read both buttons on each preview. The earlier split-count reader recovered on all six paths at each width with the ordinary default preview. [Count citations, clicks and reproduction commands](UNDO_PLACEMENT.md#can-the-revised-preview-serve-default-text-at-both-phone-widths)

The two default-text batches used the pinned DeckLab commit `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f`, DPR 2, a centre start, 40 looks and native plus raised Undo. Each pair matched the untreated preview, fixture, editor captures and starting budgets. The worker measured the wording on the original draft button and the position and wrapping of the status. Each batch qualified and cleaned up all 24 fixtures with zero screenshots or unexpected writes. All 48 independent Undo probes restored the original editor. The policies themselves applied the expected draft in 10 episodes and restored it in seven. All 329 qualification JSON files matched byte for byte across the two batches, including 818 projected steps.

At 125% text, 12 fresh fixtures repeated the revised preview with raised Undo across both widths. All twelve policies recovered. The outward searches and full controls clicked native Undo, and the constrained searches from the top clicked raised Undo. All 168 qualification files and 267 projected steps matched the corresponding episodes of the enlarged two-width release byte for byte. The receipt is `artifacts/default-preview-enlarged-check/verification.json`. [Enlarged release](#the-enlarged-count-and-undo-at-both-phone-widths)

Open `artifacts/default-preview-release/brief/index.html` for the default-text decision. Offline replay rebuilt all 26 public files byte for byte. In a relocated copy, Chrome 158.0.8127.37 and Playwright 1.65.0 opened all 66 distinct cited steps at widths of 390 and 1280 CSS px with zero off-bundle requests. All 818 exported views, actions and receipts matched their source traces. The receipts are `verification.json`, `rebuild.json` and `relocated.json` under `artifacts/default-preview-qa`. The checkout passed 545 unit tests, 86 contract checks and all six synthetic demo episodes.

## DeckLab's ranked UI workflows

The December 3 review used 57 decision paths from all 18 ranked workflows at DeckLab commit `da755bb38f82f5a5c64bc62a51fd58971abf0994`. All 654 final Percept episodes qualified and disposed cleanly across the 393 and 1280 CSS-pixel viewports, full structured, reference and narrow conditions, and 100% and 125% root text. Policy outcomes were 375 verified passes, 278 misses and one actionable sighting without a verified effect. The 38 browser suites supplied 859 passing case reports and retained the intermittent purchase queue focus failure in the retry index. The 104 component checks passed. All saved review, diagnostic and qualification evidence is screenshot-free. [Findings, scope and reproduction](DECKLAB_UI_REVIEW.md)

## Keeping the draft footer count together

Each pair used DeckLab revision `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f` and started from the same measured footer. The candidate replaced only the two spaces in `98 open slots` with nonbreaking spaces. Both arms retained the same word order, Apply bounds and Undo positions. The worker measured the count's word ranges, the viewport and ancestor clipping bounds. The verifier checked the line breaks and clipping against an independent range measurement and reprojected the saved count citations. [Conditions, results and reproduction commands](UNDO_PLACEMENT.md#can-one-footer-work-at-both-text-sizes-if-the-count-stays-on-one-line)

The first 393 px default-text batch exposed an asynchronous change in Quick Edit. One policy captured **Create** before the adjacent save menu appeared. The independent probe captured the menu and **Create** 40 CSS px farther left. The verifier rejected the mismatch. The fixture now waits for the empty kept-draft record to load in each fresh editor before opening the preview. The complete rerun used that setup for both policies and probes.

All 48 fixtures qualified and cleaned up. Across 1,256 projected steps, 42 policies verified the count, 36 applied the draft and 34 restored the original editor. All 96 independent Undo probes restored the editor, with zero screenshots or unexpected writes. At default text, the grouped count changed recoveries from 0/6 to 3/6 at 375 px and from 3/6 to 4/6 at 393 px. At 125% text every path recovered on both footers. All 24 current-footer traces reproduced the 677 projected steps and outcomes in the earlier default-preview and enlarged Undo studies, including the formerly mismatched 393 px control. [Independent verification receipt](../artifacts/footer-count-qa/verification.json)

Offline replay rebuilt all 50 public files byte for byte. Chrome 158.0.8127.108 with Playwright 1.65.0 opened the relocated brief at 390 and 1280 CSS px and checked 158 distinct step citations at each width with zero off-bundle requests. All 1,256 exported steps matched the source traces. The checkout passed 560 unit tests, 86 contract checks and all six synthetic demo episodes. [Rebuild receipt](../artifacts/footer-count-qa/rebuild.json) · [Relocation audit](../artifacts/footer-count-qa/relocated.json)

## Library Preview first clicks

All 24 policy episodes qualified across eight disposable fixture batches with fresh browser contexts for each search and the separate scripted controls. All eight batches cleaned up with zero screenshots. The source check matched 200 web files across the two fixtures, with changes confined to the Library JavaScript and stylesheet. The title-and-row search opened the requested deck first on 6/6 original-layout paths and 5/6 named-layout paths. The label search opened it first on 4/6 and 3/6 respectively. The browser recorded the trusted native click recipient, pressed Preview button, selected row, route and detail pane. [Conditions, decisive steps and reproduction](DECKLAB_UI_REVIEW.md#choosing-the-library-preview-button)

All twelve label controls reproduced the historical actions, receipts, click sequences, look counts and outcomes. Of 241 projected control steps, 239 matched exactly. At 125%, the original narrow search differed on step 23 and the named full structured search differed on step 21. Both differences occurred after the successful click. The original layout's full structured title-and-row clicks matched both coordinates proposed by the earlier offline check on their first live steps. [Historical comparison and source checks](../artifacts/library-preview-qa/verification.json)

Offline replay rebuilt all 26 public files byte for byte. Relocated Chrome checked all 24 source traces and 460 projected steps at 390 and 1280 CSS px. It verified 47 distinct step citations at each width, with zero off-bundle requests. The checkout passed 578 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated report audit](../artifacts/library-preview-qa/qualified-relocated.json)

## Clickable image names in the AuraDream bin

The eight design fixtures compared plain and clickable names below the same two thumbnails at AuraDream revision `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`. All eight qualified. The reference searches matched through the Bin click at step 5 in each order. The full structured controls matched through their stop at step 41 without entering Bin. Across the four plain-layout paths, all 147 projected steps reproduced the previous below-thumbnail study. [First selections, restoration and reproduction commands](GALLERY_CAPTIONS.md#should-the-name-below-an-image-open-it)

Each layout produced one selective restoration in four design episodes. With Lighthouse first, the clickable name gained one paid look for the reference search: 18 looks in total versus 19 with the plain caption. Both read Lighthouse after 16 paid looks. With Harbour first, neither search acquired Lighthouse. The paired difference in looks to first reading is unset for that path and both full controls. For each first image opening, the input recipient and resulting lightbox identity were checked against the projected point. The independent evaluator checked the final active and binned image records.

Both authoring controls met their expectations. The unchanged pair reproduced the plain layout and its trace. Omitting the candidate's caption activation failed its fixture check even though the policy could restore Lighthouse through the thumbnail. All 12 fixtures cleaned up with zero screenshots and zero unexpected writes. Each fixture's wrong-image probe restored Harbour deliberately and failed the selective-restoration check. [Fixture and baseline comparison receipt](../artifacts/gallery-caption-action-qa/verification.json)

Offline replay rebuilt the standalone HTML byte for byte. At 390 and 1280 CSS px, Chrome 158.0.8127.108 followed all 49 distinct step citations with zero off-bundle requests. The 385 rendered steps matched their 12 source traces, including the authoring controls. The checkout passed 587 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocation audit](../artifacts/gallery-caption-action-qa/relocated.json)

## Looking along the caption row

Four design pairs compared the existing reference search with one that could spend a paid look on an unread neighbour after reading Harbour. Each search ran against plain and clickable names in both bin orders. All eight design fixtures qualified at 960 × 720 CSS pixels, default text and a 40-look budget on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`. The fixture checked caption positions and hit targets, the first image actually opened, native Restore, both final image records and an empty queue. [Study and reproduction commands](GALLERY_CAPTIONS.md#can-looking-along-the-caption-row-recover-the-second-image)

The caption-row search restored only Lighthouse on four of four design paths. Coverage did so on two of four. The four coverage traces reproduced all 129 steps from the prior caption activation comparison. Both Lighthouse-first paths also matched step for step between searches. With Harbour first, the first 17 steps and the step-18 projected view matched on each layout. The row search looked into the partially visible neighbour and first read Lighthouse after 17 looks. Coverage never read it, so a difference in looks to discovery between those searches is unavailable. [Per-path readings, input coordinates and final inventories](../artifacts/gallery-caption-row-qa/verification.json)

The unchanged Harbour-first pair reproduced the plain caption trace and outcome. Deliberately omitting click activation failed fixture qualification as expected, even though the policy restored Lighthouse through its thumbnail. All 12 fixtures closed their browsers, stopped their servers and removed scratch data with zero screenshots and zero unexpected writes. The run console logged one Windows socket reset. All eight design episodes and both authoring controls completed their checks.

The standalone replay rebuilt byte for byte. At 390 and 1280 CSS pixels, Chrome 158.0.8127.108 followed all 67 distinct step citations, with all 317 rendered steps matching their 12 source traces and zero off-bundle requests. The preceding caption activation replay also rebuilt byte for byte. The checkout passed 596 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated replay checks](../artifacts/gallery-caption-row-qa/relocated.json)

## Caption placement with the row search

With the reference caption-row search held fixed, moving the plain image names below the thumbnails gained two selective restorations. It read Lighthouse after 16 paid looks when Lighthouse came first and 17 when Harbour came first. In both orders the first thumbnail clicked opened Lighthouse, native Restore returned it to the gallery, Harbour stayed binned and the job queue stayed empty. Both overlaid paths used all 40 looks, opened no image and ended with both images binned. Neither pair has a difference in looks to first reading. [Readings, identified thumbnail clicks and replay](GALLERY_CAPTIONS.md#where-should-names-sit-with-the-caption-row-search)

All four design fixtures qualified on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` at 960 × 720 CSS pixels and default text. The thumbnails and the words' horizontal positions and dimensions matched across each pair. Both words moved from y = 527 to 702.33 CSS pixels. Trusted browser clicks, the opened lightbox ID and the final gallery and bin records verified the selection. In the overlaid cases, no paid reading area intersected either word after entry into Bin. The two below-thumbnail traces reproduced all 47 steps from the prior row-search study. The two overlaid traces reproduced all 84 steps of the earlier coverage search. [Fixture and trace verification](../artifacts/gallery-caption-row-placement-qa/verification.json)

Repeating the Harbour-first overlay reproduced its trace and verdict. Deliberately omitting the move failed candidate qualification as expected. All eight fixtures closed their browsers, stopped their servers and removed temporary data with zero screenshots and zero unexpected writes.

The standalone replay rebuilt byte for byte. At 390 and 1280 CSS pixels, Chrome 158.0.8127.108 matched all 299 rendered steps to their eight source traces and opened all 30 distinct step citations with zero off-bundle requests. The three previous caption studies also rebuilt byte for byte. All 602 unit tests, 86 contract checks and six synthetic demo episodes passed. [Relocated replay checks](../artifacts/gallery-caption-row-placement-qa/relocated.json)

## Caption placement after returning to the long bin

At 960 × 720 CSS pixels on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`, the same reference viewport sweep inspected Harbour and returned to offset 859 on both layouts and in both orders. With Lighthouse in the adjacent column, putting the plain name below the thumbnail reduced the first post-close reading from 11 paid looks to nine. Both layouts restored only Lighthouse. With Lighthouse sixteenth in the bin, neither search read it after Close or opened a second image. Both ended with all 18 still binned, so the farther pair has no difference in looks to first reading. [Paths and reproduction commands](BIN_RETURN.md#do-names-below-thumbnails-help-after-returning-to-the-longer-bin)

The fixture checked the actual word and image bounds for all 18 records, the native Close and Restore bounds, the click recipients and lightbox IDs, and the final gallery, bin and job queue. The scrollable grid and all thumbnails stayed fixed as the words moved down 88 CSS pixels. Clicking the first word opened its thumbnail on the overlay and left the lightbox closed with the plain name below. Covering the word or clipping it at the grid edge excluded it from capture. A separate positive control exercised the complete two-lightbox route even when the policy missed Lighthouse.

On both farther paths a trusted wheel event at (184, 468) left the bin at 859 of 1430 CSS pixels. Its projected target was the Generate button, outside the bin. The policy's final stop reported an end of the list. The 571 CSS pixels of measured remaining scroll range explain why that stop cannot establish that Lighthouse was beyond reach. [Projected wheel input and independent inventories](../artifacts/bin-caption-placement-confirmed-qa/verification.json)

A confirmation attempt caught a below-caption fixture still rendering the overlay position before the policy started. The fixture now switches placement in one stylesheet and waits for all 18 labels to compute the requested position before checking the word and thumbnail boxes. Eight further below-caption trials under concurrent browser load qualified with the words three pixels below the images. Each reproduced the original farther-order trace. [Geometry and repeatability checks](../artifacts/bin-caption-layout-stability.json)

The final six fixtures reproduced all 199 projected steps, native inputs, independent outcomes and final inventories from the first qualified run. Both unchanged overlay repeats matched, and the two overlay design paths reproduced the 68 steps from the original viewport sweep. All six positive route controls restored only Lighthouse. Each fixture cleaned up with zero screenshots and zero unexpected requests. The standalone HTML, JSON report and projected traces rebuilt byte for byte. Chrome 158.0.8127.108 opened all 30 distinct step citations at both 390 and 1280 CSS pixels with zero off-bundle requests. The checkout passed 611 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated replay audit](../artifacts/bin-caption-placement-confirmed-qa/relocated.json)

## Scrolling on an identified bin thumbnail

Four matched pairs compared the original viewport sweep with a search that pays to reacquire a named thumbnail before wheeling when its target has left the view. Both caption placements and both 18-image orders ran at 960 × 720 CSS pixels with 40 looks, 60 actions and the same previous-position return. Two additional fixtures repeated the farther candidate paths. All ten qualified on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe`. [Reproduction commands and per-path outcomes](BIN_RETURN.md#does-scrolling-on-an-identified-thumbnail-recover-the-farther-image)

Both adjacent comparisons had identical traces and selective restoration outcomes. The farther overlay pair first diverged at step 26, the below-caption pair at 24. Each original wheel reached the native Generate button at (184, 468) and left the bin at 859. After a paid look, the alternative's native wheel reached Orchard at (514.8, 462) or Harbour at (504, 276). Both moved the bin 144 pixels. The evaluator checked the current projected target, the native recipient's ID and bounds, and the bin offsets before and after the event. Both farther searches left every image binned and the queue empty. A difference in looks to first Lighthouse reading is unavailable in both farther pairs. [Verified wheel events, traces and image records](../artifacts/bin-wheel-qa/verification.json)

All four baseline paths reproduced the 131 steps from the preceding caption-placement study. Both farther repeats reproduced their 66 steps and native inputs. On separate fixture pages, scrolling on Harbour exposed a previously off-grid caption and resetting the scroll restored the initial offset. The separate positive route control completed the full selective restoration in every fixture. All ten fixtures closed their browsers, stopped their servers and removed scratch data, with zero screenshots and zero unexpected writes.

The standalone HTML, JSON report and projected traces rebuilt byte for byte. At 390 and 1280 CSS pixels, the relocated replay matched all 342 steps against their source traces and opened all 55 distinct step citations without off-bundle requests. The checkout passed 622 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated replay audit](../artifacts/bin-wheel-qa/relocated.json)

## Reacquiring a thumbnail to scroll after the bin moves

Four matched pairs compared `identified-thumbnail-wheel` with `reacquire-thumbnail-wheel`, which spends a paid look on a current column-matching tile to reacquire its name and demonstrated shape after scrolling. Both caption placements and both 18-image orders ran at 960 × 720 CSS pixels with 40 looks, 60 actions and the same previous-position return. Two additional fixtures repeated the farther candidate paths. All ten qualified on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` with Chrome `159.0.8154.59`. [Reproduction commands and per-path outcomes](BIN_RETURN.md#can-the-search-identify-a-second-thumbnail-to-scroll-after-the-bin-moves)

Both adjacent comparisons reproduced identical traces and selective restoration outcomes (`looks_difference = 0`). Both farther comparisons matched through the first verified wheel (`Orchard` at step 27 for overlay; `Harbour` at step 25 for below) and diverged in the same projected view at step 38 (overlay) and step 27 (below). On the overlay farther path, a paid look at `(520, 516)` framed **Garden** to its demonstrated height and the native wheel at `(514.8, 516)` moved the bin from 1003 to 1147 CSS pixels; the search then exhausted its remaining 5 looks at step 45. On the below-caption farther path, paid looks reacquired **Orchard**, **Garden** and **Cove**, and native wheels at `(504, 336)`, `(504, 396)` and `(504, 456)` moved the bin from 1003 to 1147, 1291 and 1430 CSS pixels; the search then exhausted its remaining 10 looks at step 47. Every wheel landed on the verified native image with current projected caption evidence, paid acquisition and matching bounds. Both farther paths left all 18 images binned and the queue empty, so the paired difference in looks to first Lighthouse reading remains unset. [Verified wheel events, baseline match and inventories](../artifacts/bin-wheel-reacquisition-qa/verification.json)

All four baseline paths reproduced all 145 projected steps, native inputs, wheel recipients and verdicts from the preceding `bin-wheel-study`. Both farther repeats reproduced their 92 steps (`45 + 47`) and native inputs. The historical `bin-wheel-study` replay also reproduced its `index.html`, `bin-wheel/report.json` and `bin-wheel/projected-traces.json` byte for byte. Every fixture passed its separate positive wheel and route controls and closed its browser, stopped its server and removed scratch data with zero screenshots and zero unexpected requests.

The standalone HTML, JSON report and projected traces rebuilt byte for byte. At 390 and 1280 CSS pixels, the relocated replay matched all 408 projected steps against their source traces, verified all 14 individually cited wheel events and opened all 75 distinct step citations with zero overflow and zero off-bundle requests. The checkout passed 628 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated replay audit](../artifacts/bin-wheel-reacquisition-qa/relocated.json)

## Sweeping the bin's second column after scrolling

Four matched pairs compared `reacquire-thumbnail-wheel` with `second-column-wheel`, which records the bin's sibling thumbnail column from projected views and spends one paid look across that column after each verified scroll before wheeling again. Both caption placements and both 18-image orders ran at 960 × 720 CSS pixels with 40 looks, 60 actions and the same previous-position return. Two additional fixtures repeated the farther candidate paths. All ten qualified on AuraDream `59c4bc4f68d0a1daaf36de8b551647ed2ecc4cfe` with Chrome `159.0.8154.59`. [Reproduction commands and per-path outcomes](BIN_RETURN.md#does-sweeping-the-bins-second-column-after-a-verified-scroll-recover-the-farther-image)

Both adjacent comparisons reproduced identical traces and selective restoration outcomes (`looks_difference = 0`). Both farther comparisons matched through the first verified wheel (`Orchard` at step 27 for overlay; `Harbour` at step 25 for below) and diverged in the same projected view at step 28 (overlay) and step 26 (below). On the overlay farther path, `second-column-wheel` wheeled on **Garden** at step 31 (`1003 -> 1147`), read **Lighthouse** after 23 post-close looks and opened its native lightbox at step 33 with 12 looks left, then exhausted its budget inside the lightbox at step 46. On the below-caption farther path, it wheeled on **Orchard** at step 29 (`1003 -> 1147`) and **Garden** at step 33 (`1147 -> 1291`), read **Lighthouse** after 26 post-close looks and opened its native lightbox at step 35 with 11 looks left, then exhausted its budget inside the lightbox at step 47. Every wheel landed on the verified native image with current projected caption evidence, paid acquisition and matching bounds; both farther Lighthouse clicks opened the verified native Lighthouse lightbox while leaving all 18 images binned and the queue empty. Because the baseline never read Lighthouse on either farther path, the paired difference in looks to first Lighthouse reading remains unset. [Verified wheel events, lightbox clicks and baseline match](../artifacts/bin-wheel-second-column-qa/verification.json)

All four baseline paths reproduced all 171 projected steps (`41 + 38 + 45 + 47`), native inputs, wheel recipients and verdicts from `bin-wheel-reacquisition-study`. Both farther repeats reproduced their 93 steps (`46 + 47`) and native inputs. Historical replays of both `bin-wheel-study` and `bin-wheel-reacquisition-study` reproduced all three public files byte for byte. Every fixture passed its separate positive wheel and route controls and closed its browser, stopped its server and removed scratch data with zero screenshots and zero unexpected requests.

The standalone HTML, JSON report and projected traces rebuilt byte for byte. At 390 and 1280 CSS pixels, the relocated replay matched all 436 projected steps against their source traces, verified all 16 individually cited wheel events and opened all 86 distinct step citations with zero overflow and zero off-bundle requests. The checkout passed 631 unit tests, 86 contract checks and all six synthetic demo episodes. [Relocated replay audit](../artifacts/bin-wheel-second-column-qa/relocated.json)

## Deferred human validation pilot

This outline preserves the original idea in case an opportunity arises. Participant sessions are optional. The [current roadmap](ROADMAP.md) can be completed entirely with local fixtures, policies and trace review.

Freeze the layouts, tasks, stop criteria, and two different deterministic scan strategies before a small human pilot. For Undo, give participants only the task, not the button label's position; use two matched fictional drafts and counterbalance layout order and which draft goes with each layout. For Collection, ask participants to explain which two printing fields they need and point to the blank template without downloading it. Record correct answers, verified recovery, wrong turns and timeouts separately. Only count human fixations if actually measured; policy looks are not human seconds. Treat discrepancies as results: a placement could be hard for this scanner and easy for participants. Use early sessions to fix protocol ambiguities, not to tune the scanner and then score it on the same data. No human validation has been run. The presets are uncalibrated engineering conditions, not simulations of a diagnosis.
