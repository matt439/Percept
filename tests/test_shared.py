"""Unit tests for percept.shared (process.py, html_util.py, cdp_runtime.mjs)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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

from percept.shared.html_util import SHARED_JS_HELPERS, embed_json_script, sanitize_text
from percept.shared.process import (
    REPO_ROOT,
    atomic_write_json,
    find_node_exe,
    format_str,
    loopback_urlopen,
    managed_server,
    read_log_tail,
    resolve_server_ctx,
    serve_static,
    validate_explore_spec,
    validate_safe_id,
    validate_stress_spec,
    wait_ready_file,
)

CDP_RUNTIME = REPO_ROOT / "percept" / "shared" / "cdp_runtime.mjs"


class SharedHtmlUtilTests(unittest.TestCase):
    def test_embed_json_script_surrogates_and_non_finite_keys(self):
        payload = {
            "emoji_half": "abc\ud83d",
            "key_\ud83d": "val",
            float("nan"): "nan-key",
            "nested": [1.0, float("inf"), float("-inf"), "<!-- <script>x</script> -->\u2028\u2029"],
        }
        embedded = embed_json_script(payload)
        # Must encode cleanly as UTF-8 without UnicodeEncodeError.
        embedded.encode("utf-8")
        self.assertNotIn("<script>", embedded)
        self.assertIn("\\u003cscript\\u003e", embedded)
        self.assertIn("\\u2028", embedded)
        self.assertIn("\\u2029", embedded)
        self.assertNotIn("NaN", embedded)
        self.assertNotIn("Infinity", embedded)
        self.assertEqual(sanitize_text("ok\ud83d").encode("utf-8").decode("utf-8"), "ok\ufffd")

    def test_shared_js_helpers_strict_coercion_and_image_src(self):
        node = find_node_exe(min_major=22)
        script = f"""
import assert from 'node:assert/strict';
{SHARED_JS_HELPERS}
assert.equal(safeNum(null, 1280), 1280);
assert.equal(safeNum(undefined, 1280), 1280);
assert.equal(safeNum('', 1280), 1280);
assert.equal(safeNum('   ', 1280), 1280);
assert.equal(safeNum(false, 1280), 1280);
assert.equal(safeNum(true, 1280), 1280);
assert.equal(safeNum(0, 1280), 0);
assert.equal(safeNum('42', 1280), 42);
assert.equal(safeRgb([null, '', false]), null);
assert.equal(safeRgb([10, 20, undefined]), null);
assert.equal(safeRgb([10, 20, 30]), 'rgb(10,20,30)');
assert.equal(safeImageSrc('/abs/path.png'), null);
assert.equal(safeImageSrc('//evil/a.png'), null);
assert.equal(safeImageSrc('C:/win/a.png'), null);
assert.equal(safeImageSrc('javascript:alert(1)'), null);
assert.equal(safeImageSrc('screenshots/../secret.png'), null);
assert.equal(safeImageSrc('screenshots/a b.png'), 'screenshots/a%20b.png');
console.log('OK');
"""
        proc = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)


class SharedProcessTests(unittest.TestCase):
    def test_validate_safe_id_and_spec_validators(self):
        for bad_id in ("", "  ", "task1\n", "task1.", "CON", "nul.txt", "COM1", "lpt9.json", "../x", "a/b", "a..b"):
            with self.assertRaises(ValueError, msg=f"Should reject id={bad_id!r}"):
                validate_safe_id(bad_id, "id")
        self.assertEqual(validate_safe_id("valid-task_1.0", "id"), "valid-task_1.0")

        # Case-folded duplicates rejected in both validators
        with self.assertRaises(ValueError):
            validate_stress_spec({
                "profiles": [{"id": "Desk", "width": 1280, "height": 800}, {"id": "desk", "width": 1280, "height": 800}],
                "scenarios": [{"id": "s1"}],
            })
        with self.assertRaises(ValueError):
            validate_explore_spec({
                "tasks": [{"id": "TaskA", "goal": "A"}, {"id": "taska", "goal": "B"}],
            })

        # Stress validation branches
        for bad_stress in (
            "not-a-dict",
            {"schema": "bad", "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}]},
            {"non_scaling_text_severity": "error", "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}]},
            {"server": {"command": ["py"], "env": {"K": ["bad"]}}, "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}]},
            {"server": {"command": ["py"], "cwd": 123}, "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}]},
            {"profiles": [{"id": "p", "width": 1, "height": 100, "zoom": 10}], "scenarios": [{"id": "s"}]},
            {"profiles": [{"id": "p", "width": 100, "height": 100, "reduced_motion": "fast"}], "scenarios": [{"id": "s"}]},
            {"profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s", "devices": []}]},
            {"profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s", "profiles": []}]},
            {"profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s", "setup": "not-a-list"}]},
            {"profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s", "setup": [{"op": "wait_for"}]}]},
        ):
            with self.assertRaises(ValueError, msg=f"Should reject stress spec: {bad_stress!r}"):
                validate_stress_spec(bad_stress)

        # Explore validation branches
        for bad_explore in (
            "not-a-dict",
            {"schema": "bad", "tasks": [{"id": "t", "goal": "g"}]},
            {"viewport": {"width": 1280.5, "height": 800}, "tasks": [{"id": "t", "goal": "g"}]},
            {"track_origins": "http://127.0.0.1:8000", "tasks": [{"id": "t", "goal": "g"}]},
            {"api_prefixes": "/api/", "tasks": [{"id": "t", "goal": "g"}]},
            {"tasks": [{"id": "t", "goal": "g", "setup": [{"op": "wait", "ms": 100, "device": "desktop"}]}]},
            {"tasks": [{"id": "t", "goal": "g", "ready": {"selector": "#a", "state": "detached"}}]},
            {"tasks": [{"id": "t", "goal": "g", "max_steps": True}]},
        ):
            with self.assertRaises(ValueError, msg=f"Should reject explore spec: {bad_explore!r}"):
                validate_explore_spec(bad_explore)

    def test_format_str_log_tail_atomic_write_and_wait_ready(self):
        # Single-pass substitution must not double-expand placeholder text inside values.
        self.assertEqual(format_str("{a}|{b}", {"a": "{b}", "b": "VAL"}), "{b}|VAL")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "out.json"
            atomic_write_json(p, {"ok": True})
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")), {"ok": True})

            log = root / "big.log"
            log.write_text("0123456789" * 200 + "TAIL", encoding="utf-8")
            self.assertEqual(read_log_tail(log, limit=0), "")
            self.assertEqual(read_log_tail(log, limit=10), "456789TAIL")

            # wait_ready_file survives partial UTF-8 bytes
            ready = root / "ready.json"
            ready.write_bytes(b'{"url": "http://127.0.0.1:1", "note": "\xe2')  # truncated UTF-8

            class DummyProc:
                returncode = None

                def poll(self):
                    return None

            def writer():
                time.sleep(0.15)
                ready.write_text(json.dumps({"url": "http://127.0.0.1:1234"}), encoding="utf-8")

            t = threading.Thread(target=writer, daemon=True)
            t.start()
            res = wait_ready_file(ready, DummyProc(), log, timeout_s=3.0, require_key="url")
            t.join(timeout=2)
            self.assertEqual(res["url"], "http://127.0.0.1:1234")

    def test_static_server_confinement_and_spa_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            site = base / "site"
            site.mkdir()
            outside = base / "secret.txt"
            outside.write_text("TOP SECRET", encoding="utf-8")
            (site / "index.html").write_text("<h1>SPA Root</h1>", encoding="utf-8")
            (site / "app.js").write_text("console.log('ok');", encoding="utf-8")
            sub = site / "sub"
            sub.mkdir()
            symlink_created = False
            try:
                os.symlink(outside, sub / "index.html")
                symlink_created = True
            except (OSError, NotImplementedError):
                pass

            with serve_static(site, spa_fallback=True) as url:
                # Normal file + SPA fallback route
                with loopback_urlopen(f"{url}/app.js", timeout=5) as resp:
                    self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                with loopback_urlopen(f"{url}/settings/profile", timeout=5) as resp:
                    self.assertIn("SPA Root", resp.read().decode("utf-8"))

                # Traversal, trailing slash on file, NUL byte, Windows device name
                for path, expected_codes in (
                    ("/../secret.txt", (403, 404)),
                    ("/%2e%2e/secret.txt", (403, 404)),
                    ("/app.js/", (404,)),
                    ("/%00", (400,)),
                    ("/NUL", (403,)),
                    ("/CON.txt", (403,)),
                ):
                    with self.assertRaises(urllib.error.HTTPError, msg=f"path={path}") as ctx:
                        loopback_urlopen(f"{url}{path}", timeout=5)
                    try:
                        self.assertIn(ctx.exception.code, expected_codes, f"path={path} got {ctx.exception.code}")
                    finally:
                        ctx.exception.close()

                if symlink_created:
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        loopback_urlopen(f"{url}/sub/", timeout=5)
                    try:
                        self.assertEqual(ctx.exception.code, 403)
                    finally:
                        ctx.exception.close()

                # Non-loopback Host header rejected
                req = urllib.request.Request(f"{url}/app.js", headers={"Host": "evil.example"})
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    loopback_urlopen(req, timeout=5)
                try:
                    self.assertEqual(ctx.exception.code, 403)
                finally:
                    ctx.exception.close()

    def test_loopback_urlopen_security_and_redirect_refusal(self):
        with self.assertRaises(ValueError):
            loopback_urlopen("file:///etc/passwd")
        with self.assertRaises(ValueError):
            loopback_urlopen("http://example.com/")
        with self.assertRaises(ValueError):
            loopback_urlopen("https://127.0.0.1:8080/")

        class RedirHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://example.com/")
                self.end_headers()

            def log_message(self, *_args):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), RedirHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                loopback_urlopen(f"http://127.0.0.1:{srv.server_address[1]}/go", timeout=5)
            try:
                self.assertEqual(ctx.exception.code, 302)
            finally:
                ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=5)

    def test_managed_server_errors_and_strip_env(self):
        with self.assertRaises(ValueError):
            with resolve_server_ctx({}, spec_dir=None, url="ftp://127.0.0.1/", static_dir=None):
                pass

        # Early exit surfaces error & cleans scratch dir
        with self.assertRaises(RuntimeError) as ctx:
            with managed_server({"command": [sys.executable, "-c", "import sys; print('boom'); sys.exit(7)"], "ready_timeout_s": 5}):
                pass
        self.assertIn("exited early", str(ctx.exception))

        # Ready timeout surfaces error
        with self.assertRaises(TimeoutError):
            with managed_server({"command": [sys.executable, "-c", "import time; time.sleep(5)"], "ready_timeout_s": 0.4}):
                pass

        # strip_env omits secret key from child server process
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / "env_dump.json"
            srv_script = root / "srv.py"
            srv_script.write_text(
                "import argparse, json, os, pathlib, time\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--ready-file', required=True)\n"
                "p.add_argument('--stop-file', required=True)\n"
                "a = p.parse_args()\n"
                f"pathlib.Path({json.dumps(str(env_file))}).write_text(json.dumps({{'has_secret': 'PERCEPT_TEST_SECRET' in os.environ}}))\n"
                "pathlib.Path(a.ready_file).write_text(json.dumps({'url': 'http://127.0.0.1:0'}))\n"
                "while not pathlib.Path(a.stop_file).exists(): time.sleep(0.05)\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"PERCEPT_TEST_SECRET": "shh"}):
                with managed_server(
                    {"command": [sys.executable, str(srv_script), "--ready-file", "{ready_file}", "--stop-file", "{stop_file}"]},
                    strip_env=("PERCEPT_TEST_SECRET",),
                ):
                    pass
            self.assertFalse(json.loads(env_file.read_text(encoding="utf-8"))["has_secret"])


class SharedCdpRuntimeTests(unittest.TestCase):
    def test_cdp_runtime_helpers(self):
        node = find_node_exe(min_major=22)
        script = f"""
import assert from 'node:assert/strict';
import {{ mkdtempSync, readFileSync, rmSync }} from 'node:fs';
import {{ tmpdir }} from 'node:os';
import {{ join }} from 'node:path';
import {{
  atomicWriteJsonSync,
  CdpClient,
  findBrowser,
  isSameOrigin,
  keyDefFor,
  toWellFormedStr,
  waitForCondition,
}} from {json.dumps(CDP_RUNTIME.as_uri())};

// keyDefFor: space, modifiers+space, '+', invalid '++', shifted digits, unknown symbol vk=0
assert.equal(keyDefFor(' ').valid, true);
assert.equal(keyDefFor(' ').key, ' ');
assert.equal(keyDefFor('Shift+ ').valid, true);
assert.equal(keyDefFor('Shift+ ').modifiers, 8);
assert.equal(keyDefFor('+').key, '+');
assert.equal(keyDefFor('Ctrl++').key, '+');
assert.equal(keyDefFor('Ctrl++').modifiers, 2);
assert.equal(keyDefFor('++').valid, false);
assert.equal(keyDefFor('+++').valid, false);
assert.equal(keyDefFor('Ctrl+++').valid, false);
assert.equal(keyDefFor('!').code, 'Digit1');
assert.equal(keyDefFor('!').windowsVirtualKeyCode, 49);
assert.equal(keyDefFor(')').code, 'Digit0');
assert.equal(keyDefFor(')').windowsVirtualKeyCode, 48);
assert.equal(keyDefFor('€').windowsVirtualKeyCode, 0);

// isSameOrigin rejects opaque 'null' origins
assert.equal(isSameOrigin('http://127.0.0.1:1234/a', 'http://127.0.0.1:1234'), true);
assert.equal(isSameOrigin('file:///a/b', 'null'), false);
assert.equal(isSameOrigin('data:text/html,hi', 'null'), false);

// toWellFormedStr replaces lone surrogate
assert.equal(toWellFormedStr('ab\\ud83d', 3), 'ab\\ufffd');

// findBrowser fails fast on invalid explicit path & directory
assert.throws(() => findBrowser('/definitely/missing/percept-browser-xyz'), /missing|not executable/i);
const tmpDir = mkdtempSync(join(tmpdir(), 'percept-shared-test-'));
try {{
  assert.throws(() => findBrowser(tmpDir), /missing|not executable/i);
  const jf = join(tmpDir, 'data.json');
  atomicWriteJsonSync(jf, {{ ok: true }});
  assert.deepEqual(JSON.parse(readFileSync(jf, 'utf8')), {{ ok: true }});
}} finally {{
  rmSync(tmpDir, {{ recursive: true, force: true }});
}}

// waitForCondition rejects empty / invalid specs immediately without polling
const fakeCdp = {{ closed: false, send: async () => ({{ result: {{ value: true }} }}) }};
await assert.rejects(() => waitForCondition(fakeCdp, 's', '', 5000), /Empty/i);
await assert.rejects(() => waitForCondition(fakeCdp, 's', {{}}, 5000), /Invalid/i);
await assert.rejects(() => waitForCondition(fakeCdp, 's', {{ selector: '#a', state: 'detached' }}, 5000), /Invalid/i);

// waitForCondition fails fast on SyntaxError / DOMException
const errCdp = {{
  closed: false,
  send: async method => method === 'Page.getFrameTree'
    ? {{ frameTree: {{ frame: {{ id: 'f1' }} }} }}
    : method === 'Page.createIsolatedWorld'
      ? {{ executionContextId: 1 }}
      : {{ exceptionDetails: {{ exception: {{ description: 'DOMException: is not a valid selector' }} }} }},
}};
await assert.rejects(() => waitForCondition(errCdp, 's', '[[[bad', 5000), /not a valid selector/i);

// CdpClient clears listeners/handlers on close
const badClient = new CdpClient('ws://127.0.0.1:1/nonexistent');
badClient.on('Foo.bar', () => {{}});
badClient.onClose(() => {{}});
badClient.close();
assert.equal(badClient.listeners.size, 0);
assert.equal(badClient.closeHandlers.length, 0);

console.log('OK');
"""
        proc = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
