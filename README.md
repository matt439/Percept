# Percept

A lightweight, zero-dependency pre-user-testing harness for solo developers. Percept combines two complementary layers over real headless Chromium input (CDP):

| Layer | Question it answers | What it outputs |
| --- | --- | --- |
| **`percept.stress`** | Does the UI break mechanically across viewports, zoom, text scaling, contrast, touch targets, clicks, or keyboard focus? | Standalone HTML matrix with SVG overlays plotted directly over screenshots + `report.json` + baseline diffing. |
| **`percept.explore`** | Where does a first-time user who has never seen the app get confused, misclick, or take a wrong turn? | Standalone visual storyboard with step-by-step action markers, confusion notes, private hit/API telemetry, and independent post-task verification. |

## Requirements

- **Python 3.10+** (stdlib only — no `pip install`)
- **Node.js 22+** with native `fetch` and `WebSocket` (stdlib only — no `npm install`)
- **Chrome, Edge, or Chromium** (auto-discovered, or pass `--browser` / set `PERCEPT_BROWSER`)

## Quick start

Verify the harness itself (runs unit tests plus real headless Chromium E2E checks):

```powershell
python -m unittest discover -s tests -v
```

### 1. Deterministic UI stress gate (`percept.stress`)

List profiles and scenarios in a spec:

```powershell
python -m percept.stress list --spec percept/stress/specs/auradream.json
```

Run the AuraDream stress suite (starts and disposes a temporary `fake_server.py` automatically):

```powershell
python -m percept.stress run --spec percept/stress/specs/auradream.json --output artifacts/auradream-stress --no-fail-exit
```

Run against any already-running app or static folder:

```powershell
python -m percept.stress run --spec path/to/spec.json --url http://127.0.0.1:3000 --output artifacts/my-stress
python -m percept.stress run --spec path/to/spec.json --static-dir path/to/dist --output artifacts/my-stress
```

Compare two runs for regressions (`exit 1` if regressions exist):

```powershell
python -m percept.stress diff artifacts/baseline/report.json artifacts/current/report.json --output artifacts/diff
```

Checks included: `horizontal_overflow`, `clipped_text`, `truncated_label`, `control_overlap`, `offscreen_controls`, `small_targets`, `small_text`, `non_scaling_text` (across `root_font_scale` profiles), pixel-sampled WCAG `low_contrast`, `click_intercepted`, `action_verify_failed`, `keyboard_unreachable`, pixel-diff `missing_visible_focus`, `focused_occluded`, `focus_not_restored`, and `page_error`.

### 2. Goal-only VLM usability explorer (`percept.explore`)

Run automatically against any OpenAI-compatible vision endpoint (Ollama, `llama-server` with mmproj, LM Studio, OpenRouter, Gemini, OpenAI):

```powershell
python -m percept.explore run `
  --spec percept/explore/specs/auradream_newcomer.json `
  --output artifacts/explore-vlm `
  --endpoint http://127.0.0.1:11434 `
  --model <your-vision-model>
```

Or drive it interactively with zero API keys (one `serve` session per task, `act` per turn, `report` at the end):

```powershell
python -m percept.explore serve --spec percept/explore/specs/auradream_newcomer.json --task bin-and-restore --output artifacts/explore-auradream/bin-and-restore
python -m percept.explore act --dir artifacts/explore-auradream/bin-and-restore --action-file turn.json
python -m percept.explore report --dir artifacts/explore-auradream --title "AuraDream First-Time User Walkthrough"
```

Open `artifacts/<run>/index.html` in a browser to inspect either report offline.

## Documentation

- [Onboarding a new app](docs/ONBOARDING.md) — starter specs for `--static-dir` / `--url`, disposable server adapters, and the zero-API-key subagent walkthrough loop.
- [AGENTS.md](AGENTS.md) — repository layout, observation boundary, and contributor workflow.
- [TODO.md](TODO.md) — open v1 backlog.

Earlier v0 foveated-scanner research prototypes are preserved in git history.
