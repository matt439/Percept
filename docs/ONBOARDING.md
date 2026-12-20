# Onboarding a New App

You can point Percept at a new web app in two ways: against an already-running URL / static folder (zero adapter code), or with a tiny disposable server launcher.

## Path 1: Zero-code setup (`--url` or `--static-dir`)

### Starter `stress` spec

Save as `my-app-stress.json`:

```json
{
  "schema": "percept.stress.spec.v1",
  "title": "My App Stress Gate",
  "app": "my-app",
  "non_scaling_text_severity": "fail",
  "profiles": [
    { "id": "desktop-1280", "label": "Desktop 1280", "width": 1280, "height": 852, "zoom": 1, "root_font_scale": 100 },
    { "id": "desktop-zoom-200", "label": "Desktop 200% Zoom", "width": 1280, "height": 852, "zoom": 2.0, "root_font_scale": 100 },
    { "id": "desktop-text-200", "label": "Desktop 200% Text", "width": 1280, "height": 852, "zoom": 1, "root_font_scale": 200 },
    { "id": "phone-393", "label": "Phone 393", "width": 393, "height": 852, "dpr": 2, "mobile": true, "touch": true }
  ],
  "scenarios": [
    {
      "id": "home",
      "title": "Home screen",
      "url": "/",
      "ready": "#app-ready",
      "action": {
        "selector": "#open-dialog",
        "verify": "js:document.getElementById('main-dialog')?.open === true",
        "allow_scroll": true
      },
      "keyboard": {
        "close_key": "Escape",
        "closed_verify": "js:!document.getElementById('main-dialog')?.open",
        "return_focus_to": "#open-dialog"
      }
    }
  ]
}
```

Run it:

```powershell
python -m percept.stress run --spec my-app-stress.json --url http://127.0.0.1:3000 --output artifacts/my-app-stress
```

### Starter `explore` spec

Save as `my-app-explore.json`:

```json
{
  "schema": "percept.explore.spec.v1",
  "title": "My App First-Time User Walkthrough",
  "app": "my-app",
  "viewport": { "width": 1280, "height": 852 },
  "max_steps": 16,
  "tasks": [
    {
      "id": "create-and-delete",
      "title": "Create an item and delete it",
      "url": "/",
      "ready": "#app-ready",
      "goal": "Create a new note titled 'Groceries', then delete it and confirm the list is empty.",
      "step_probe_js": "({ count: document.querySelectorAll('.note-card').length })",
      "evaluate_js": "(() => { const sawCreated = window.__perceptPrivate.probes.some(p => p.count > 0); const emptyNow = document.querySelectorAll('.note-card').length === 0; const checks = { created_note: sawCreated, empty_at_end: emptyNow }; return { verified: Object.values(checks).every(Boolean), checks }; })()"
    }
  ]
}
```

## Path 2: Disposable server adapter

If your app has a local backend/fixture server (like [auradream_server.py](../percept/stress/adapters/auradream_server.py)), add a small launcher script and declare `"server"` in your spec:

```json
"server": {
  "command": [
    "{python}",
    "{repo_root}/percept/stress/adapters/my_app_server.py",
    "--ready-file", "{ready_file}",
    "--stop-file", "{stop_file}"
  ],
  "ready_timeout_s": 35
}
```

Contract for launcher scripts:
1. Bind a fresh loopback port (`127.0.0.1:0` or free-port probe) against a fresh temp data directory.
2. Once HTTP responds cleanly, write `{"url": "http://127.0.0.1:<port>"}` to `--ready-file`.
3. Poll `--stop-file` and exit cleanly when it appears.
4. Redirect child `stdout`/`stderr` to `DEVNULL` or a log file — **never** an undrained `subprocess.PIPE` (uvicorn/dev-server logging fills Windows' 64 KB pipe buffer and deadlocks).
5. On Windows, terminate the full process tree (`taskkill /T /F /PID <pid>`) in `finally` before deleting the temp data directory.

Both `percept.stress` and `percept.explore` share this exact managed-server contract (`_managed_server` in [runner.py](../percept/stress/runner.py)).

## Spec field reference

### `stress` scenario fields
- `url`, `ready`, `ready_timeout_ms` — start route and wait condition (CSS selector or `js:<expr>`).
- `devices` / `profiles` — optional filters (`["desktop"]`, `["mobile"]`, or explicit profile IDs).
- `setup` — optional steps: `wait`, `wait_for`, `eval`, `click`, `tap`, `fill`, `press` (each accepts optional `device`).
- `allow_horizontal_scroll` — selectors for deliberate sideways-scrolling strips excluded from `offscreen_controls` / `clipped_text`.
- `except_small_targets` — selectors excluded from `small_targets`.
- `min_font_desktop` (default `12`), `min_font_mobile` (default `13`), `min_target_desktop` (default `24`), `min_target_mobile` (default `44`), `skip_disabled_contrast` (default `true`).
- `action` — `{ selector, verify, allow_scroll, expect_change, verify_timeout_ms }` for real coordinate click/tap verification.
- `keyboard` — `{ start_selector, target, max_tabs, open_action_selector, opened_verify, close_key, closed_verify, return_focus_to }` (runs on non-touch profiles).

### `explore` task fields
- `url`, `setup` (`wait`, `wait_for`, `eval`), `ready`, `max_steps` (default `16`).
- `goal` — plain-English newcomer goal (never include selectors, button labels, or walkthrough hints).
- `step_probe_js` — optional JS expression run privately after each step to capture transient state (e.g. `{ lightbox_open: ... }`).
- `evaluate_js` — async/sync JS run privately at episode end with `window.__perceptPrivate = { network, probes, page_errors }`. Return `{ verified: boolean, checks: { ... } }`.

## Running `explore` with zero API keys (chat subagent workflow)

When no VLM API key or local `ollama`/`llama-server` is available, you can run genuine screenshot-only walkthroughs using a read-only subagent in chat:

1. Start one isolated session per task:
   ```powershell
   python -m percept.explore serve --spec percept/explore/specs/auradream_newcomer.json --task <task-id> --output artifacts/my-explore/<task-id>
   ```
2. Launch a fresh read-only subagent per task instructed to:
   - call `read_file` **only** on the exact `step-NN-grid.png` path provided each turn,
   - never inspect source files, specs, docs, or HTML/CSS/JS,
   - read `(x, y)` coordinates from the 28px dark outer ruler (`0..width`, `0..height`),
   - reply with one JSON object: `{ "observation": "...", "confusion": "...", "thought": "...", "action": { ... } }`.
3. Submit each reply via:
   ```powershell
   python -m percept.explore act --dir artifacts/my-explore/<task-id> --action-file turn.json
   ```
4. Pass **only** the returned sanitized `receipt` (`step`, `action_applied`, `screen_changed`, `change_pct`, `focused_input`, `steps_remaining`, `done`) and the next `step-(N+1)-grid.png` path back to the subagent. Never leak `private.hit`, network logs, selectors, or evaluator checks.
5. Once all tasks finish, generate the combined storyboard:
   ```powershell
   python -m percept.explore report --dir artifacts/my-explore --title "First-Time User Walkthrough"
   ```
