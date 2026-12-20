"""Unit and real-browser E2E tests for percept.explore."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.request

from percept.explore.backends import OpenAICompatBackend, parse_agent_response
from percept.explore.report import render_explore_html
from percept.explore.runner import build_study_report
from percept.stress.runner import _terminate_proc

REPO_ROOT = Path(__file__).resolve().parents[1]

APP_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Explore Fixture</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #111; color: #eee; font: 16px/1.4 sans-serif; }
  #name { position: absolute; left: 40px; top: 40px; width: 220px; height: 40px; font-size: 16px; }
  #save { position: absolute; left: 40px; top: 100px; width: 140px; height: 44px; font-size: 16px; }
  #status { position: absolute; left: 40px; top: 170px; font-size: 18px; }
</style>
</head>
<body>
  <input id="name" type="text" placeholder="Enter name">
  <button id="save" type="button">Save Name</button>
  <div id="status">Saved: (none)</div>
  <script>
    window.__saved = '';
    document.getElementById('save').addEventListener('click', () => {
      window.__saved = document.getElementById('name').value.trim();
      document.getElementById('status').textContent = 'Saved: ' + (window.__saved || '(none)');
    });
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

        with self.assertRaises(ValueError):
            parse_agent_response('{"action": {"type": "eval", "code": "alert(1)"}}')
        with self.assertRaises(ValueError):
            parse_agent_response('{"action": {"type": "click", "x": "10", "y": 20}}')
        with self.assertRaises(ValueError):
            parse_agent_response("no json here")

    def test_openai_compat_backend_payload_and_rolling_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "shot.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            captured = []

            class FakeResp:
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def read(self):
                    return json.dumps({
                        "choices": [{
                            "message": {
                                "content": json.dumps({
                                    "observation": "ok",
                                    "confusion": "",
                                    "thought": "wait",
                                    "action": {"type": "wait", "ms": 200},
                                })
                            }
                        }]
                    }).encode("utf-8")

            def fake_urlopen(req, timeout=None):
                captured.append(json.loads(req.data.decode("utf-8")))
                return FakeResp()

            backend = OpenAICompatBackend("http://127.0.0.1:9999", "test-vlm", keep_images=2)
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                for step in range(3):
                    backend.next_action(goal="Test", viewport={"width": 640, "height": 400}, screenshot_grid=img, receipt={"step": step})

            self.assertEqual(len(captured), 3)
            # On turn 3 with keep_images=2, turn 1 user message should be downgraded to text-only
            msgs = captured[2]["messages"]
            user_msgs = [m for m in msgs if m["role"] == "user"]
            self.assertIsInstance(user_msgs[0]["content"], str)
            self.assertIsInstance(user_msgs[1]["content"], list)
            self.assertIsInstance(user_msgs[2]["content"], list)

    def test_report_digest_and_false_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            t1 = root / "task-a"
            t1.mkdir()
            (t1 / "trace.json").write_text(json.dumps({
                "task_id": "task-a",
                "task_title": "Task A",
                "goal": "Do A",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 5,
                "claimed_status": "complete",
                "claimed_summary": "Done",
                "evaluation": {"verified": False, "checks": {"saved": False}},
                "steps": [{
                    "step": 1,
                    "screenshot_before": "step-00.png",
                    "observation": "Saw button",
                    "confusion": "Icon had no label",
                    "thought": "Clicked it",
                    "action": {"type": "click", "x": 100, "y": 120},
                    "receipt": {"screen_changed": False, "change_pct": 0, "focused_input": False},
                    "private": {"hit": "button#x", "network": []},
                }],
            }), encoding="utf-8")
            summary = build_study_report(root, title="Test Study")
            self.assertEqual(summary["counts"]["claimed_but_failed"], 1)
            self.assertEqual(summary["counts"]["no_effect_steps"], 1)
            self.assertEqual(summary["counts"]["confusion_notes"], 1)
            html_out = render_explore_html(summary)
            self.assertIn("Icon had no label", html_out)
            self.assertIn("FALSE PASS", html_out)


class ExploreEndToEndTests(unittest.TestCase):
    def _run_serve(self, spec_path: Path, task_id: str, out_dir: Path, static_dir: Path):
        proc = subprocess.Popen(
            [
                sys.executable, "-m", "percept.explore", "serve",
                "--spec", str(spec_path),
                "--task", task_id,
                "--output", str(out_dir),
                "--static-dir", str(static_dir),
            ],
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        ready_file = out_dir / "session-ready.json"
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if ready_file.exists():
                return proc, json.loads(ready_file.read_text(encoding="utf-8"))
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=2)
                self.fail(f"serve exited early: {proc.returncode}\n{out}\n{err}")
            time.sleep(0.1)
        _terminate_proc(proc)
        self.fail("serve timed out waiting for session-ready.json")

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
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_ruler_dimensions_false_pass_and_real_completion(self):
        self.assertIsNotNone(shutil.which("node"))
        with tempfile.TemporaryDirectory(prefix="percept-explore-e2e-") as tmp:
            root = Path(tmp)
            site = root / "site"
            site.mkdir()
            (site / "index.html").write_text(APP_HTML, encoding="utf-8")

            spec = {
                "title": "Fixture Explore",
                "viewport": {"width": 640, "height": 400},
                "max_steps": 8,
                "tasks": [{
                    "id": "save-fox",
                    "title": "Save Fox",
                    "url": "/index.html",
                    "goal": "Type 'Fox' into the name field and click Save Name.",
                    "evaluate_js": "({ verified: window.__saved === 'Fox', checks: { saved_fox: window.__saved === 'Fox' } })",
                }],
            }
            spec_path = root / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")

            # 1. Premature false stop must fail verification
            false_dir = root / "study" / "false-claim"
            proc1, ready1 = self._run_serve(spec_path, "save-fox", false_dir, site)
            try:
                # Verify grid PNG is exactly +28px in each dimension
                node = shutil.which("node")
                check_dims = (
                    f"import {{ readFileSync }} from 'node:fs';"
                    f"import {{ decodePng }} from {json.dumps((REPO_ROOT / 'percept' / 'stress' / 'png_util.mjs').as_uri())};"
                    f"const c = decodePng(readFileSync({json.dumps(ready1['screenshot_clean'])}));"
                    f"const g = decodePng(readFileSync({json.dumps(ready1['screenshot_grid'])}));"
                    f"console.log(JSON.stringify({{cw:c.width, ch:c.height, gw:g.width, gh:g.height}}));"
                )
                dp = subprocess.run([node, "--input-type=module", "-e", check_dims], capture_output=True, text=True)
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
                proc1.wait(timeout=15)
            finally:
                _terminate_proc(proc1)
                if proc1.stdout:
                    proc1.stdout.close()
                if proc1.stderr:
                    proc1.stderr.close()

            # 2. Real coordinate click + type + click passes verification & keeps receipt sanitized
            ok_dir = root / "study" / "real-complete"
            proc2, _ = self._run_serve(spec_path, "save-fox", ok_dir, site)
            try:
                r1 = self._act(ok_dir, {"observation": "Empty", "action": {"type": "click", "x": 100, "y": 60}})
                self.assertTrue(r1["receipt"]["focused_input"])
                self.assertNotIn("hit", r1["receipt"])
                self.assertNotIn("network", r1["receipt"])

                r2 = self._act(ok_dir, {"observation": "Focused", "action": {"type": "type", "text": "Fox"}})
                self.assertTrue(r2["receipt"]["screen_changed"])

                r3 = self._act(ok_dir, {"observation": "Typed", "action": {"type": "click", "x": 100, "y": 120}})
                self.assertTrue(r3["receipt"]["screen_changed"])

                r4 = self._act(ok_dir, {"observation": "Saved", "action": {"type": "stop", "status": "complete", "summary": "Saved Fox"}})
                self.assertTrue(r4["done"])
                self.assertTrue(r4["evaluation"]["verified"])
                proc2.wait(timeout=15)
            finally:
                _terminate_proc(proc2)
                if proc2.stdout:
                    proc2.stdout.close()
                if proc2.stderr:
                    proc2.stderr.close()

            summary = build_study_report(root / "study", title="E2E Study")
            self.assertEqual(summary["counts"]["tasks"], 2)
            self.assertEqual(summary["counts"]["verified_pass"], 1)
            self.assertEqual(summary["counts"]["claimed_but_failed"], 1)
            self.assertTrue((root / "study" / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
