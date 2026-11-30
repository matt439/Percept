# Choose among three Undo placements

**Keep native Undo when the default-text outward search must recover the editor.** The reference policy read and activated native Undo at step 17, and the narrow policy did so at step 22. Both applied the draft under each alternative, then exhausted their 40 looks without finding Undo. The independent evaluator checked that the original editor really returned.

**If both outward and top-to-bottom recovery are required, all three measured single-button placements miss a requirement.** Raising Undo by 300 CSS pixels preserved top-to-bottom recovery and lost outward recovery. Moving Undo beside Marwyn's changed row preserved neither constrained search. A subsequent comparison kept native Undo and added a second button at the raised position. That layout recovered on all four required default-text paths. [Two-control comparison](RECOVERY_ROUTES.md)

| Default-text placement | Outward search, reference / narrow | Top-to-bottom search, reference / narrow |
| --- | --- | --- |
| Native | Recovered at steps 17 / 22 | Ended at step 42 on both |
| Raised | Ended at step 42 on both | Recovered at steps 36 / 37 |
| Beside the changed row | Ended at step 42 on both | Ended at step 42 on both |

All these policies reached Apply, at step 14 for reference and step 15 for narrow. The full structured control recovered at step 2 across the placements. At 125% text the narrow policies exhausted their 40 looks and stopped at step 41 before they could substantiate the open-slot count or apply the draft. The enlarged narrow traces therefore leave the placement decision open. A first-reading difference is unavailable whenever either member of a pair never reads Undo.

## Reproduce the decisions

Use a saved version 2 DeckLab suite containing the `undo-recovery` and `raised-undo` scenarios, with its frozen inputs and episode directories. To collect fresh evidence, work from the Percept root with the pinned DeckLab checkout and its fixture environment. [Fixture prerequisites](VALIDATION.md#pinned-decklab-browser-qualification)

```powershell
$app = 'C:\Projects\DeckLab'
python -m percept.suite run --decklab $app --fixture-python "$app\.venv\Scripts\python.exe" --scenario undo-recovery --scenario raised-undo --jobs 4 --output artifacts\undo-choices-input
$matrix = 'artifacts\undo-choices-input\matrix.json'
$outward = @('--require', 'default/reference/coverage', '--require', 'default/narrow/coverage')
$downward = @('--require', 'default/reference/top-to-bottom', '--require', 'default/narrow/top-to-bottom')
python -m percept.design_choice $matrix @outward --outcome recovery --output artifacts\undo-outward
python -m percept.design_choice $matrix @outward @downward --outcome recovery --output artifacts\undo-both
```

Open each output's `index.html` and follow a step link to inspect what the policy read, the action it proposed and its receipt. Keep the report directory together when moving it. `decision.json` records the selected designs, requirements and status for a program reading the same results.

The DeckLab command uses the same comparison rules as externally registered candidates. For each required path, both alternatives must have a qualified pair against native Undo. The two native episodes must agree on their frozen inputs, starting state, geometry, projected steps and independently evaluated outcome. DeckLab supplies the meaning of Apply, Undo reading and recovery, along with their replay citations.

## Qualification on 30 November 2026

The saved v2 suite at `artifacts/decklab-portability-release` contains 24 qualified Undo pairs across two renderings, three profiles and two search strategies, with one native comparison per candidate. Its 48 fixtures produced 25 independently verified recoveries. The source commit was `f2ec34ac8abacb2693c0648092ccda2ca86f4d6f` and the frozen manifest SHA-256 was `8af872a9cfde3c9d38249241bfea43e27ee792fd966da6671b7abfe91ce0fa9b`. [Source suite and browser measurements](VALIDATION.md#decklab-after-the-port)

The control command takes a second saved suite with a genuinely different implementation, toolchain or other frozen input and a default-text reference/coverage pair for raised Undo. The recorded run used an earlier DeckLab suite. Its hashes for `percept/benchmark.py` and `percept/matrix.py` differed even though native geometry, projected trace and policy verdict matched in the substituted condition.

```powershell
$primary = 'artifacts\decklab-portability-release\matrix.json'
$earlier = 'artifacts\decklab-portability-20261130-01\matrix.json'
python -m percept.design_choice_demo $primary --incompatible $earlier --output artifacts\undo-choice-controls
```

To reproduce with fresh inputs, collect the main suite as above. From a separate Percept checkout at commit `7817907`, run the following command with the same pinned DeckLab application and fixture Python. Pass its matrix path to `--incompatible` and the main suite's matrix as the positional argument.

```powershell
python -m percept.suite run --decklab $app --fixture-python "$app\.venv\Scripts\python.exe" --scenario raised-undo --rendering default --profile reference --strategy coverage --output artifacts\earlier-raised
```

The demonstration extracts complete episode directories and their matching frozen plans into temporary directories. It writes one reviewable report per case. All five cases passed in `artifacts/undo-choice-controls-final`.

| Case | Observed outcome |
| --- | --- |
| Outward | Native is the only measured design preserving both required outward recoveries. |
| Both searches | Each placement misses at least one required search. |
| Reordered candidates | Reversing the comparison inputs produced the same decision JSON, including every citation. |
| Missing condition | Removing the default/reference/coverage pair for raised Undo makes the three-way decision inconclusive. |
| Incompatible native evidence | Replacing that pair with a separately qualified raised comparison from the earlier suite also makes the decision inconclusive. The matching native outcome alone cannot establish identical experiment inputs. |

**Offline replay.** Each of the five report directories was copied to a new location and opened in offline Chrome at a 390 CSS-pixel viewport. All 20,161 links across the 16 HTML files resolved locally. All 494 cited views, actions and receipts matched their original policy-trace steps. A citation clicked from each brief opened its visible replay step, and Chrome made zero HTTP requests.

## Reproducing DeckLab decisions with the shared candidate comparison

Running the demonstration above with the shared comparison produced six reports in `artifacts/m39-decklab-controls-02`. All 21 files across the five previously recorded cases matched the archived briefs, decisions and replays byte-for-byte. The additional `apply-tie` report uses the same evidence and requires **Temporary draft applied** on both default-text searches in both constrained profiles. Native, raised and row-adjacent Undo all meet that requirement. Requiring recovery instead produces the outward-only and both-search outcomes above.

Each report was copied to a new directory and opened in offline Chrome at a 390 CSS-pixel viewport. All 24,216 links across 19 pages resolved. All 578 citations matched a measured milestone or the final step, and all 7,428 displayed views, actions and receipts matched their source traces. Chrome opened a cited step directly from each brief and issued zero HTTP requests. The comparison reused the existing browser episodes.

The older DeckLab suites predate the CSV template experiment. Their frozen inputs identify the release where `csv_treatment.cjs` belonged only to the fixture. Newer suites also use it in their evaluator. The following command reproduced the 16-pair CSV template report byte-for-byte with its newer evaluator fingerprint.

```powershell
python -m percept.suite replay artifacts/csv-template-qualified01/matrix.json --output artifacts/m39-decklab-csv-replay-01
```
