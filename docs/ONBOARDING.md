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
  "api_prefixes": ["/api/"],
  "tasks": [
    {
      "id": "create-and-delete",
      "title": "Create an item and delete it",
      "url": "/",
      "ready": "#app-ready",
      "goal": "Create a new note titled 'Groceries', then delete it and confirm the list is empty.",
      "step_probe_js": "({ count: document.querySelectorAll('.note-card').length, saw_groceries: [...document.querySelectorAll('.note-card')].some(el => (el.textContent || '').includes('Groceries')) })",
      "evaluate_js": "(() => { const sawCreated = window.__perceptPrivate.probes.slice(1).some(p => p && p.saw_groceries); const emptyNow = document.querySelectorAll('.note-card').length === 0; const checks = { created_note: sawCreated, empty_at_end: emptyNow }; return { verified: Object.values(checks).every(Boolean), checks }; })()"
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
  "cwd": "{repo_root}",
  "env": { "MY_ENV": "value" },
  "ready_timeout_s": 35
}
```

Supported template variables in `server.command` and `server.cwd`: `{python}`, `{repo_root}`, `{ready_file}`, `{stop_file}`, `{scratch}`, `{spec_dir}`.

Contract for launcher scripts:
1. Bind a fresh loopback port (`127.0.0.1:0` or free-port probe) against a fresh temp data directory.
2. Once HTTP responds cleanly, write `{"url": "http://127.0.0.1:<port>"}` atomically to `--ready-file` (temp file + `os.replace`).
3. Poll `--stop-file` and exit cleanly when it appears.
4. Redirect child `stdout`/`stderr` to a log file or `DEVNULL` — **never** an undrained `subprocess.PIPE` (uvicorn/dev-server logging fills Windows' 64 KB pipe buffer and deadlocks).
5. On Windows, terminate the full process tree (`taskkill /T /F /PID <pid>`) in `finally` before deleting the temp data directory (you can reuse `terminate_proc` from [percept/shared/process.py](../percept/shared/process.py)).

Both `percept.stress` and `percept.explore` share this exact managed-server contract (`managed_server` in [percept/shared/process.py](../percept/shared/process.py)). Note that a single managed server is shared across scenarios/tasks within one run, so keep setup scripts idempotent.

## Spec field reference

### `stress` spec & scenario fields
- Top-level: `schema` (`"percept.stress.spec.v1"`), `title`, `app`, `non_scaling_text_severity` (`"fail"` or `"warn"`), `spa_fallback` (`bool`), `track_origins` (optional list of extra origins for split frontend/backend apps), optional pre-navigation hooks (`extra_headers`, `cookies`, `local_storage`, `init_js`), `server`, `profiles` (`{ id, label, width, height, zoom, dpr, root_font_scale, mobile, touch, reduced_motion }`), `scenarios`.
  - `profile.reduced_motion` accepts `"reduce"` (default), `"no-preference"`, or boolean (`false` → `"no-preference"`, `true` → `"reduce"`).
- `url`, `ready`, `ready_timeout_ms` — start route and wait condition (CSS selector, `{ selector, state }`, or `js:<expr>`). Omitting `url` navigates to the full `--url` base including any subpath or query string; `"/route"` is origin-absolute and `"./route"` is relative to `--url`.
- `devices` / `profiles` — optional non-empty filters (`["desktop"]`, `["mobile"]`, or explicit profile IDs).
- `setup` — optional steps: `wait` (`{ ms }`), `wait_for` (`{ value | selector, timeout_ms }`), `eval` (`{ value }`), `click`/`tap` (`{ selector }`), `fill` (`{ selector, value }`), `press` (`{ value }`). Each accepts optional `device` (`"desktop"` or `"mobile"`).
- `track_origins`, `extra_headers`, `cookies`, `local_storage`, `init_js` — optional per-scenario overrides/additions.
- `allow_horizontal_scroll` — selectors for deliberate sideways-scrolling strips excluded from `offscreen_controls`, `clipped_text`, and `truncated_label`.
- `except_small_targets` — selectors excluded from `small_targets`.
- `min_font_desktop` (default `12`), `min_font_mobile` (default `13`), `min_target_desktop` (default `24`), `min_target_mobile` (default `44`), `skip_disabled_contrast` (default `true`).
- `action` — `{ selector, verify, allow_scroll, expect_change, verify_timeout_ms }` for real coordinate click/tap verification (with stacked sticky/fixed-bar-aware scrolling).
- `keyboard` — `{ start_selector, target, max_tabs, open_action_selector, opened_verify, close_key, closed_verify, return_focus_to, allow_touch }` (runs on non-touch profiles unless `allow_touch: true`).

### `explore` spec & task fields
- Top-level: `schema` (`"percept.explore.spec.v1"`), `title`, `app`, `viewport` (`{ width, height, mobile, touch }`), `max_steps` (default `16`), `spa_fallback` (`bool`), `api_prefixes` (default `["/api/"]`), `track_origins` (optional extra origins for split frontend/backend apps), optional pre-navigation hooks (`extra_headers`, `cookies`, `local_storage`, `init_js`), `server`, `tasks`.
- Per-task `viewport` merges onto top-level `viewport` (`width` and `height` must be positive integers); `api_prefixes`, `track_origins`, and pre-navigation hooks can also be set per task.
- `url`, `setup` (`wait`, `wait_for`, `eval`, `click`, `tap`, `fill`, `press` — no `device` filter; `wait_for` accepts `value` or `selector`), `ready` (15s default timeout, configurable via `ready_timeout_ms`), `max_steps`. Omitting `url` preserves any subpath/query on `--url`.
- `goal` — plain-English newcomer goal (never include selectors, button labels, or walkthrough hints).
- `step_probe_js` — optional JS expression run privately **once before step 1** (post-setup, `probes[0]`) and **after every step** to capture transient state (including `null` return values, preserving exact 1-to-1 step indexing).
- `evaluate_js` — async/sync JS run privately at episode end with frozen read-only `window.__perceptPrivate = { network, probes, page_errors }` (deleted in `finally` afterward; skipped if the page navigated to an untracked origin). `network` records tracked-origin requests matching `api_prefixes` OR any `status >= 400` / failed request (`status: 0`); initial setup-phase network calls are cleared before step 1, while `page_errors` from initial load are preserved. Return `{ verified: true | false | null, checks: { ... } }`.

### Known limitations (`stress`)
- `root_font_scale` multiplies the computed `html` `font-size` at `DOMContentLoaded` using an `!important` inline override. This approximates browser default font-size scaling (WCAG 1.4.4) for `rem`/`em` layouts, but can mask hardcoded `html { font-size: 16px }` rules and does not re-run if late CSS-in-JS changes `html` font size afterward.
- Mechanical layout/contrast checks traverse open Shadow DOM, not same-origin `iframe.contentDocument` trees or native `<input>`/`<textarea>` `value`/`placeholder` text.

## Running `explore` with zero API keys (chat subagent workflow)

When no VLM API key or local `ollama`/`llama-server` is available, you can run genuine screenshot-only walkthroughs using a read-only subagent in chat:

1. Start one isolated session per task (note: `serve` is a **long-lived blocking process** that runs until the episode finishes or `/shutdown` is posted — launch it in the background and wait for `session-ready.json`):
   ```powershell
   python -m percept.explore serve --spec percept/explore/specs/auradream_newcomer.json --task <task-id> --output artifacts/my-explore/<task-id>
   ```
2. Read the initial `screenshot_grid` path from `artifacts/my-explore/<task-id>/session-ready.json` (**never** pass `screenshot_clean` or `url` to the subagent).
3. Launch a fresh read-only subagent per task instructed to:
   - call `read_file` **only** on the exact `step-NN-grid.png` path provided each turn,
   - never inspect source files, specs, docs, or HTML/CSS/JS,
   - read `(x, y)` coordinates from the dark outer coordinate ruler (`28px` for viewports `< 1000px` tall, `36px` for `>= 1000px`; labels show `0..width`, `0..height`),
   - reply with one JSON object: `{ "observation": "...", "confusion": "...", "thought": "...", "action": { ... } }` using one of the 8 actions defined in [backends.py](../percept/explore/backends.py) (`click`, `double_click`, `hover`, `type`, `key`, `scroll`, `wait`, `stop`).
4. Submit each reply via:
   ```powershell
   python -m percept.explore act --dir artifacts/my-explore/<task-id> --action-file turn.json
   ```
5. Pass **only** the returned sanitized `receipt` (`step`, `action_applied`, `screen_changed`, `change_pct`, `changed_pixels`, `focused_input`, `steps_remaining`, `done`) and the top-level `screenshot_grid` path (when `done` is `false`) back to the subagent. Never leak `private.hit`, network logs, selectors, or evaluator checks.
6. Once all tasks finish, generate the combined storyboard:
   ```powershell
   python -m percept.explore report --dir artifacts/my-explore --title "First-Time User Walkthrough"
   ```
