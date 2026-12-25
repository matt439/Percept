"""Shared zero-dependency process, server, HTTP, and spec validation utilities."""

from __future__ import annotations

from contextlib import contextmanager, nullcontext
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[2]

_NODE_VERSION_CACHE: dict[str, tuple[int, ...]] = {}
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STRESS_SETUP_OPS = frozenset({"wait", "wait_for", "eval", "click", "tap", "fill", "press"})
_EXPLORE_SETUP_OPS = frozenset({"wait", "wait_for", "eval"})
_VALID_DEVICES = frozenset({"desktop", "mobile"})

_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def loopback_urlopen(req_or_url: str | urllib.request.Request, *, timeout: float = 30.0):
    """Open a local 127.0.0.1 HTTP request bypassing any system HTTP_PROXY settings."""
    return _LOOPBACK_OPENER.open(req_or_url, timeout=timeout)


def find_node_exe(min_major: int = 22) -> str:
    """Locate node on PATH and verify major version >= min_major."""
    node = shutil.which("node")
    if not node:
        raise RuntimeError(f"Node.js (v{min_major}+) is required on PATH")
    ver = _NODE_VERSION_CACHE.get(node)
    if ver is None:
        kwargs: dict[str, Any] = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.run(
                [node, "-v"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                **kwargs,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"Failed to query Node.js version from {node}: {exc}") from exc
        if proc.returncode != 0:
            raise RuntimeError(f"Node.js version check failed ({proc.returncode}): {proc.stderr.strip()}")
        raw = proc.stdout.strip().lstrip("vV")
        parts = []
        for token in raw.split(".")[:3]:
            m = re.match(r"^(\d+)", token)
            if m:
                parts.append(int(m.group(1)))
        if not parts:
            raise RuntimeError(f"Unable to parse Node.js version string: {proc.stdout.strip()!r}")
        ver = tuple(parts)
        _NODE_VERSION_CACHE[node] = ver
    if ver[0] < min_major:
        ver_str = ".".join(str(x) for x in ver)
        raise RuntimeError(f"Node.js v{min_major}+ is required (found v{ver_str} at {node})")
    return node


def popen_platform_kwargs(*, new_session: bool = False) -> dict[str, Any]:
    """Return platform-specific Popen kwargs for clean windowless/process-group execution."""
    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    elif new_session:
        kwargs["start_new_session"] = True
    return kwargs


def terminate_proc(proc: subprocess.Popen[Any] | None) -> None:
    """Terminate a child process and its full process tree on Windows and POSIX."""
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=10,
                check=False,
            )
            proc.wait(timeout=5)
            return
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            pgid = os.getpgid(proc.pid)
            if pgid == proc.pid:
                os.killpg(pgid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                    return
                except subprocess.TimeoutExpired:
                    os.killpg(pgid, signal.SIGKILL)
                    proc.wait(timeout=5)
                    return
        except (OSError, ProcessLookupError, subprocess.TimeoutExpired):
            pass
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
    except OSError:
        pass


def atomic_write_json(path: Path, data: Any) -> None:
    """Atomically write JSON to path using a same-directory temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{os.getpid()}.{time.monotonic_ns()}.tmp"
    try:
        tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def read_log_tail(log_path: Path | None, limit: int = 2000) -> str:
    if not log_path or not log_path.exists():
        return ""
    try:
        return log_path.read_text(encoding="utf-8", errors="replace")[-limit:]
    except OSError:
        return ""


def wait_ready_file(
    ready_file: Path,
    proc: subprocess.Popen[Any],
    log_path: Path | None,
    *,
    timeout_s: float = 35.0,
    label: str = "process",
    require_key: str | None = None,
) -> dict[str, Any]:
    """Poll for a JSON ready file, retrying partial writes and surfacing early exits."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            tail = read_log_tail(log_path)
            raise RuntimeError(f"{label} exited early (code {proc.returncode}).\nLOG:\n{tail}")
        if ready_file.exists():
            try:
                payload = json.loads(ready_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                time.sleep(0.05)
                continue
            if isinstance(payload, dict) and (require_key is None or payload.get(require_key)):
                return payload
        time.sleep(0.1)
    tail = read_log_tail(log_path)
    raise TimeoutError(f"{label} did not write {ready_file} within {timeout_s}s.\nLOG:\n{tail}")


def format_str(template: str, variables: dict[str, str]) -> str:
    val = template
    for k, v in variables.items():
        val = val.replace("{" + k + "}", v)
    return val


def format_cmd(tokens: list[str], variables: dict[str, str]) -> list[str]:
    return [format_str(str(token), variables) for token in tokens]


def _make_static_handler(root_dir: Path):
    root_resolved = root_dir.resolve(strict=True)

    class _SafeStaticHandler(SimpleHTTPRequestHandler):
        extensions_map = {
            **SimpleHTTPRequestHandler.extensions_map,
            ".js": "text/javascript; charset=utf-8",
            ".mjs": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".html": "text/html; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".svg": "image/svg+xml",
            ".woff2": "font/woff2",
            ".wasm": "application/wasm",
        }

        def log_message(self, format: str, *args: Any) -> None:
            pass

        def list_directory(self, path: str | os.PathLike[str]):
            self.send_error(403, "Directory listing disabled")
            return None

        def translate_path(self, path: str) -> str:
            translated = Path(super().translate_path(path))
            try:
                resolved = translated.resolve(strict=False)
                if not resolved.is_relative_to(root_resolved):
                    return str(root_resolved / "__percept_forbidden_outside_root__")
            except OSError:
                return str(root_resolved / "__percept_forbidden_outside_root__")
            return str(resolved)

    return partial(_SafeStaticHandler, directory=str(root_resolved))


@contextmanager
def serve_static(directory: Path):
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(f"--static-dir is not a directory: {root}")
    handler = _make_static_handler(root)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@contextmanager
def managed_server(server_cfg: dict[str, Any], *, base_dir: Path | None = None):
    if not isinstance(server_cfg, dict) or not isinstance(server_cfg.get("command"), list) or not server_cfg["command"]:
        raise ValueError("spec.server must define a non-empty 'command' list")

    scratch = Path(tempfile.mkdtemp(prefix="percept-stress-srv-"))
    ready_file = scratch / "ready.json"
    stop_file = scratch / "stop"
    log_path = scratch / "server.log"
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    for k, v in (server_cfg.get("env") or {}).items():
        env[str(k)] = str(v)

    variables = {
        "python": sys.executable,
        "repo_root": str(REPO_ROOT),
        "ready_file": str(ready_file),
        "stop_file": str(stop_file),
        "scratch": str(scratch),
        "spec_dir": str(base_dir or REPO_ROOT),
    }
    cmd = format_cmd(list(server_cfg["command"]), variables)
    cwd_raw = server_cfg.get("cwd")
    cwd_path = Path(format_str(str(cwd_raw), variables)) if cwd_raw else REPO_ROOT
    timeout_s = float(server_cfg.get("ready_timeout_s", 30))

    log_handle = None
    proc: subprocess.Popen[Any] | None = None
    try:
        log_handle = log_path.open("wb")
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd_path),
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_platform_kwargs(new_session=True),
        )
        payload = wait_ready_file(
            ready_file,
            proc,
            log_path,
            timeout_s=timeout_s,
            label="Managed server",
            require_key="url",
        )
        yield str(payload["url"])
    finally:
        try:
            if proc is not None and proc.poll() is None:
                try:
                    stop_file.write_text("stop\n", encoding="utf-8")
                    proc.wait(timeout=6)
                except BaseException:
                    pass
        finally:
            terminate_proc(proc)
            if log_handle is not None:
                try:
                    log_handle.close()
                except OSError:
                    pass
            removed = False
            for _ in range(8):
                try:
                    shutil.rmtree(scratch)
                    removed = True
                    break
                except OSError:
                    time.sleep(0.15)
            if not removed and scratch.exists():
                print(f"Warning: could not remove temporary server directory {scratch}", file=sys.stderr)


def resolve_server_ctx(
    spec: dict[str, Any],
    *,
    spec_dir: Path | None,
    url: str | None,
    static_dir: str | Path | None,
):
    if url and static_dir:
        raise ValueError("Supply either --url or --static-dir, not both")
    if url:
        return nullcontext(url)
    if static_dir:
        return serve_static(Path(static_dir))
    if spec.get("server"):
        return managed_server(spec["server"], base_dir=spec_dir)
    raise ValueError("Supply --url, --static-dir, or define 'server' in the spec")


def _is_finite_pos(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val) and val > 0


def validate_safe_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    if not _SAFE_ID_RE.match(value) or ".." in value:
        raise ValueError(
            f"Invalid {label} {value!r}: use letters, digits, '.', '_', or '-' (no path separators or '..')"
        )
    return value


def _validate_server_block(spec: dict[str, Any]) -> None:
    if "server" not in spec or spec["server"] is None:
        return
    srv = spec["server"]
    if not isinstance(srv, dict):
        raise ValueError("Spec 'server' must be an object")
    cmd = srv.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(t, str) for t in cmd):
        raise ValueError("Spec 'server.command' must be a non-empty list of strings")
    if "ready_timeout_s" in srv and not _is_finite_pos(srv["ready_timeout_s"]):
        raise ValueError("Spec 'server.ready_timeout_s' must be a positive number")


def validate_stress_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("Stress spec root must be a JSON object")
    schema = spec.get("schema")
    if schema is not None and schema != "percept.stress.spec.v1":
        raise ValueError(f"Unsupported stress spec schema: {schema!r} (expected 'percept.stress.spec.v1')")
    if "non_scaling_text_severity" in spec and spec["non_scaling_text_severity"] not in ("fail", "warn"):
        raise ValueError("Spec 'non_scaling_text_severity' must be 'fail' or 'warn'")
    _validate_server_block(spec)

    profiles = spec.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("Spec must define a non-empty 'profiles' list")
    seen_profiles: set[str] = set()
    for idx, p in enumerate(profiles):
        if not isinstance(p, dict):
            raise ValueError(f"profiles[{idx}] must be an object")
        pid = validate_safe_id(p.get("id"), f"profiles[{idx}].id")
        if pid in seen_profiles:
            raise ValueError(f"Duplicate profile id: {pid!r}")
        seen_profiles.add(pid)
        for dim in ("width", "height"):
            if not _is_finite_pos(p.get(dim)):
                raise ValueError(f"Profile {pid!r} requires positive numeric '{dim}'")
        for opt in ("zoom", "dpr", "root_font_scale"):
            if opt in p and p[opt] is not None and not _is_finite_pos(p[opt]):
                raise ValueError(f"Profile {pid!r} field '{opt}' must be a positive finite number")

    scenarios = spec.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("Spec must define a non-empty 'scenarios' list")
    seen_scenarios: set[str] = set()
    for idx, s in enumerate(scenarios):
        if not isinstance(s, dict):
            raise ValueError(f"scenarios[{idx}] must be an object")
        sid = validate_safe_id(s.get("id"), f"scenarios[{idx}].id")
        if sid in seen_scenarios:
            raise ValueError(f"Duplicate scenario id: {sid!r}")
        seen_scenarios.add(sid)
        if "devices" in s and s["devices"] is not None:
            if not isinstance(s["devices"], list) or not all(d in _VALID_DEVICES for d in s["devices"]):
                raise ValueError(f"Scenario {sid!r} 'devices' entries must be in {sorted(_VALID_DEVICES)}")
        if "profiles" in s and s["profiles"] is not None:
            if not isinstance(s["profiles"], list):
                raise ValueError(f"Scenario {sid!r} 'profiles' must be a list")
            unknown = [pid for pid in s["profiles"] if pid not in seen_profiles]
            if unknown:
                raise ValueError(f"Scenario {sid!r} references unknown profiles: {unknown}")
        for si, step in enumerate(s.get("setup") or []):
            if not isinstance(step, dict) or step.get("op") not in _STRESS_SETUP_OPS:
                raise ValueError(
                    f"Scenario {sid!r} setup[{si}].op must be one of {sorted(_STRESS_SETUP_OPS)}"
                )
            if "device" in step and step["device"] is not None and step["device"] not in _VALID_DEVICES:
                raise ValueError(f"Scenario {sid!r} setup[{si}].device must be 'desktop' or 'mobile'")

    return spec


def validate_explore_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("Explore spec root must be a JSON object")
    schema = spec.get("schema")
    if schema is not None and schema != "percept.explore.spec.v1":
        raise ValueError(f"Unsupported explore spec schema: {schema!r} (expected 'percept.explore.spec.v1')")
    _validate_server_block(spec)

    if "max_steps" in spec and spec["max_steps"] is not None:
        ms = spec["max_steps"]
        if isinstance(ms, bool) or not isinstance(ms, int) or ms < 1:
            raise ValueError("Spec 'max_steps' must be an integer >= 1")

    def _check_viewport(vp: Any, label: str) -> None:
        if vp is None:
            return
        if not isinstance(vp, dict):
            raise ValueError(f"{label} must be an object")
        for dim in ("width", "height"):
            if dim in vp and not _is_finite_pos(vp[dim]):
                raise ValueError(f"{label}.{dim} must be a positive finite number")

    _check_viewport(spec.get("viewport"), "Spec 'viewport'")

    tasks = spec.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Explore spec must define a non-empty 'tasks' list")
    seen_tasks: set[str] = set()
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict):
            raise ValueError(f"tasks[{idx}] must be an object")
        tid = validate_safe_id(t.get("id"), f"tasks[{idx}].id")
        if tid in seen_tasks:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen_tasks.add(tid)
        if not isinstance(t.get("goal"), str) or not t["goal"].strip():
            raise ValueError(f"Task {tid!r} must define a non-empty string 'goal'")
        if "max_steps" in t and t["max_steps"] is not None:
            ms = t["max_steps"]
            if isinstance(ms, bool) or not isinstance(ms, int) or ms < 1:
                raise ValueError(f"Task {tid!r} 'max_steps' must be an integer >= 1")
        _check_viewport(t.get("viewport"), f"Task {tid!r} 'viewport'")
        for si, step in enumerate(t.get("setup") or []):
            if not isinstance(step, dict) or step.get("op") not in _EXPLORE_SETUP_OPS:
                raise ValueError(
                    f"Task {tid!r} setup[{si}].op must be one of {sorted(_EXPLORE_SETUP_OPS)}"
                )

    return spec
