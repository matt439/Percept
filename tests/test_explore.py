"""Unit and real-browser E2E tests for percept.explore."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from percept.explore.backends import (
    ALLOWED_RECEIPT_KEYS,
    OpenAICompatBackend,
    normalize_chat_completions_url,
    parse_agent_response,
    sanitize_receipt_for_vlm,
)
from percept.explore.report import render_explore_html
from percept.explore.runner import (
    build_study_report,
    cmd_report,
    load_explore_spec,
    main as explore_main,
)
from percept.shared.process import (
    REPO_ROOT,
    find_node_exe,
    loopback_urlopen,
    popen_platform_kwargs,
    terminate_proc,
)

APP_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Explore Fixture</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #111; color: #eee; font: 16px/1.4 sans-serif; height: 1400px; }
  #name { position: absolute; left: 40px; top: 40px; width: 220px; height: 40px; font-size: 16px; }
  #save { position: absolute; left: 40px; top: 100px; width: 140px; height: 44px; font-size: 16px; }
  #hover-me { position: absolute; left: 200px; top: 100px; width: 120px; height: 44px; font-size: 14px; }
  #status { position: absolute; left: 40px; top: 170px; font-size: 18px; }
  #dbl-badge { position: absolute; left: 40px; top: 210px; font-size: 14px; }
</style>
</head>
<body>
  <input id="name" type="text" placeholder="Enter name">
  <button id="save" type="button">Save Name</button>
  <button id="hover-me" type="button">Hover Me</button>
  <div id="status">Saved: (none)</div>
  <div id="dbl-badge">dbl:0 hover:0 key:</div>
  <script>
    window.__saved = '';
    window.__dbl = 0;
    window.__hover = 0;
    window.__lastKey = '';
    window.__scrollY = 0;
    document.getElementById('save').addEventListener('click', () => {
      window.__saved = document.getElementById('name').value.trim();
      document.getElementById('status').textContent = 'Saved: ' + (window.__saved || '(none)');
    });
    document.getElementById('save').addEventListener('dblclick', () => {
      window.__dbl++;
      document.getElementById('dbl-badge').textContent = 'dbl:' + window.__dbl + ' hover:' + window.__hover + ' key:' + window.__lastKey;
    });
    document.getElementById('hover-me').addEventListener('mouseenter', () => {
      window.__hover++;
      document.getElementById('dbl-badge').textContent = 'dbl:' + window.__dbl + ' hover:' + window.__hover + ' key:' + window.__lastKey;
    });
    document.addEventListener('keydown', e => {
      window.__lastKey = (e.ctrlKey ? 'Ctrl+' : '') + e.key;
      document.getElementById('dbl-badge').textContent = 'dbl:' + window.__dbl + ' hover:' + window.__hover + ' key:' + window.__lastKey;
    });
    window.addEventListener('scroll', () => { window.__scrollY = window.scrollY; });
  </script>
</body>
</html>
"""


class ParserAndBackendTests(unittest.TestCase):
    def test_parse_agent_response_formats_and_validation(self):
        plain = json.dumps({
            "observation": "Button visible",
            "confusion": "Where is undo?",
            "thought": "Click it",
            "action": {"type": "click", "x": 120, "y": 240},
        })
        parsed = parse_agent_response(plain)
        self.assertEqual(parsed["action"], {"type": "click", "x": 120, "y": 240})
        self.assertEqual(parsed["confusion"], "Where is undo?")

        fenced = "Here is my move:\n```json\n" + json.dumps({
            "observation": "Done",
            "action": {"type": "stop", "status": "complete", "summary": "Finished"},
        }) + "\n```"
        parsed2 = parse_agent_response(fenced)
        self.assertEqual(parsed2["action"]["type"], "stop")
        self.assertEqual(parsed2["action"]["status"], "complete")

        # Non-action JSON in fence 1 + real action in fence 2
        two_fences_ok = '```json\n{"example": 1}\n```\n```json\n{"action": {"type": "wait", "ms": 200}}\n```'
        self.assertEqual(parse_agent_response(two_fences_ok)["action"], {"type": "wait", "ms": 200})

        # Single-space key is allowed; multi-space is rejected
        self.assertEqual(parse_agent_response('{"action": {"type": "key", "key": " "}}')["action"]["key"], " ")
        self.assertEqual(parse_agent_response('{"action": {"type": "stop"}}')["action"]["status"], "stuck")

        # Trailing prose after JSON object
        trailing = '{"observation": "ok", "action": {"type": "wait", "ms": 250}} Done!'
        self.assertEqual(parse_agent_response(trailing)["action"], {"type": "wait", "ms": 250})

        # Invalid cases (including multi-fence ambiguity & prose+NaN poisoning)
        for bad in (
            '{"action": {"type": "eval", "code": "alert(1)"}}',
            '{"action": {"type": "click", "x": "10", "y": 20}}',
            '{"action": {"type": "click", "x": NaN, "y": 20}}',
            '{"action": {"type": "click", "x": true, "y": 20}}',
            '{"action": {"type": "type", "text": "hi", "clear": "false"}}',
            '{"action": {"type": "type", "text": 123}}',
            '{"action": {"type": "key", "key": "   "}}',
            '{"action": {"type": "wait", "ms": 0}}',
            '{"action": {"type": "wait", "ms": true}}',
            '{"action": {"type": "scroll", "dy": Infinity}}',
            '{"action": {"type": "stop", "status": "maybe"}}',
            '```json\n{"action":{"type":"wait","ms":100}}\n```\n```json\n{"action":{"type":"wait","ms":200}}\n```',
            'Earlier {"action":{"type":"wait","ms":100}} later {"action":{"type":"click","x":NaN,"y":1}}',
            "no json here",
        ):
            with self.assertRaises(ValueError, msg=f"Should reject: {bad}"):
                parse_agent_response(bad)

    def test_url_normalization_and_api_key_env(self):
        self.assertEqual(normalize_chat_completions_url("http://127.0.0.1:11434"), "http://127.0.0.1:11434/v1/chat/completions")
        self.assertEqual(normalize_chat_completions_url("http://127.0.0.1:8080/v1"), "http://127.0.0.1:8080/v1/chat/completions")
        self.assertEqual(
            normalize_chat_completions_url("https://generativelanguage.googleapis.com/v1beta/openai"),
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        )
        self.assertEqual(
            normalize_chat_completions_url("https://generativelanguage.googleapis.com/v1beta"),
            "https://generativelanguage.googleapis.com/v1beta/chat/completions",
        )
        self.assertEqual(
            normalize_chat_completions_url("https://example.openai.azure.com/openai/deployments/gpt4o?api-version=2024-02-01"),
            "https://example.openai.azure.com/openai/deployments/gpt4o/chat/completions?api-version=2024-02-01",
        )
        with self.assertRaises(ValueError):
            OpenAICompatBackend("https://api.openai.com/v1", "gpt-4o", api_key_env="DEFINITELY_UNSET_PERCEPT_KEY_12345")
        with self.assertRaises(ValueError):
            OpenAICompatBackend("https://api.openai.com/v1", "gpt-4o", api_key_env="")
        with patch.dict(os.environ, {"PERCEPT_DUMMY_KEY": "sk-test-secret"}):
            with self.assertRaises(ValueError):
                OpenAICompatBackend("http://remote.example.com/v1", "gpt-4o", api_key_env="PERCEPT_DUMMY_KEY")
        # Production newcomer spec must validate cleanly
        spec = load_explore_spec(REPO_ROOT / "percept" / "explore" / "specs" / "auradream_newcomer.json")
        self.assertEqual(len(spec["tasks"]), 3)

    def test_openai_compat_backend_payload_retry_and_sanitization(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "shot.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            captured = []
            headers_seen = []

            class FakeResp:
                def __init__(self, finish_reason="stop", content=None, raw_body=None):
                    self.finish_reason = finish_reason
                    self.raw_body = raw_body
                    self.content = content if content is not None else json.dumps({
                        "observation": "ok", "confusion": "", "thought": "wait", "action": {"type": "wait", "ms": 200},
                    })

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    if self.raw_body is not None:
                        return self.raw_body
                    return json.dumps({
                        "choices": [{"finish_reason": self.finish_reason, "message": {"content": self.content}}]
                    }).encode("utf-8")

            def fake_urlopen(req, timeout=None):
                captured.append(json.loads(req.data.decode("utf-8")))
                headers_seen.append(dict(req.header_items()))
                return FakeResp()

            with patch.dict(os.environ, {"PERCEPT_TEST_API_KEY": "sk-super-secret-xyz"}):
                backend = OpenAICompatBackend(
                    "http://127.0.0.1:9999", "test-vlm", api_key_env="PERCEPT_TEST_API_KEY", keep_images=2
                )
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                for step in range(3):
                    # Also exercise partial viewport dict safely (no KeyError).
                    backend.next_action(
                        goal="Test",
                        viewport={"mobile": True},
                        screenshot_grid=img,
                        receipt={"step": step, "screenshot_grid": "C:/secret/host/path.png", "hit": "button#secret"},
                    )

            self.assertEqual(len(captured), 3)
            self.assertEqual(headers_seen[0].get("Authorization"), "Bearer sk-super-secret-xyz")
            last_prompt = captured[2]["messages"][-1]["content"][0]["text"]
            self.assertNotIn("C:/secret", last_prompt)
            self.assertNotIn("button#secret", last_prompt)
            user_msgs = [m for m in captured[2]["messages"] if m["role"] == "user"]
            self.assertIsInstance(user_msgs[0]["content"], str)
            self.assertIsNone(backend.history[0]["user_with_image"])

            # List-typed message content works
            list_resp = FakeResp(raw_body=json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": [{"type": "text", "text": '{"action":{"type":"wait","ms":150}}'}]}}]
            }).encode("utf-8"))
            with patch("urllib.request.urlopen", return_value=list_resp):
                self.assertEqual(backend.next_action(goal="List", viewport={"width": 640, "height": 400}, screenshot_grid=img)["action"]["ms"], 150)

            # Non-dict choices[0] raises clean RuntimeError (not AttributeError)
            bad_choice = FakeResp(raw_body=json.dumps({"choices": [None]}).encode("utf-8"))
            with patch("urllib.request.urlopen", return_value=bad_choice):
                with self.assertRaises(RuntimeError):
                    backend.next_action(goal="Bad", viewport={"width": 640, "height": 400}, screenshot_grid=img)

            # Non-retryable 401 fails on attempt 1 and redacts secret key
            err401 = urllib.error.HTTPError("http://x", 401, "Unauth", {}, io.BytesIO(b"bad key sk-super-secret-xyz"))
            with patch("urllib.request.urlopen", side_effect=[err401]) as mock_open:
                with self.assertRaises(RuntimeError) as ctx:
                    backend.next_action(goal="Auth", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertEqual(mock_open.call_count, 1)
                self.assertNotIn("sk-super-secret-xyz", str(ctx.exception))
                self.assertIn("<redacted>", str(ctx.exception))

            # Truncated response raises clear error
            with patch("urllib.request.urlopen", return_value=FakeResp(finish_reason="length", content='{"obs')):
                with self.assertRaises(RuntimeError) as ctx:
                    backend.next_action(goal="Test", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertIn("truncated", str(ctx.exception).lower())

            # Retry on transient HTTP 429 respects Retry-After header
            err429 = urllib.error.HTTPError("http://x", 429, "Too Many", {"Retry-After": "2"}, io.BytesIO(b"rate limit"))
            with patch("urllib.request.urlopen", side_effect=[err429, FakeResp()]), patch("time.sleep") as mock_sleep:
                res = backend.next_action(goal="Retry", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertEqual(res["action"]["type"], "wait")
                mock_sleep.assert_called_once_with(2.0)

            # Retry on http.client.IncompleteRead succeeds
            import http.client
            with patch("urllib.request.urlopen", side_effect=[http.client.IncompleteRead(b""), FakeResp()]), patch("time.sleep"):
                res = backend.next_action(goal="RetryIR", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertEqual(res["action"]["type"], "wait")

        self.assertEqual(
            sanitize_receipt_for_vlm({"step": 1, "done": False, "hit": "secret", "screenshot_grid": "/abs/path"}),
            {"step": 1, "done": False},
        )

    def test_report_digest_verdicts_and_escaping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Empty study directory renders cleanly
            empty_sum = build_study_report(root / "empty", title="Empty Study")
            self.assertEqual(empty_sum["counts"]["tasks"], 0)

            # 1. False pass
            t1 = root / "task-false"
            t1.mkdir()
            (t1 / "trace.json").write_text(json.dumps({
                "task_id": "dup", "task_title": "Dup False", "goal": "Do A",
                "viewport": {"width": 640, "height": 400}, "max_steps": 5,
                "claimed_status": "complete", "claimed_summary": "Done",
                "evaluation": {"verified": False, "checks": {"saved": False}},
                "page_errors": ["TypeError: boom <!-- <script>x</script>"],
                "steps": [{
                    "step": 1, "screenshot_before": "step-00.png", "screenshot_after": "step-01.png",
                    "observation": "Saw button", "confusion": "Icon had no label", "thought": "Clicked it",
                    "action": {"type": "click", "x": 100, "y": 120},
                    "receipt": {"screen_changed": False, "change_pct": 0, "focused_input": False, "action_applied": False},
                    "private": {"hit": "button#x", "network": []},
                }],
            }), encoding="utf-8")
            # 2. Unverified
            t2 = root / "task-unverified"
            t2.mkdir()
            (t2 / "trace.json").write_text(json.dumps({
                "task_id": "dup", "task_title": "Dup Unverified", "goal": "Do B",
                "viewport": {"width": 640, "height": 400}, "max_steps": 5,
                "claimed_status": "complete", "evaluation": {"verified": None, "checks": {}}, "steps": [],
            }), encoding="utf-8")
            # 3. Non-dict evaluation normalized onto task
            t3 = root / "task-eval-err"
            t3.mkdir()
            (t3 / "trace.json").write_text(json.dumps({
                "task_id": "eval-err", "task_title": "Eval Crash", "goal": "Do C",
                "viewport": {"width": 640, "height": 400}, "max_steps": 5,
                "claimed_status": "complete", "evaluation": "not-a-dict", "steps": [],
            }), encoding="utf-8")
            # 4. Budget exhausted
            t4 = root / "task-budget"
            t4.mkdir()
            (t4 / "trace.json").write_text(json.dumps({
                "task_id": "budget", "task_title": "Budget", "goal": "Do D",
                "viewport": {"width": 640, "height": 400}, "max_steps": 2,
                "claimed_status": "budget_exhausted", "evaluation": {"verified": False, "checks": {}}, "steps": [],
            }), encoding="utf-8")
            # 5. Corrupt trace.json isolated cleanly
            t5 = root / "task-corrupt"
            t5.mkdir()
            (t5 / "trace.json").write_text("{bad json", encoding="utf-8")

            summary = build_study_report(root, title="Test Study")
            self.assertEqual(summary["counts"]["claimed_but_failed"], 1)
            self.assertEqual(summary["counts"]["unverified"], 1)
            self.assertEqual(summary["counts"]["eval_errors"], 1)
            self.assertEqual(summary["counts"]["stuck_or_budget"], 1)
            self.assertEqual(summary["counts"]["task_errors"], 1)
            self.assertEqual(summary["counts"]["no_effect_steps"], 1)
            self.assertEqual(summary["counts"]["confusion_notes"], 1)
            # Normalized evaluation must match badge rendering
            ev_task = next(t for t in summary["tasks"] if t["task_id"] == "eval-err")
            self.assertIsInstance(ev_task["evaluation"], dict)
            self.assertIn("error", ev_task["evaluation"])

            html_out = render_explore_html(summary)
            self.assertIn("Icon had no label", html_out)
            self.assertIn("FALSE PASS", html_out)
            self.assertIn("UNVERIFIED", html_out)
            self.assertIn("EVAL ERROR", html_out)
            self.assertIn("Page Errors", html_out)
            self.assertNotIn("<!-- <script>x</script>", html_out)
            self.assertIn("data-dir=", html_out)
            self.assertIn('"task_dir": "task-false"', html_out)


class ExploreEndToEndTests(unittest.TestCase):
    def _run_serve(self, spec_path: Path, task_id: str, out_dir: Path, static_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / "_serve_test.log"
        log_handle = log_path.open("wb")
        proc = subprocess.Popen(
            [
                sys.executable, "-m", "percept.explore", "serve",
                "--spec", str(spec_path),
                "--task", task_id,
                "--output", str(out_dir),
                "--static-dir", str(static_dir),
            ],
            cwd=str(REPO_ROOT),
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_platform_kwargs(new_session=True),
        )
        ready_file = out_dir / "session-ready.json"
        deadline = time.monotonic() + 25
        try:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    log_handle.flush()
                    txt = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
                    self.fail(f"serve exited early: {proc.returncode}\n{txt}")
                if ready_file.exists():
                    try:
                        ready = json.loads(ready_file.read_text(encoding="utf-8"))
                        return proc, ready, log_handle
                    except (json.JSONDecodeError, OSError):
                        time.sleep(0.05)
                        continue
                time.sleep(0.1)
            terminate_proc(proc)
            self.fail("serve timed out waiting for session-ready.json")
        except BaseException:
            terminate_proc(proc)
            log_handle.close()
            raise

    def _act(self, out_dir: Path, payload: dict) -> dict:
        proc = subprocess.run(
            [
                sys.executable, "-m", "percept.explore", "act",
                "--dir", str(out_dir),
                "--action-json", json.dumps(payload),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_ruler_dimensions_boundary_actions_and_cli(self):
        node = find_node_exe(min_major=22)
        with tempfile.TemporaryDirectory(prefix="percept-explore-e2e-") as tmp:
            root = Path(tmp)
            site = root / "site"
            site.mkdir()
            (site / "index.html").write_text(APP_HTML, encoding="utf-8")

            spec = {
                "title": "Fixture Explore",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 14,
                "tasks": [{
                    "id": "save-fox",
                    "title": "Save Fox",
                    "url": "/index.html",
                    "goal": "Type 'Fox' into the name field and click Save Name.",
                    "step_probe_js": "window.__saved ? { saved: window.__saved } : null",
                    "evaluate_js": "({ verified: window.__saved === 'Fox' && window.__dbl >= 1 && window.__hover >= 1 && window.__lastKey === 'Ctrl+a' && window.__scrollY > 0 && window.__perceptPrivate.probes[0] === null && window.__perceptPrivate.probes.length >= 2, checks: { saved_fox: window.__saved === 'Fox', dbl: window.__dbl >= 1, hover: window.__hover >= 1, last_key: window.__lastKey === 'Ctrl+a', scrolled: window.__scrollY > 0, probe0_null: window.__perceptPrivate.probes[0] === null } })",
                }],
            }
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")

            # explore list CLI
            self.assertEqual(explore_main(["list", "--spec", str(spec_path)]), 0)

            # 1. Premature false stop must fail verification
            false_dir = root / "study" / "false-claim"
            proc1, ready1, log1 = self._run_serve(spec_path, "save-fox", false_dir, site)
            try:
                self.assertNotIn("evaluate_js", ready1)
                self.assertNotIn("step_probe_js", ready1)
                check_dims = (
                    f"import {{ readFileSync }} from 'node:fs';"
                    f"import {{ decodePng }} from {json.dumps((REPO_ROOT / 'percept' / 'stress' / 'png_util.mjs').as_uri())};"
                    f"const c = decodePng(readFileSync({json.dumps(ready1['screenshot_clean'])}));"
                    f"const g = decodePng(readFileSync({json.dumps(ready1['screenshot_grid'])}));"
                    f"console.log(JSON.stringify({{cw:c.width, ch:c.height, gw:g.width, gh:g.height}}));"
                )
                dp = subprocess.run([node, "--input-type=module", "-e", check_dims], capture_output=True, text=True, encoding="utf-8", timeout=20)
                self.assertEqual(dp.returncode, 0, dp.stderr)
                self.assertEqual(json.loads(dp.stdout), {"cw": 640, "ch": 400, "gw": 668, "gh": 428})

                res = self._act(false_dir, {
                    "observation": "Input and button",
                    "confusion": "",
                    "thought": "Stop early",
                    "action": {"type": "stop", "status": "complete", "summary": "Claimed done"},
                })
                self.assertEqual(set(res.keys()), {"receipt", "done", "evaluation"})
                self.assertTrue(res["done"])
                self.assertFalse(res["evaluation"]["verified"])
                self.assertEqual(set(res["receipt"].keys()) - set(ALLOWED_RECEIPT_KEYS), set())
                proc1.wait(timeout=15)
            finally:
                terminate_proc(proc1)
                log1.close()

            # 2. Full action suite + strict auth/CSRF/OOB/409/413 checks + trace.json verification
            ok_dir = root / "study" / "real-complete"
            proc2, ready2, log2 = self._run_serve(spec_path, "save-fox", ok_dir, site)
            try:
                token = ready2["token"]
                base_hdrs = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

                def raw_req(method, path, body=None, headers=None):
                    req = urllib.request.Request(
                        f"{ready2['url']}{path}",
                        data=body,
                        headers=headers if headers is not None else base_hdrs,
                        method=method,
                    )
                    try:
                        with loopback_urlopen(req, timeout=15) as resp:
                            return resp.status, json.loads(resp.read().decode("utf-8"))
                    except urllib.error.HTTPError as err:
                        try:
                            return err.code, None
                        finally:
                            err.close()

                # Auth / Origin / Content-Type / 404 / 413 checks
                self.assertEqual(raw_req("GET", "/state", headers={})[0], 401)
                self.assertEqual(raw_req("GET", "/state", headers={"Authorization": f"Bearer {token}", "Origin": "http://evil.test"})[0], 403)
                self.assertEqual(raw_req("GET", "/state", headers={"Authorization": f"Bearer {token}"})[0], 200)
                self.assertEqual(raw_req("GET", "/nope", headers={"Authorization": f"Bearer {token}"})[0], 404)
                self.assertEqual(raw_req("POST", "/act", body=b"{}", headers={"Authorization": f"Bearer {token}", "Content-Type": "text/plain"})[0], 415)
                self.assertEqual(raw_req("POST", "/act", body=b"null")[0], 400)
                self.assertEqual(raw_req("POST", "/act", body=b"x" * (2 * 1024 * 1024 + 100))[0], 413)

                def assert_sanitized(reply):
                    self.assertEqual(set(reply["receipt"].keys()) - set(ALLOWED_RECEIPT_KEYS), set(), reply["receipt"])
                    self.assertNotIn("screenshot_grid", reply["receipt"])
                    if reply["done"]:
                        self.assertEqual(set(reply.keys()), {"receipt", "done", "evaluation"})
                    else:
                        self.assertEqual(set(reply.keys()), {"receipt", "screenshot_grid", "done"})

                r1 = self._act(ok_dir, {"observation": "Empty", "action": {"type": "click", "x": 100, "y": 60}})
                assert_sanitized(r1)
                self.assertTrue(r1["receipt"]["focused_input"])

                # Out-of-bounds click rejected with action_applied: false
                r_oob = self._act(ok_dir, {"observation": "OOB", "action": {"type": "click", "x": 9999, "y": -50}})
                assert_sanitized(r_oob)
                self.assertFalse(r_oob["receipt"]["action_applied"])

                r2 = self._act(ok_dir, {"observation": "Focused", "action": {"type": "type", "text": "OldText"}})
                assert_sanitized(r2)
                self.assertTrue(r2["receipt"]["screen_changed"])

                turn_file = root / "turn.json"
                turn_file.write_text(json.dumps({"observation": "Clear and type", "action": {"type": "type", "text": "Fox", "clear": True}}), encoding="utf-8")
                af = subprocess.run(
                    [sys.executable, "-m", "percept.explore", "act", "--dir", str(ok_dir), "--action-file", str(turn_file)],
                    cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(af.returncode, 0, af.stderr)
                assert_sanitized(json.loads(af.stdout))

                # Concurrent /act serialization check synchronized with Barrier(2)
                barrier = threading.Barrier(2)

                def post_wait(_):
                    barrier.wait(timeout=5)
                    return raw_req("POST", "/act", body=json.dumps({"action": {"type": "wait", "ms": 600}}).encode("utf-8"))[0]

                with ThreadPoolExecutor(max_workers=2) as pool:
                    statuses = sorted(list(pool.map(post_wait, range(2))))
                self.assertEqual(statuses, [200, 409])

                assert_sanitized(self._act(ok_dir, {"observation": "Save", "action": {"type": "click", "x": 100, "y": 120}}))
                assert_sanitized(self._act(ok_dir, {"observation": "Dbl", "action": {"type": "double_click", "x": 100, "y": 120}}))
                assert_sanitized(self._act(ok_dir, {"observation": "Hover", "action": {"type": "hover", "x": 260, "y": 120}}))
                r_key = self._act(ok_dir, {"observation": "Key", "action": {"type": "key", "key": "ctrl+a"}})
                assert_sanitized(r_key)
                self.assertTrue(r_key["receipt"]["action_applied"])
                assert_sanitized(self._act(ok_dir, {"observation": "Scroll", "action": {"type": "scroll", "x": 320, "y": 200, "dy": 400}}))

                r_stop = self._act(ok_dir, {"observation": "Done", "action": {"type": "stop", "status": "complete", "summary": "Saved Fox"}})
                assert_sanitized(r_stop)
                self.assertTrue(r_stop["done"])
                self.assertTrue(r_stop["evaluation"]["verified"], r_stop["evaluation"])
                proc2.wait(timeout=15)

                trace = json.loads((ok_dir / "trace.json").read_text(encoding="utf-8"))
                self.assertEqual(trace["initial_screenshot"], "step-00.png")
                self.assertEqual(trace["initial_grid"], "step-00-grid.png")
                self.assertEqual(trace["steps_taken"], len(trace["steps"]))
                self.assertTrue(any(s["private"]["hit"] and "save" in s["private"]["hit"] for s in trace["steps"]))
                self.assertTrue((ok_dir / "step-00.png").exists())
            finally:
                terminate_proc(proc2)
                log2.close()

            # 3. Report CLI builds study cleanly
            rep_rc = cmd_report(type("Args", (), {"dir": str(root / "study"), "title": "E2E Study"})())
            self.assertEqual(rep_rc, 0)
            summary = json.loads((root / "study" / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["counts"]["tasks"], 2)
            self.assertEqual(summary["counts"]["verified_pass"], 1)
            self.assertEqual(summary["counts"]["claimed_but_failed"], 1)
            self.assertTrue((root / "study" / "index.html").exists())

    def test_cmd_run_partial_viewport_stale_cleanup_and_partial_trace_flush(self):
        with tempfile.TemporaryDirectory(prefix="percept-explore-run-") as tmp:
            root = Path(tmp)
            site = root / "site"
            site.mkdir()
            (site / "index.html").write_text(
                "<!doctype html><html><body>"
                "<button id='go' style='position:absolute;left:20px;top:20px;width:100px;height:40px'>Go</button>"
                "<div id='out'></div>"
                "<script>"
                "window.__clicks = 0;"
                "document.getElementById('go').onclick = () => { window.__clicks++; fetch('/api/ok'); fetch('/api/fail'); };"
                "setTimeout(() => { window.alert('ignored'); }, 10);"
                "</script></body></html>",
                encoding="utf-8",
            )

            # Mock app server serving index + /api/ok (200) + /api/fail (500)
            class AppHandler(BaseHTTPRequestHandler):
                def do_GET(self):
                    if self.path == "/api/ok":
                        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"ok":true}')
                    elif self.path == "/api/fail":
                        self.send_response(500); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"err":true}')
                    else:
                        body = (site / "index.html").read_bytes()
                        self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(body)

                def log_message(self, *_args):
                    pass

            app_srv = ThreadingHTTPServer(("127.0.0.1", 0), AppHandler)
            app_thread = threading.Thread(target=app_srv.serve_forever, daemon=True)
            app_thread.start()
            app_url = f"http://127.0.0.1:{app_srv.server_address[1]}"

            # Mock OpenAI-compatible VLM server: task-ok clicks then stops; task-mid-fail clicks then returns 500
            vlm_calls = {"n": 0}

            class VlmHandler(BaseHTTPRequestHandler):
                def do_POST(self):
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    vlm_calls["n"] += 1
                    goal = body["messages"][-1]["content"][0]["text"]
                    step_count = sum(1 for m in body["messages"] if m["role"] == "assistant")
                    if "FAIL_MID" in goal:
                        if step_count == 0:
                            action = {"observation": "btn", "action": {"type": "click", "x": 60, "y": 40}}
                        else:
                            self.send_response(400)
                            self.send_header("Content-Type", "application/json")
                            self.end_headers()
                            self.wfile.write(b'{"error":"boom"}')
                            return
                    else:
                        action = {"observation": "btn", "action": {"type": "click", "x": 60, "y": 40}} if step_count == 0 else {"observation": "done", "action": {"type": "stop", "status": "complete", "summary": "ok"}}
                    resp = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(action)}}]}
                    raw = json.dumps(resp).encode("utf-8")
                    self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(raw)

                def log_message(self, *_args):
                    pass

            vlm_srv = ThreadingHTTPServer(("127.0.0.1", 0), VlmHandler)
            vlm_thread = threading.Thread(target=vlm_srv.serve_forever, daemon=True)
            vlm_thread.start()
            vlm_url = f"http://127.0.0.1:{vlm_srv.server_address[1]}"

            try:
                spec = {
                    "schema": "percept.explore.spec.v1",
                    "title": "Run CLI Study",
                    "viewport": {"width": 640, "height": 400},
                    "tasks": [
                        {
                            "id": "task-ok",
                            "title": "Task OK",
                            "url": "/",
                            "viewport": {"mobile": True},  # partial override merges width/height!
                            "max_steps": 4,
                            "goal": "Click Go and stop",
                            "evaluate_js": "({ verified: window.__clicks === 1 && window.__perceptPrivate.network.some(n => n.path === '/api/ok' && n.status === 200) && window.__perceptPrivate.network.some(n => n.path === '/api/fail' && n.status === 500), checks: { clicked: window.__clicks === 1 } })",
                        },
                        {
                            "id": "task-mid-fail",
                            "title": "Task Mid Fail",
                            "url": "/",
                            "max_steps": 4,
                            "goal": "FAIL_MID test partial trace flush",
                        },
                    ],
                }
                spec_path = root / "run_spec.json"
                spec_path.write_text(json.dumps(spec), encoding="utf-8")
                study_dir = root / "out"
                # Seed stale artifacts in task-ok
                stale_dir = study_dir / "task-ok"
                stale_dir.mkdir(parents=True)
                (stale_dir / "step-99.png").write_bytes(b"stale")
                (stale_dir / "trace.json").write_text('{"stale": true}', encoding="utf-8")

                rc = explore_main([
                    "run",
                    "--spec", str(spec_path),
                    "--output", str(study_dir),
                    "--url", app_url,
                    "--endpoint", vlm_url,
                    "--model", "mock-vlm",
                    "--timeout", "30",
                    "--max-tokens", "768",
                ])
                self.assertEqual(rc, 1)  # task-mid-fail errored
                # Stale file removed
                self.assertFalse((stale_dir / "step-99.png").exists())
                # Task OK passed & network tracked + alert auto-dismissed
                t_ok = json.loads((stale_dir / "trace.json").read_text(encoding="utf-8"))
                self.assertTrue(t_ok["evaluation"]["verified"], t_ok)
                self.assertTrue(any("alert" in e.lower() for e in t_ok["page_errors"]), t_ok["page_errors"])
                # Task mid-fail flushed collected step 1 into trace.json via /shutdown!
                t_fail = json.loads((study_dir / "task-mid-fail" / "trace.json").read_text(encoding="utf-8"))
                self.assertEqual(len(t_fail["steps"]), 1, t_fail)
                self.assertTrue(t_fail.get("error"))
                # Clean single-task run exits 0
                rc_ok = explore_main([
                    "run", "--spec", str(spec_path), "--task", "task-ok",
                    "--output", str(root / "out-ok"), "--url", app_url,
                    "--endpoint", vlm_url, "--model", "mock-vlm",
                ])
                self.assertEqual(rc_ok, 0)
            finally:
                app_srv.shutdown(); app_srv.server_close(); app_thread.join(timeout=5)
                vlm_srv.shutdown(); vlm_srv.server_close(); vlm_thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
