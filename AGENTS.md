# Percept

Pre-user-testing harness for solo developers, built on two zero-dependency layers over real headless Chromium CDP:

- **`percept/stress/`** — Fast deterministic UI stress & accessibility gate (reflow, zoom, root font scaling, overflow, clipping, overlap, targets, pixel-sampled WCAG contrast, real clicks, Tab/focus-ring/Escape restoration, baseline diffing).
- **`percept/explore/`** — Goal-only VLM usability explorer (coordinate-ruler screenshots, sanitized receipts, honest friction logging, private hit/API telemetry, independent post-task evaluation, standalone HTML storyboard).

Read [README.md](README.md) for commands, [docs/ONBOARDING.md](docs/ONBOARDING.md) for adding new apps, and [TODO.md](TODO.md) for open work. Earlier v0 foveated-scanner research is preserved in git history.

## Layout

| Path | Purpose |
| --- | --- |
| `percept/stress/png_util.mjs` | Pure Node PNG decoder (RGB/RGBA, 5 filters), WCAG 2.1 contrast, perimeter-median sampling, pixel diff stats. |
| `percept/stress/cdp_driver.mjs` | Zero-dependency Node 24 CDP driver for mechanical checks, real input verification, focus diffs, and screenshots. |
| `percept/stress/runner.py` | CLI (`list`, `run`, `diff`), managed/static/URL server handling, `non_scaling_text`, report diffing. |
| `percept/stress/report.py` | Standalone HTML matrix report with SVG box overlays over screenshots. |
| `percept/stress/adapters/auradream_server.py` | Disposable launcher for AuraDream's live `tools/fake_server.py`. |
| `percept/stress/specs/auradream.json` | AuraDream stress profiles (6) and scenarios (8). |
| `percept/explore/session.mjs` | Interactive CDP session daemon with separate-window 28px coordinate ruler, sanitized receipts, and private hit/API/probe logs. |
| `percept/explore/backends.py` | Newcomer system prompt, JSON action parser, and `OpenAICompatBackend` with rolling screenshot history. |
| `percept/explore/runner.py` | CLI (`serve`, `act`, `run`, `report`), reusing `percept.stress.runner`'s managed-server helpers. |
| `percept/explore/report.py` | Standalone visual storyboard HTML with SVG action overlays, friction digest, private telemetry, and evaluator checklist. |
| `percept/explore/specs/auradream_newcomer.json` | AuraDream newcomer walkthrough tasks and independent evaluators. |
| `tests/test_stress.py`, `tests/test_explore.py` | Unit tests and real headless Chromium E2E tests. |
| `docs/ONBOARDING.md` | Practical guide for onboarding new apps and running zero-API-key subagent walkthroughs. |
| `artifacts/` | Ignored output directory for reports, traces, and screenshots. |

## Engineering invariants

- **Keep the `explore` observation boundary strict:** The exploring VLM/subagent receives only the plain-English goal, viewport dimensions, sanitized receipt, and `step-NN-grid.png`. Keep DOM descriptors, selectors, `private.hit`, API traces, and evaluator checks strictly on the trusted side.
- **Use real browser input:** Dispatch genuine CDP pointer/touch/keyboard events at viewport coordinates. Never cheat with locator clicks or hidden DOM queries, and always verify task outcomes independently of the agent's `stop` claim.
- **Zero external runtime dependencies:** Stick to Python 3.10+ stdlib and Node 22+ built-ins (`fetch`, `WebSocket`, `node:zlib`, `node:http`) unless explicitly asked to add a dependency.
- **Clean Windows process & pipe handling:** Never leave an undrained `subprocess.PIPE` on a dev server (logs fill Windows' 64 KB buffer and deadlock). Always redirect to a log file or `DEVNULL`, support `--stop-file`, and terminate full process trees (`taskkill /T /F /PID`).

## Verify

```powershell
python -m unittest discover -s tests -v
```

Keep the owner's local changes and commits intact. Commit, push, tag, or open a pull request only when requested.
