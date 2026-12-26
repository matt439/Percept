"""Disposable launcher for AuraDream's fake server (current working tree, no archive)."""

from __future__ import annotations

import argparse
from collections.abc import Callable
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from percept.shared.process import (  # noqa: E402
    atomic_write_json,
    loopback_urlopen,
    popen_platform_kwargs,
    read_log_tail,
    terminate_proc,
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(
    url: str,
    proc: subprocess.Popen,
    log_path: Path,
    timeout_s: float = 30.0,
    should_stop: Callable[[], bool] | None = None,
) -> bool:
    """Poll url until HTTP 200..299 responds. Returns False if stopped cleanly before ready."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if should_stop is not None and should_stop():
            return False
        if proc.poll() is not None:
            tail = read_log_tail(log_path, limit=2000)
            raise RuntimeError(f"AuraDream fake_server exited early with code {proc.returncode}.\nLOG:\n{tail}")
        try:
            with loopback_urlopen(url, timeout=1.5) as resp:
                if 200 <= resp.status < 300 and proc.poll() is None:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.15)
    if should_stop is not None and should_stop():
        return False
    tail = read_log_tail(log_path, limit=2000)
    raise TimeoutError(f"AuraDream fake_server did not respond at {url} within {timeout_s}s.\nLOG:\n{tail}")


def _resolve_python(aura_root: Path, explicit_python: str | None) -> str:
    if explicit_python:
        candidate = Path(explicit_python)
        if not candidate.exists():
            raise FileNotFoundError(f"Explicit --python interpreter not found: {candidate}")
        return str(candidate)
    if os.name == "nt":
        venv_candidates = [
            aura_root / ".venv" / "Scripts" / "python.exe",
            aura_root / ".venv" / "bin" / "python",
        ]
    else:
        venv_candidates = [
            aura_root / ".venv" / "bin" / "python",
            aura_root / ".venv" / "Scripts" / "python.exe",
        ]
    for cand in venv_candidates:
        if cand.exists():
            return str(cand)
    return sys.executable


def main() -> int:
    default_root = os.environ.get("AURADREAM_ROOT") or r"C:\Projects\AuraDream"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", default=default_root)
    parser.add_argument("--python", default=None)
    parser.add_argument("--ready-file", required=True)
    parser.add_argument("--stop-file", default=None)
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    aura_raw = Path(args.auradream)
    if not aura_raw.exists():
        raise FileNotFoundError(
            f"AuraDream repo not found at {aura_raw}. Pass --auradream <path> or set AURADREAM_ROOT."
        )
    aura_root = aura_raw.resolve(strict=True)
    py_exe = _resolve_python(aura_root, args.python)

    fake_script = aura_root / "tools" / "fake_server.py"
    if not fake_script.exists():
        raise FileNotFoundError(f"Missing {fake_script}")

    own_temp = args.data_dir is None
    data_dir: Path | None = None
    log_handle = None
    proc: subprocess.Popen | None = None
    stopping = False
    stop_path = Path(args.stop_file) if args.stop_file else None
    exit_code = 0

    def _stop(_sig=None, _frame=None):
        nonlocal stopping
        stopping = True

    def _should_stop() -> bool:
        return stopping or (stop_path is not None and stop_path.exists())

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        data_dir = Path(tempfile.mkdtemp(prefix="percept-aura-")) if own_temp else Path(args.data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        log_path = data_dir / "fake_server.log"

        log_handle = log_path.open("wb")
        ready = False
        port = 0
        url = ""
        for attempt in range(3):
            port = _free_port()
            url = f"http://127.0.0.1:{port}"
            proc = subprocess.Popen(
                [py_exe, str(fake_script), "--port", str(port), "--data", str(data_dir)],
                cwd=str(aura_root),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                **popen_platform_kwargs(new_session=True),
            )
            try:
                ready = _wait_ready(f"{url}/", proc, log_path, timeout_s=30.0, should_stop=_should_stop)
                break
            except RuntimeError as exc:
                msg = str(exc).lower()
                is_addr_in_use = ("address already in use" in msg) or ("10048" in msg)
                terminate_proc(proc)
                proc = None
                if is_addr_in_use and attempt < 2 and not _should_stop():
                    continue
                raise

        if not ready or _should_stop():
            return 0

        atomic_write_json(Path(args.ready_file), {"url": url, "port": port, "pid": proc.pid if proc else None})

        while not _should_stop() and proc is not None and proc.poll() is None:
            time.sleep(0.15)

        if not _should_stop() and proc is not None and proc.poll() is not None:
            log_handle.flush()
            tail = read_log_tail(log_path, limit=2000)
            print(
                f"AuraDream fake_server exited unexpectedly (code {proc.returncode}).\nLOG:\n{tail}",
                file=sys.stderr,
            )
            exit_code = proc.returncode or 1
    finally:
        terminate_proc(proc)
        if log_handle is not None:
            try:
                log_handle.close()
            except OSError:
                pass
        if own_temp and data_dir is not None:
            removed = False
            for _ in range(8):
                try:
                    shutil.rmtree(data_dir)
                    removed = True
                    break
                except OSError:
                    time.sleep(0.15)
            if not removed and data_dir.exists():
                print(f"Warning: could not remove temporary AuraDream data directory {data_dir}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
