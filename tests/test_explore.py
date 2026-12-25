"""Unit and real-browser E2E tests for percept.explore."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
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
from percept.explore.runner import build_study_report, cmd_report
from percept.shared.process import REPO_ROOT, find_node_exe, terminate_proc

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

        # Trailing prose after JSON object
        trailing = '{"observation": "ok", "action": {"type": "wait", "ms": 250}} Done!'
        self.assertEqual(parse_agent_response(trailing)["action"], {"type": "wait", "ms": 250})

        # Invalid cases
        for bad in (
            '{"action": {"type": "eval", "code": "alert(1)"}}',
            '{"action": {"type": "click", "x": "10", "y": 20}}',
            '{"action": {"type": "click", "x": NaN, "y": 20}}',
            '{"action": {"type": "click", "x": true, "y": 20}}',
            '{"action": {"type": "type", "text": "hi", "clear": "false"}}',
            '{"action": {"type": "wait", "ms": 0}}',
            '{"action": {"type": "scroll", "dy": Infinity}}',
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
            normalize_chat_completions_url("https://example.openai.azure.com/openai/deployments/gpt4o/chat/completions?api-version=2024-02-01"),
            "https://example.openai.azure.com/openai/deployments/gpt4o/chat/completions?api-version=2024-02-01",
        )
        with self.assertRaises(ValueError):
            OpenAICompatBackend("https://api.openai.com/v1", "gpt-4o", api_key_env="DEFINITELY_UNSET_PERCEPT_KEY_12345")

    def test_openai_compat_backend_payload_retry_and_sanitization(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "shot.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            captured = []
            calls = {"n": 0}

            class FakeResp:
                def __init__(self, finish_reason="stop", content=None):
                    self.finish_reason = finish_reason
                    self.content = content or json.dumps({
                        "observation": "ok", "confusion": "", "thought": "wait", "action": {"type": "wait", "ms": 200},
                    })

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    return json.dumps({
                        "choices": [{"finish_reason": self.finish_reason, "message": {"content": self.content}}]
                    }).encode("utf-8")

            def fake_urlopen(req, timeout=None):
                calls["n"] += 1
                captured.append(json.loads(req.data.decode("utf-8")))
                return FakeResp()

            backend = OpenAICompatBackend("http://127.0.0.1:9999", "test-vlm", keep_images=2)
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                for step in range(3):
                    backend.next_action(
                        goal="Test",
                        viewport={"width": 640, "height": 400},
                        screenshot_grid=img,
                        receipt={"step": step, "screenshot_grid": "C:/secret/host/path.png", "hit": "button#secret"},
                    )

            self.assertEqual(len(captured), 3)
            # Receipt sent to VLM must NEVER include host paths or private hit data
            last_prompt = captured[2]["messages"][-1]["content"][0]["text"]
            self.assertNotIn("C:/secret", last_prompt)
            self.assertNotIn("button#secret", last_prompt)
            # Turn 1 image evicted from history and downgraded to text-only
            user_msgs = [m for m in captured[2]["messages"] if m["role"] == "user"]
            self.assertIsInstance(user_msgs[0]["content"], str)
            self.assertIsNone(backend.history[0]["user_with_image"])

            # Truncated response raises clear error
            with patch("urllib.request.urlopen", return_value=FakeResp(finish_reason="length", content='{"obs')):
                with self.assertRaises(RuntimeError) as ctx:
                    backend.next_action(goal="Test", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertIn("truncated", str(ctx.exception).lower())

            # Retry on transient HTTP 429 succeeds
            import io
            err429 = urllib.error.HTTPError("http://x", 429, "Too Many", {}, io.BytesIO(b"rate limit"))
            with patch("urllib.request.urlopen", side_effect=[err429, FakeResp()]), patch("time.sleep"):
                res = backend.next_action(goal="Retry", viewport={"width": 640, "height": 400}, screenshot_grid=img)
                self.assertEqual(res["action"]["type"], "wait")

        self.assertEqual(
            sanitize_receipt_for_vlm({"step": 1, "done": False, "hit": "secret", "screenshot_grid": "/abs/path"}),
            {"step": 1, "done": False},
        )

    def test_report_digest_verdicts_and_escaping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. False pass
            t1 = root / "task-false"
            t1.mkdir()
            (t1 / "trace.json").write_text(json.dumps({
                "task_id": "dup",
                "task_title": "Dup False",
                "goal": "Do A",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 5,
                "claimed_status": "complete",
                "claimed_summary": "Done",
                "evaluation": {"verified": False, "checks": {"saved": False}},
                "page_errors": ["TypeError: boom <!-- <script>x</script>"],
                "steps": [{
                    "step": 1,
                    "screenshot_before": "step-00.png",
                    "screenshot_after": "step-01.png",
                    "observation": "Saw button",
                    "confusion": "Icon had no label",
                    "thought": "Clicked it",
                    "action": {"type": "click", "x": 100, "y": 120},
                    "receipt": {"screen_changed": False, "change_pct": 0, "focused_input": False, "action_applied": False},
                    "private": {"hit": "button#x", "network": []},
                }],
            }), encoding="utf-8")
            # 2. Unverified (no evaluate_js)
            t2 = root / "task-unverified"
            t2.mkdir()
            (t2 / "trace.json").write_text(json.dumps({
                "task_id": "dup",
                "task_title": "Dup Unverified",
                "goal": "Do B",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 5,
                "claimed_status": "complete",
                "evaluation": {"verified": None, "checks": {}},
                "steps": [],
            }), encoding="utf-8")
            # 3. Evaluator crash
            t3 = root / "task-eval-err"
            t3.mkdir()
            (t3 / "trace.json").write_text(json.dumps({
                "task_id": "eval-err",
                "task_title": "Eval Crash",
                "goal": "Do C",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 5,
                "claimed_status": "complete",
                "evaluation": {"verified": False, "checks": {}, "error": "RefError"},
                "steps": [],
            }), encoding="utf-8")

            summary = build_study_report(root, title="Test Study")
            self.assertEqual(summary["counts"]["claimed_but_failed"], 1)
            self.assertEqual(summary["counts"]["unverified"], 1)
            self.assertEqual(summary["counts"]["eval_errors"], 1)
            self.assertEqual(summary["counts"]["no_effect_steps"], 1)
            self.assertEqual(summary["counts"]["confusion_notes"], 1)
            self.assertEqual(summary["confusion_notes"][0]["task_dir"], "task-false")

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
                "max_steps": 12,
                "tasks": [{
                    "id": "save-fox",
                    "title": "Save Fox",
                    "url": "/index.html",
                    "goal": "Type 'Fox' into the name field and click Save Name.",
                    "step_probe_js": "({ saved: window.__saved || '', scrollY: window.scrollY })",
                    "evaluate_js": "({ verified: window.__saved === 'Fox' && window.__dbl >= 1 && window.__hover >= 1 && window.__scrollY > 0 && window.__perceptPrivate.probes.length >= 2, checks: { saved_fox: window.__saved === 'Fox', dbl: window.__dbl >= 1, hover: window.__hover >= 1, scrolled: window.__scrollY > 0 } })",
                }],
            }
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")

            # 1. Premature false stop must fail verification
            false_dir = root / "study" / "false-claim"
            proc1, ready1, log1 = self._run_serve(spec_path, "save-fox", false_dir, site)
            try:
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
                self.assertTrue(res["done"])
                self.assertFalse(res["evaluation"]["verified"])
                self.assertEqual(set(res["receipt"].keys()) - set(ALLOWED_RECEIPT_KEYS), set())
                proc1.wait(timeout=15)
            finally:
                terminate_proc(proc1)
                log1.close()

            # 2. Full action suite + strict receipt allowlist + trace.json verification + --action-file
            ok_dir = root / "study" / "real-complete"
            proc2, ready2, log2 = self._run_serve(spec_path, "save-fox", ok_dir, site)
            try:
                def assert_sanitized(reply):
                    self.assertEqual(set(reply["receipt"].keys()) - set(ALLOWED_RECEIPT_KEYS), set(), reply["receipt"])
                    self.assertNotIn("screenshot_grid", reply["receipt"])
                    if not reply["done"]:
                        self.assertIn("screenshot_grid", reply)

                r1 = self._act(ok_dir, {"observation": "Empty", "action": {"type": "click", "x": 100, "y": 60}})
                assert_sanitized(r1)
                self.assertTrue(r1["receipt"]["focused_input"])

                r2 = self._act(ok_dir, {"observation": "Focused", "action": {"type": "type", "text": "OldText"}})
                assert_sanitized(r2)
                self.assertTrue(r2["receipt"]["screen_changed"])

                # Replace with clear=True via --action-file
                turn_file = root / "turn.json"
                turn_file.write_text(json.dumps({"observation": "Clear and type", "action": {"type": "type", "text": "Fox", "clear": True}}), encoding="utf-8")
                af = subprocess.run(
                    [sys.executable, "-m", "percept.explore", "act", "--dir", str(ok_dir), "--action-file", str(turn_file)],
                    cwd=str(REPO_ROOT), capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                self.assertEqual(af.returncode, 0, af.stderr)
                assert_sanitized(json.loads(af.stdout))

                # Concurrent /act serialization check (expect one 200 or one 409)
                def post_wait():
                    req = urllib.request.Request(
                        f"{ready2['url']}/act",
                        data=json.dumps({"action": {"type": "wait", "ms": 400}}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=15) as resp:
                            return resp.status
                    except urllib.error.HTTPError as err:
                        try:
                            return err.code
                        finally:
                            err.close()

                with ThreadPoolExecutor(max_workers=2) as pool:
                    statuses = sorted(list(pool.map(lambda _: post_wait(), range(2))))
                self.assertIn(200, statuses)
                self.assertIn(409, statuses)

                r_click = self._act(ok_dir, {"observation": "Save", "action": {"type": "click", "x": 100, "y": 120}})
                assert_sanitized(r_click)

                r_dbl = self._act(ok_dir, {"observation": "Dbl", "action": {"type": "double_click", "x": 100, "y": 120}})
                assert_sanitized(r_dbl)

                r_hov = self._act(ok_dir, {"observation": "Hover", "action": {"type": "hover", "x": 260, "y": 120}})
                assert_sanitized(r_hov)

                r_key = self._act(ok_dir, {"observation": "Key", "action": {"type": "key", "key": "ctrl+a"}})
                assert_sanitized(r_key)
                self.assertTrue(r_key["receipt"]["action_applied"])

                r_scr = self._act(ok_dir, {"observation": "Scroll", "action": {"type": "scroll", "x": 320, "y": 200, "dy": 400}})
                assert_sanitized(r_scr)

                r_stop = self._act(ok_dir, {"observation": "Done", "action": {"type": "stop", "status": "complete", "summary": "Saved Fox"}})
                assert_sanitized(r_stop)
                self.assertTrue(r_stop["done"])
                self.assertTrue(r_stop["evaluation"]["verified"], r_stop["evaluation"])
                proc2.wait(timeout=15)

                trace = json.loads((ok_dir / "trace.json").read_text(encoding="utf-8"))
                self.assertEqual(trace["initial_screenshot"], "step-00.png")
                self.assertEqual(trace["initial_grid"], "step-00-grid.png")
                self.assertTrue(any(s["private"]["hit"] and "save" in s["private"]["hit"] for s in trace["steps"]))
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


if __name__ == "__main__":
    unittest.main()
