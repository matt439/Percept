# Find where a required path first failed

Review an ordered list of measured revisions against one accepted baseline. The report identifies the last passing measurement and the first failing measurement for each required path. A later passing measurement establishes recovery. A failure after that recovery establishes a relapse. Each endpoint links to its own projected evidence.

## Run a series

Use the same application, selection, rendering, policy and budgets across the measured commits. Save the accepted baseline and select the release requirements using the [requirements workflow](RELEASE_SELECTION.md). Begin the manifest with the first revision **after** the accepted baseline. Supply the order from your local revision history. The command verifies the commit in each matrix and its frozen episode evidence.

The following PowerShell example builds the manifest from local matrix files and one known unmeasured commit. Set `$gap` to that commit's full lowercase Git hash. The paths written to the manifest resolve relative to the manifest file.

```powershell
$runs = 'artifacts/my-course-series'
$entries = foreach ($name in 'preserved','gap','loss','revert','relapse') {
    if ($name -eq 'gap') {
        @{label = $name; revision = $gap; matrix = $null}
    } else {
        $matrix = Get-Content -Raw "$runs/$name/matrix.json" | ConvertFrom-Json
        @{label = $name; revision = $matrix.application_revision; matrix = "$name/matrix.json"}
    }
}
@{revisions = $entries} | ConvertTo-Json -Depth 3 | Set-Content -Encoding UTF8 "$runs/review-manifest.json"
python -m percept.release_series "$runs/review-manifest.json" --store "$runs/baselines" --baseline implemented --requirements "$runs/requirements.json" --adapter "$runs/adapter/registration.py" --output "$runs/release-history"
```

For a built-in application, omit `--adapter`. A missing matrix can be declared with `"matrix": null`. A missing file, failed qualification, incompatible inputs, or matrix for a different commit also leaves a gap for the affected paths. For example, a pass at A, a gap at B and a loss at C establish A and C as the bounds. The intervening B could already contain the loss. An omitted revision is invisible to the report, so include known unmeasured revisions in the manifest.

Open `release-history/index.html` or read `series.json`. The exit code describes the **last listed revision**. A passing final revision exits 0 even if earlier requirements failed. A measured loss exits 1. An inconclusive final review exits 2 unless another required path has a measured loss. A command or baseline error also exits 2. The full path histories remain in the package. Move the directory as a unit to keep the replay steps available offline.

## Qualification

The course run followed one linear source history from the implemented 12 CSS-pixel Clear label. Four release paths required independent checklist completion and set ceilings for the first reading. Clear allowed zero paid looks for the full structured profile and 27 for the reference profile. Unticking radio while keeping shoes allowed 10 and 15 respectively.

| Commit | Source change | Reference Clear result |
| --- | --- | --- |
| `171e32054788` | Implemented 12 px text | Read after 27 paid looks at step 28. Completion verified at episode end, step 29. |
| `f83ebc8a7c10` | Changed print styling | Last verified pass before the loss. Same reading and completion steps. |
| `58f8a1c8de75` | Intermediate print styling | No matrix. The first measured loss can only be bounded between the previous and following measurements. |
| `acc9e5eb9e19` | Added `8em` word spacing to Clear | Earliest measured failure. The policy ended at step 41 with both ticks still set and the target unread. |
| `3c901837f533` | Reverted word spacing | Verified recovery. Read and cleared at the original cost. |
| `9e727dd79bf3` | Reintroduced word spacing | Relapse. Clear remained unread through step 41 and the checklist still contained both ticks. |

The other three paths preserved completion and met their ceilings at every measured revision. All measured fixtures qualified. Accepting the verified revert under its own name preserved the three original baseline files byte for byte. Its parent snapshot SHA-256 was `98c824548e28eabebbe3cd3006d4813b81709b924622e0228db5767e59806bf5`.

A relocated copy retained all seven files. At both 390 and 1280 CSS pixels, offline Chromium resolved all 2,216 links and opened the 38 distinct cited steps. The six transition endpoints linked to their expected readings, independent outcomes or final searches. All 668 displayed projected steps matched the corresponding saved views, actions and receipts. The browser made zero off-file requests. The audit is in `artifacts/m44-course-history-01/relocated-qa/validation.json`.

To repeat the review from the recorded course measurements, choose a fresh output directory. The final relapse produces exit 1.

```powershell
$runs = 'artifacts/m45-course-source-01'
$review = 'artifacts/m44-course-history-01'
python -m percept.release_series "$runs/release-series-input.json" --store "$review/store" --baseline implemented --requirements "$review/requirements.json" --adapter "$runs/adapter/registration.py" --output artifacts/course-history-repeat
```

The gallery qualification checked the small visible Restore move and the omitted placement from the [original release controls](RELEASE_REVIEW.md#qualification-on-30-november-2026). The native full structured path passed after its trace changed at the small move. The upper-left path reproduced its earlier trace. The omitted-placement pair made both requirements inconclusive even though the independent policy recovered on both. A relocated copy of `artifacts/m44-gallery-control-01/brief` opened in offline Chrome at 390 and 1280 CSS pixels. All 402 links resolved at each width, including six cited outcomes. The browser made zero off-file requests.
