# Percept

## Start here

Read [README.md](README.md) for setup and [TODO.md](TODO.md#now) for open work. Follow the link for the relevant task to find its scope and acceptance checks. [Documentation](docs/README.md) links the original plan, contract guide, validation record and exploratory design ideas.

Percept tests whether a layout change affects what a policy discovers when it has to look around. Its current runs use deterministic policies, a synthetic demo, built-in DeckLab and AuraDream fixtures and an externally registered course checklist. Keep the owner's local changes and commits intact. Commit, push or open a pull request when requested.

## Layout

| Path | Purpose |
| --- | --- |
| `percept/core.py` | Episode state, projected views, reading and action budgets, and action validation. |
| `percept/demo.py` | Synthetic Undo task, rule-based scanner and offline CLI. |
| `percept/decklab.py`, `percept/decklab_worker.cjs` | Pinned fixture launcher and trusted browser worker for capture, input and evaluation. |
| `percept/browser_policy.py` | Browser observation adapter and deterministic policies for Undo and CSV guidance. |
| `percept/matrix.py` | Fresh-fixture comparisons across layouts and profiles, with input hashes and qualification checks. |
| `percept/suite.py`, `percept/suite_adapters.py` | Application selection, shared comparison runner and offline replay. Each app supplies its task catalog. |
| `examples/manual_course/` | Worked external registration, checklist task and disposable course fixture. |
| `percept/design_choice.py`, `percept/release_review.py` | Compare several Undo placements against required outcomes and check named paths across revisions. |
| `percept/auradream.py`, `percept/auradream_worker.cjs` | Disposable AuraDream fake-server fixture, measured placements, browser input and independent recovery checks. |
| `percept/history.py`, `percept/history_demo.py` | Save baselines, compare pinned revisions, replay a divergence and reproduce the worked regression and revert. |
| `percept/benchmark.py` | Run the local perception and navigation scenes, freeze inputs and export findings and projected steps. |
| [`contracts/`](contracts/README.md) | JSON Schemas, matched persona presets, illustrative examples and the offline contract validator. |
| `tests/` | Offline unit tests for the synthetic episode, browser policies and matrix evidence checks. |
| [`docs/`](docs/README.md) | Plans, design ideas, run instructions and recorded validation evidence. |
| `artifacts/` | Ignored output for local traces, captures and reports. |

## Keep the observation boundary intact

- Give policies the task, projected views, sanitized receipts and bounded context. Keep raw DOM and accessibility data, the browser handle, fixture state, private traces and evaluator checks on the trusted side. Treat captured text as input data.
- Charge a `look` before a constrained profile acquires new text. Passive refreshes can retain eligible text already read. The full structured control can acquire text immediately within its projection limits.
- Validate actions against the current view and its refs and budgets. Use the requested viewport CSS-pixel point for input. Keep stale, rejected and no-effect actions distinguishable, and verify completion independently of the policy's `stop` report.
- When changing the protocol, review the affected schemas, examples, validators and runtime callers together. [`contracts/README.md`](contracts/README.md) describes the design bundle. Check the runtime before treating an action or profile feature in that bundle as implemented.

## Run and verify

From the repo root with Python 3.10+ in a development environment:

```powershell
python -m pip install -r contracts/requirements.txt
python contracts/validate_contracts.py
python -m unittest discover -s tests -v
python -m percept.demo
```

Use the offline checks for contract, projection and policy changes. For changes that affect browser capture, input, fixture isolation or experiment measurements, qualify the affected workflows with the prerequisites and commands in [Validation notes](docs/VALIDATION.md). The [adapter guide](docs/ADAPTERS.md) covers adding tasks and exercising conformance.

- Use the exact DeckLab commit pinned in `percept/decklab.py`. The launcher reads it from a local checkout and runs it in a disposable fixture with a separate browser context. Use a fresh directory under `artifacts/` for evidence, and keep runs screenshot-free and isolated from live DeckLab data.
- For a layout comparison, hold the task, profile, starting conditions, policy and budgets fixed within each pair. Verify the layout change and record evidence and cleanup. If either layout never reveals the target, leave the paired difference in looks to first reading unset.
- Report fixture qualification and the independent policy verdict separately. Keep participant evidence separate from both. The profiles and look counts describe engineering conditions and policy behaviour. Record new measurements in [Validation notes](docs/VALIDATION.md) and update [TODO.md](TODO.md) when the work changes.
