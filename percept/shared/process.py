"""Shared zero-dependency process, server, HTTP, and spec validation utilities."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import contextmanager, nullcontext
from email.utils import formatdate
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
import urllib.error
import urllib.parse
import urllib.request
import uuid

REPO_ROOT = Path(__file__).resolve().parents[2]

_NODE_VERSION_CACHE: dict[str, tuple[int, ...]] = {}
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(10)}
    | {f"LPT{i}" for i in range(10)}
)
_CMD_META_RE = re.compile(r"[&|%<>^!\r\n]")
_STRESS_SETUP_OPS = frozenset({"wait", "wait_for", "eval", "click", "tap", "fill", "press"})
_EXPLORE_SETUP_OPS = frozenset({"wait", "wait_for", "eval", "click", "tap", "fill", "press"})
_VALID_DEVICES = frozenset({"desktop", "mobile"})
_VALID_REDUCED_MOTION = frozenset({"reduce", "no-preference"})
_VALID_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        raise urllib.error.HTTPError(req.full_url, code, f"Refusing redirect to {newurl}", headers, fp)


_LOOPBACK_OPENER = urllib.request.OpenerDirector()
_LOOPBACK_OPENER.add_handler(urllib.request.ProxyHandler({}))
_LOOPBACK_OPENER.add_handler(urllib.request.HTTPHandler())
_LOOPBACK_OPENER.add_handler(_NoRedirectHandler())
_LOOPBACK_OPENER.add_handler(urllib.request.HTTPErrorProcessor())
_LOOPBACK_OPENER.add_handler(urllib.request.HTTPDefaultErrorHandler())


def install_sigterm_handler() -> None:
    """Convert POSIX SIGTERM into SystemExit(143) so context managers and finally blocks run."""
    if not hasattr(signal, "SIGTERM"):
        return

    def _on_sigterm(_signum: int, _frame: Any) -> None:
        raise SystemExit(143)

    try:
        signal.signal(signal.SIGTERM, _on_sigterm)
    except (ValueError, OSError):
        # e.g. called from a non-main thread during embedded tests
        pass


def _validate_http_url(url: str, label: str = "URL") -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError(f"{label} must be a non-empty string")
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Invalid {label} (expected http:// or https:// URL): {url!r}")
    return url.strip()


def _validate_loopback_http_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in _VALID_LOOPBACK_HOSTS:
        raise ValueError(f"loopback_urlopen only allows http:// loopback URLs (got {url!r})")
    return url


def loopback_urlopen(req_or_url: str | urllib.request.Request, *, timeout: float = 30.0):
    """Open a local loopback HTTP request bypassing proxies, redirects, and non-HTTP schemes."""
    raw_url = req_or_url.full_url if isinstance(req_or_url, urllib.request.Request) else str(req_or_url)
    _validate_loopback_http_url(raw_url)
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
        raw = proc.stdout.strip()
        m = re.match(r"^[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-+].*)?$", raw)
        if not m:
            raise RuntimeError(f"Unable to parse Node.js version string: {raw!r}")
        parts = [int(g) for g in m.groups() if g is not None]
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
    if proc is None:
        return
    if proc.poll() is not None:
        # On POSIX, still reap any lingering members if proc was a process-group leader.
        if os.name != "nt":
            try:
                pgid = os.getpgid(proc.pid)
                if pgid == proc.pid:
                    os.killpg(pgid, signal.SIGKILL)
            except (OSError, ProcessLookupError, PermissionError):
                pass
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
                except subprocess.TimeoutExpired:
                    os.killpg(pgid, signal.SIGKILL)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                    return
                # Ensure no non-leader children survived SIGTERM.
                try:
                    os.killpg(pgid, signal.SIGKILL)
                except (OSError, ProcessLookupError, PermissionError):
                    pass
                return
        except (OSError, ProcessLookupError, PermissionError):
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
    """Atomically write JSON to path using a same-directory temp file + retried os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    try:
        tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        last_err: OSError | None = None
        for _ in range(5):
            try:
                os.replace(tmp_path, path)
                return
            except OSError as exc:
                last_err = exc
                time.sleep(0.05)
        if last_err is not None:
            raise last_err
    finally:
        tmp_path.unlink(missing_ok=True)


def read_log_tail(log_path: Path | None, limit: int = 2000) -> str:
    if limit <= 0 or not log_path or not log_path.exists():
        return ""
    try:
        max_bytes = max(limit * 4, 4096)
        with log_path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes), os.SEEK_SET)
            raw = fh.read()
        return raw.decode("utf-8", errors="replace")[-limit:]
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
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                time.sleep(0.05)
                continue
            if isinstance(payload, dict) and (require_key is None or payload.get(require_key)):
                return payload
        time.sleep(0.1)
    tail = read_log_tail(log_path)
    raise TimeoutError(f"{label} did not write {ready_file} within {timeout_s}s.\nLOG:\n{tail}")


def format_str(template: str, variables: dict[str, str]) -> str:
    """Single-pass placeholder expansion so values are never re-substituted."""
    return _PLACEHOLDER_RE.sub(lambda m: variables.get(m.group(1), m.group(0)), template)


def format_cmd(tokens: list[str], variables: dict[str, str]) -> list[str]:
    return [format_str(str(token), variables) for token in tokens]


def _is_windows_reserved_stem(segment: str) -> bool:
    stem = segment.split(".", 1)[0].upper()
    return stem in _WIN_RESERVED_NAMES


def _is_loopback_host_header(host_header: str | None) -> bool:
    if not host_header:
        return True
    h = host_header.strip().lower()
    if h.startswith("["):
        # IPv6 literal, e.g. [::1]:8080
        end = h.find("]")
        if end == -1:
            return False
        ip = h[1:end]
        return ip == "::1"
    hostname = h.split(":", 1)[0]
    return hostname in _VALID_LOOPBACK_HOSTS


def _make_static_handler(root_dir: Path, *, spa_fallback: bool = False):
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

        def _serve_verified_file(self, target: Path):
            try:
                f = target.open("rb")
            except (OSError, ValueError):
                self.send_error(404, "File not found")
                return None
            try:
                fs = os.fstat(f.fileno())
                ctype = self.guess_type(str(target))
                self.send_response(200)
                self.send_header("Content-type", ctype)
                self.send_header("Content-Length", str(fs.st_size))
                self.send_header("Last-Modified", formatdate(fs.st_mtime, usegmt=True))
                self.end_headers()
                return f
            except Exception:
                f.close()
                raise

        def send_head(self):
            if not _is_loopback_host_header(self.headers.get("Host")):
                self.send_error(403, "Forbidden Host header")
                return None

            raw_path = urllib.parse.urlsplit(self.path).path
            if "%00" in raw_path.lower():
                self.send_error(400, "Invalid path")
                return None
            decoded_path = urllib.parse.unquote(raw_path)
            if "\x00" in decoded_path:
                self.send_error(400, "Invalid path")
                return None

            # Reject Windows reserved device names in any segment across all platforms.
            for seg in re.split(r"[/\\]+", decoded_path):
                if seg and _is_windows_reserved_stem(seg):
                    self.send_error(403, "Forbidden path")
                    return None

            raw_translated = SimpleHTTPRequestHandler.translate_path(self, self.path)
            had_trailing_slash = raw_translated.endswith(("/", os.sep))

            try:
                resolved = Path(raw_translated).resolve(strict=False)
            except ValueError:
                self.send_error(400, "Invalid path")
                return None
            except (OSError, RuntimeError):
                self.send_error(403, "Forbidden path")
                return None

            if not resolved.is_relative_to(root_resolved):
                self.send_error(403, "Forbidden")
                return None

            try:
                is_dir = resolved.is_dir()
                is_file = resolved.is_file()
            except OSError:
                self.send_error(403, "Forbidden")
                return None

            if is_dir:
                parts = urllib.parse.urlsplit(self.path)
                if not parts.path.endswith("/"):
                    self.send_response(301)
                    new_parts = (parts[0], parts[1], parts[2] + "/", parts[3], parts[4])
                    self.send_header("Location", urllib.parse.urlunsplit(new_parts))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                for index_name in ("index.html", "index.htm"):
                    cand_raw = resolved / index_name
                    try:
                        cand_resolved = cand_raw.resolve(strict=False)
                    except (OSError, RuntimeError, ValueError):
                        self.send_error(403, "Forbidden")
                        return None
                    if not cand_resolved.is_relative_to(root_resolved):
                        self.send_error(403, "Forbidden")
                        return None
                    if cand_resolved.is_file():
                        return self._serve_verified_file(cand_resolved)
                return self.list_directory(resolved)

            if is_file:
                if had_trailing_slash:
                    self.send_error(404, "File not found")
                    return None
                return self._serve_verified_file(resolved)

            # Optional SPA history fallback for extensionless non-API routes.
            if (
                spa_fallback
                and self.command in ("GET", "HEAD")
                and not decoded_path.startswith("/api/")
                and not Path(decoded_path).suffix
            ):
                try:
                    spa_index = (root_resolved / "index.html").resolve(strict=False)
                    if spa_index.is_relative_to(root_resolved) and spa_index.is_file():
                        return self._serve_verified_file(spa_index)
                except (OSError, RuntimeError, ValueError):
                    pass

            self.send_error(404, "File not found")
            return None

    return partial(_SafeStaticHandler, directory=str(root_resolved))


@contextmanager
def serve_static(directory: Path, *, spa_fallback: bool = False):
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(f"--static-dir is not a directory: {root}")
    handler = _make_static_handler(root, spa_fallback=spa_fallback)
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
def managed_server(
    server_cfg: dict[str, Any],
    *,
    base_dir: Path | None = None,
    strip_env: Iterable[str] = (),
):
    _validate_server_block({"server": server_cfg})
    if server_cfg is None or not isinstance(server_cfg, dict):
        raise ValueError("spec.server must define a non-empty 'command' list")

    env = os.environ.copy()
    for secret_key in strip_env:
        if secret_key:
            env.pop(secret_key, None)
    env.setdefault("PYTHONUTF8", "1")
    for k, v in (server_cfg.get("env") or {}).items():
        env[str(k)] = str(v)

    timeout_raw = server_cfg.get("ready_timeout_s")
    timeout_s = float(timeout_raw) if timeout_raw is not None else 30.0
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("Spec 'server.ready_timeout_s' must be a positive number")

    scratch = Path(tempfile.mkdtemp(prefix="percept-srv-"))
    log_handle = None
    proc: subprocess.Popen[Any] | None = None
    try:
        ready_file = scratch / "ready.json"
        stop_file = scratch / "stop"
        log_path = scratch / "server.log"

        variables = {
            "python": sys.executable,
            "repo_root": str(REPO_ROOT),
            "ready_file": str(ready_file),
            "stop_file": str(stop_file),
            "scratch": str(scratch),
            "spec_dir": str(base_dir or REPO_ROOT),
        }
        cmd = format_cmd(list(server_cfg["command"]), variables)
        if os.name == "nt" and cmd:
            exe = cmd[0]
            if not os.sep in exe and "/" not in exe and not Path(exe).exists():
                resolved_exe = shutil.which(exe, path=env.get("PATH"))
                if resolved_exe:
                    cmd[0] = resolved_exe
            if cmd[0].lower().endswith((".cmd", ".bat")):
                for arg in cmd[1:]:
                    if _CMD_META_RE.search(arg):
                        raise ValueError(
                            f"Refusing unsafe cmd.exe metacharacter in argument {arg!r} for batch script {cmd[0]!r}"
                        )
        cwd_raw = server_cfg.get("cwd")
        cwd_path = Path(format_str(str(cwd_raw), variables)) if cwd_raw else REPO_ROOT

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
        yield _validate_http_url(str(payload["url"]), "managed server URL")
    finally:
        try:
            if proc is not None and proc.poll() is None:
                try:
                    (scratch / "stop").write_text("stop\n", encoding="utf-8")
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
    spa_fallback: bool = False,
    strip_env: Iterable[str] = (),
):
    if url and static_dir:
        raise ValueError("Supply either --url or --static-dir, not both")
    if url:
        return nullcontext(_validate_http_url(url, "--url"))
    if static_dir:
        use_spa = bool(spa_fallback or spec.get("spa_fallback"))
        return serve_static(Path(static_dir), spa_fallback=use_spa)
    if spec.get("server"):
        return managed_server(spec["server"], base_dir=spec_dir, strip_env=strip_env)
    raise ValueError("Supply --url, --static-dir, or define 'server' in the spec")


def _is_finite_pos(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val) and val > 0


def _is_pos_int(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, int) and val >= 1


def validate_safe_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    if (
        not _SAFE_ID_RE.fullmatch(value)
        or ".." in value
        or value.endswith(".")
        or _is_windows_reserved_stem(value)
    ):
        raise ValueError(
            f"Invalid {label} {value!r}: use letters, digits, '.', '_', or '-' "
            "(no path separators, '..', trailing '.', or reserved device names)"
        )
    return value


def _validate_server_block(spec: dict[str, Any]) -> None:
    if "server" not in spec or spec["server"] is None:
        return
    srv = spec["server"]
    if not isinstance(srv, dict):
        raise ValueError("Spec 'server' must be an object")
    cmd = srv.get("command")
    if not isinstance(cmd, list) or not cmd or not all(isinstance(t, str) and t for t in cmd):
        raise ValueError("Spec 'server.command' must be a non-empty list of non-empty strings")
    if "ready_timeout_s" in srv and srv["ready_timeout_s"] is not None and not _is_finite_pos(srv["ready_timeout_s"]):
        raise ValueError("Spec 'server.ready_timeout_s' must be a positive number")
    if "cwd" in srv and srv["cwd"] is not None and not isinstance(srv["cwd"], str):
        raise ValueError("Spec 'server.cwd' must be a string")
    if "env" in srv and srv["env"] is not None:
        env = srv["env"]
        if not isinstance(env, dict):
            raise ValueError("Spec 'server.env' must be an object")
        for k, v in env.items():
            if not isinstance(k, str) or not isinstance(v, (str, int, float, bool)):
                raise ValueError(f"Spec 'server.env[{k!r}]' must map string keys to scalar values")


def _validate_track_origins(val: Any, label: str) -> None:
    if val is None:
        return
    if not isinstance(val, list):
        raise ValueError(f"{label} must be a list of http(s) URLs")
    for idx, item in enumerate(val):
        _validate_http_url(item, f"{label}[{idx}]")


def _validate_api_prefixes(val: Any, label: str) -> None:
    if val is None:
        return
    if not isinstance(val, list) or not all(isinstance(p, str) and p.strip() for p in val):
        raise ValueError(f"{label} must be a list of non-empty strings")


def _validate_pre_nav_hooks(obj: dict[str, Any], label: str) -> None:
    if "extra_headers" in obj and obj["extra_headers"] is not None:
        eh = obj["extra_headers"]
        if not isinstance(eh, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in eh.items()):
            raise ValueError(f"{label} 'extra_headers' must be an object mapping strings to strings")
    if "cookies" in obj and obj["cookies"] is not None:
        cookies = obj["cookies"]
        if not isinstance(cookies, list) or not all(isinstance(c, dict) for c in cookies):
            raise ValueError(f"{label} 'cookies' must be a list of cookie objects")
    if "local_storage" in obj and obj["local_storage"] is not None:
        ls = obj["local_storage"]
        if not isinstance(ls, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in ls.items()):
            raise ValueError(f"{label} 'local_storage' must be an object mapping strings to strings")
    if "init_js" in obj and obj["init_js"] is not None:
        if not isinstance(obj["init_js"], str):
            raise ValueError(f"{label} 'init_js' must be a string")


def _validate_condition_spec(val: Any, label: str) -> None:
    if isinstance(val, str):
        if not val.strip() or (val.strip().startswith("js:") and not val.strip()[3:].strip()):
            raise ValueError(f"{label} must be a non-empty selector or 'js:<expr>' string")
        return
    if isinstance(val, dict):
        sel = val.get("selector")
        if not isinstance(sel, str) or not sel.strip():
            raise ValueError(f"{label}.selector must be a non-empty string")
        state = val.get("state")
        if state is not None and state not in ("visible", "hidden"):
            raise ValueError(f"{label}.state must be 'visible' or 'hidden'")
        return
    raise ValueError(f"{label} must be a selector string, 'js:<expr>', or {{selector, state}} object")


def _validate_setup_steps(steps: Any, allowed_ops: frozenset[str], label: str, *, allow_device: bool) -> None:
    if steps is None:
        return
    if not isinstance(steps, list):
        raise ValueError(f"{label} 'setup' must be a list")
    for si, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"{label} setup[{si}] must be an object")
        op = step.get("op")
        if not isinstance(op, str) or op not in allowed_ops:
            raise ValueError(f"{label} setup[{si}].op must be one of {sorted(allowed_ops)}")
        if "device" in step and step["device"] is not None:
            if not allow_device:
                raise ValueError(f"{label} setup[{si}].device is not supported in explore specs")
            if not isinstance(step["device"], str) or step["device"] not in _VALID_DEVICES:
                raise ValueError(f"{label} setup[{si}].device must be 'desktop' or 'mobile'")
        if op == "wait":
            if "ms" in step and step["ms"] is not None and not _is_finite_pos(step["ms"]):
                raise ValueError(f"{label} setup[{si}].ms must be a positive finite number")
        elif op == "wait_for":
            cond = step.get("value") if step.get("value") is not None else step.get("selector")
            _validate_condition_spec(cond, f"{label} setup[{si}] wait_for")
            if "timeout_ms" in step and step["timeout_ms"] is not None and not _is_finite_pos(step["timeout_ms"]):
                raise ValueError(f"{label} setup[{si}].timeout_ms must be a positive finite number")
        elif op == "eval":
            if not isinstance(step.get("value"), str) or not step["value"].strip():
                raise ValueError(f"{label} setup[{si}].value must be a non-empty JS string")
        elif op in ("click", "tap"):
            if not isinstance(step.get("selector"), str) or not step["selector"].strip():
                raise ValueError(f"{label} setup[{si}].selector must be a non-empty CSS selector")
        elif op == "fill":
            if not isinstance(step.get("selector"), str) or not step["selector"].strip():
                raise ValueError(f"{label} setup[{si}].selector must be a non-empty CSS selector")
            if not isinstance(step.get("value"), str):
                raise ValueError(f"{label} setup[{si}].value must be a string")
        elif op == "press":
            if not isinstance(step.get("value"), str) or not step["value"]:
                raise ValueError(f"{label} setup[{si}].value must be a non-empty key chord string")


def validate_stress_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("Stress spec root must be a JSON object")
    schema = spec.get("schema")
    if schema is not None and schema != "percept.stress.spec.v1":
        raise ValueError(f"Unsupported stress spec schema: {schema!r} (expected 'percept.stress.spec.v1')")
    if "non_scaling_text_severity" in spec and spec["non_scaling_text_severity"] not in ("fail", "warn"):
        raise ValueError("Spec 'non_scaling_text_severity' must be 'fail' or 'warn'")
    if "spa_fallback" in spec and not isinstance(spec["spa_fallback"], bool):
        raise ValueError("Spec 'spa_fallback' must be a boolean")
    _validate_server_block(spec)
    _validate_track_origins(spec.get("track_origins"), "Spec 'track_origins'")
    _validate_pre_nav_hooks(spec, "Spec")

    profiles = spec.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("Spec must define a non-empty 'profiles' list")
    seen_profiles: set[str] = set()
    seen_profiles_cf: set[str] = set()
    for idx, p in enumerate(profiles):
        if not isinstance(p, dict):
            raise ValueError(f"profiles[{idx}] must be an object")
        pid = validate_safe_id(p.get("id"), f"profiles[{idx}].id")
        if pid.casefold() in seen_profiles_cf:
            raise ValueError(f"Duplicate profile id (case-insensitive): {pid!r}")
        seen_profiles.add(pid)
        seen_profiles_cf.add(pid.casefold())
        for dim in ("width", "height"):
            if not _is_finite_pos(p.get(dim)):
                raise ValueError(f"Profile {pid!r} requires positive numeric '{dim}'")
        for opt in ("zoom", "dpr", "root_font_scale"):
            if opt in p and p[opt] is not None and not _is_finite_pos(p[opt]):
                raise ValueError(f"Profile {pid!r} field '{opt}' must be a positive finite number")
        zoom = float(p.get("zoom")) if p.get("zoom") is not None else 1.0
        if round(float(p["width"]) / zoom) < 1 or round(float(p["height"]) / zoom) < 1:
            raise ValueError(f"Profile {pid!r} width/height divided by zoom must be >= 1px")
        if "reduced_motion" in p and p["reduced_motion"] is not None:
            rm = p["reduced_motion"]
            if not isinstance(rm, bool) and rm not in _VALID_REDUCED_MOTION:
                raise ValueError(
                    f"Profile {pid!r} field 'reduced_motion' must be 'reduce', 'no-preference', or a boolean"
                )

    scenarios = spec.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("Spec must define a non-empty 'scenarios' list")
    seen_scenarios_cf: set[str] = set()
    for idx, s in enumerate(scenarios):
        if not isinstance(s, dict):
            raise ValueError(f"scenarios[{idx}] must be an object")
        sid = validate_safe_id(s.get("id"), f"scenarios[{idx}].id")
        if sid.casefold() in seen_scenarios_cf:
            raise ValueError(f"Duplicate scenario id (case-insensitive): {sid!r}")
        seen_scenarios_cf.add(sid.casefold())
        if "devices" in s and s["devices"] is not None:
            devs = s["devices"]
            if not isinstance(devs, list) or not devs or not all(isinstance(d, str) and d in _VALID_DEVICES for d in devs):
                raise ValueError(f"Scenario {sid!r} 'devices' must be a non-empty list in {sorted(_VALID_DEVICES)}")
        if "profiles" in s and s["profiles"] is not None:
            profs = s["profiles"]
            if not isinstance(profs, list) or not profs or not all(isinstance(pid, str) for pid in profs):
                raise ValueError(f"Scenario {sid!r} 'profiles' must be a non-empty list of profile IDs")
            unknown = [pid for pid in profs if pid not in seen_profiles]
            if unknown:
                raise ValueError(f"Scenario {sid!r} references unknown profiles: {unknown}")
        if "ready" in s and s["ready"] is not None:
            _validate_condition_spec(s["ready"], f"Scenario {sid!r} 'ready'")
        _validate_track_origins(s.get("track_origins"), f"Scenario {sid!r} 'track_origins'")
        _validate_pre_nav_hooks(s, f"Scenario {sid!r}")
        _validate_setup_steps(s.get("setup"), _STRESS_SETUP_OPS, f"Scenario {sid!r}", allow_device=True)

    return spec


def validate_explore_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("Explore spec root must be a JSON object")
    schema = spec.get("schema")
    if schema is not None and schema != "percept.explore.spec.v1":
        raise ValueError(f"Unsupported explore spec schema: {schema!r} (expected 'percept.explore.spec.v1')")
    if "spa_fallback" in spec and not isinstance(spec["spa_fallback"], bool):
        raise ValueError("Spec 'spa_fallback' must be a boolean")
    _validate_server_block(spec)
    _validate_track_origins(spec.get("track_origins"), "Spec 'track_origins'")
    _validate_api_prefixes(spec.get("api_prefixes"), "Spec 'api_prefixes'")
    _validate_pre_nav_hooks(spec, "Spec")

    if "max_steps" in spec and spec["max_steps"] is not None:
        if not _is_pos_int(spec["max_steps"]):
            raise ValueError("Spec 'max_steps' must be an integer >= 1")

    def _check_viewport(vp: Any, label: str) -> None:
        if vp is None:
            return
        if not isinstance(vp, dict):
            raise ValueError(f"{label} must be an object")
        for dim in ("width", "height"):
            if dim in vp and not _is_pos_int(vp[dim]):
                raise ValueError(f"{label}.{dim} must be a positive integer")

    _check_viewport(spec.get("viewport"), "Spec 'viewport'")

    tasks = spec.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Explore spec must define a non-empty 'tasks' list")
    seen_tasks_cf: set[str] = set()
    for idx, t in enumerate(tasks):
        if not isinstance(t, dict):
            raise ValueError(f"tasks[{idx}] must be an object")
        tid = validate_safe_id(t.get("id"), f"tasks[{idx}].id")
        if tid.casefold() in seen_tasks_cf:
            raise ValueError(f"Duplicate task id (case-insensitive): {tid!r}")
        seen_tasks_cf.add(tid.casefold())
        if not isinstance(t.get("goal"), str) or not t["goal"].strip():
            raise ValueError(f"Task {tid!r} must define a non-empty string 'goal'")
        if "max_steps" in t and t["max_steps"] is not None:
            if not _is_pos_int(t["max_steps"]):
                raise ValueError(f"Task {tid!r} 'max_steps' must be an integer >= 1")
        _check_viewport(t.get("viewport"), f"Task {tid!r} 'viewport'")
        if "ready" in t and t["ready"] is not None:
            _validate_condition_spec(t["ready"], f"Task {tid!r} 'ready'")
        _validate_track_origins(t.get("track_origins"), f"Task {tid!r} 'track_origins'")
        _validate_api_prefixes(t.get("api_prefixes"), f"Task {tid!r} 'api_prefixes'")
        _validate_pre_nav_hooks(t, f"Task {tid!r}")
        _validate_setup_steps(t.get("setup"), _EXPLORE_SETUP_OPS, f"Task {tid!r}", allow_device=False)

    return spec
