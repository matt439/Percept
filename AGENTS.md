# Percept

Pre-user-testing harness for solo developers, built on two zero-dependency layers over real headless Chromium CDP:

- **`percept/stress/`** — Fast deterministic UI stress & accessibility gate (reflow, zoom, root font scaling, overflow, clipping, overlap, targets, pixel-sampled WCAG contrast, real clicks, Tab/focus-ring/Escape restoration, baseline diffing).
- **`percept/explore/`** — Goal-only VLM usability explorer (coordinate-ruler screenshots, sanitized receipts, honest friction logging, private hit/API telemetry, independent post-task evaluation, standalone HTML storyboard).

Read [README.md](README.md) for commands, [docs/ONBOARDING.md](docs/ONBOARDING.md) for adding new apps, and [TODO.md](TODO.md) for open work. Earlier v0 foveated-scanner research is preserved in git history.

## Layout

| Path | Purpose |
| --- | --- |
| `percept/shared/process.py` | Shared Python stdlib helpers: Node >=22 check, process-tree termination (Windows `taskkill` + POSIX `killpg`), safe static server, managed server, loopback HTTP, spec validators. |
| `percept/shared/html_util.py` | Shared safe `<script>` JSON embedding, base CSS theme tokens, and JS escaping/path-validation helpers for offline reports. |
| `percept/shared/cdp_runtime.mjs` | Shared zero-dependency Node 22+ CDP runtime: cross-platform browser discovery, tree-kill `launchBrowser`, `CdpClient`, `evalJs`, isolated-world helper, pre-nav hooks, waits, key chords, click/touch/fill dispatch. |
| `percept/shared/png_util.mjs` | Pure Node PNG decoder (RGB/RGBA, 5 filters, CRC32 & bounds checks), WCAG 2.1 contrast, clamped 4-edge cluster-median sampling, group-opacity adjustment, alpha-aware pixel diff stats. |
| `percept/stress/png_util.mjs` | Compatibility re-export shim for `percept/shared/png_util.mjs`. |
| `percept/stress/cdp_driver.mjs` | Zero-dependency Node 22+ CDP driver for mechanical checks, sticky-aware scroll/tap verification, focus diffs, post-scroll screenshots, and signal-safe cleanup. |
| `percept/stress/runner.py` | CLI (`list`, `run`, `diff`), `non_scaling_text`, multiset report diffing with added/removed/errored cells, screenshot bundling for `diff --output`. |
| `percept/stress/report.py` | Standalone HTML matrix report with SVG overlays, before/post-scroll toggle, diff detail lists, category filters, and accessible cell buttons. |
| `percept/stress/adapters/auradream_server.py` | Disposable launcher for AuraDream's live `tools/fake_server.py` (reads `AURADREAM_ROOT`, logs to file). |
| `percept/stress/specs/auradream.json` | AuraDream stress profiles (6) and scenarios (8). |
| `percept/explore/session.mjs` | Interactive CDP session daemon with separate-window coordinate ruler, serialized `/act`, strict observation boundary, and private hit/API/probe logs. |
| `percept/explore/backends.py` | Newcomer system prompt, strict JSON action parser, receipt allowlist, and `OpenAICompatBackend` with retry/backoff and rolling screenshot eviction. |
| `percept/explore/runner.py` | CLI (`list`, `serve`, `act`, `run`, `report`) with per-task error isolation, stale-artifact cleanup, partial-trace flush on `/shutdown`, bearer-token auth, and graceful shutdown. |
| `percept/explore/report.py` | Standalone visual storyboard HTML with SVG action overlays, before/after toggle, page errors, explicit evaluator badges, friction digest, and accessible ARIA tabs/pills. |
| `percept/explore/specs/auradream_newcomer.json` | AuraDream newcomer walkthrough tasks and independent evaluators. |
| `tests/test_shared.py`, `tests/test_stress.py`, `tests/test_explore.py` | Unit tests and real headless Chromium E2E tests. |
| `docs/ONBOARDING.md` | Practical guide for onboarding new apps and running zero-API-key subagent walkthroughs. |
| `artifacts/` | Ignored output directory for reports, traces, and screenshots. |

## Engineering invariants

- **Keep the `explore` observation boundary strict:** The exploring VLM/subagent receives only the plain-English goal, viewport dimensions, sanitized receipt (allowlisted keys, no host paths), and `step-NN-grid.png`. Keep DOM descriptors, selectors, `private.hit`, API traces, and evaluator checks strictly on the trusted side.
- **Use real browser input:** Dispatch genuine CDP pointer/touch/keyboard events at viewport coordinates. Never cheat with locator clicks or hidden DOM queries, and always verify task outcomes independently of the agent's `stop` claim.
- **Zero external runtime dependencies:** Stick to Python 3.10+ stdlib and Node 22+ built-ins (`WebSocket`, `node:zlib`, `node:http`) unless explicitly asked to add a dependency.
- **Clean Windows process & pipe handling:** Never leave an undrained `subprocess.PIPE` on a dev server or browser driver (logs fill Windows' 64 KB buffer and deadlock). Always redirect to a log file or `DEVNULL`, support `--stop-file`, and terminate full process trees (`taskkill /T /F /PID` on Windows, process groups on POSIX).

## Verify

```powershell
python -m unittest discover -s tests -v
```

Keep the owner's local changes and commits intact. Commit, push, tag, or open a pull request only when requested.
