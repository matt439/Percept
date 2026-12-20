"""Disposable launcher for AuraDream's fake server (current working tree, no archive)."""

from __future__ import annotations

import argparse
import json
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
import urllib.request


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_ready(url: str, proc: subprocess.Popen, timeout_s: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"AuraDream fake_server exited early with code {proc.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if 200 <= resp.status < 300:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.15)
    raise TimeoutError(f"AuraDream fake_server did not respond at {url} within {timeout_s}s")


def _terminate_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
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
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    except OSError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auradream", default=r"C:\Projects\AuraDream")
    parser.add_argument("--python", default=None)
    parser.add_argument("--ready-file", required=True)
    parser.add_argument("--stop-file", default=None)
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    aura_root = Path(args.auradream).resolve(strict=True)
    py_exe = args.python or str(aura_root / ".venv" / "Scripts" / "python.exe")
    if not Path(py_exe).exists():
        py_exe = sys.executable

    fake_script = aura_root / "tools" / "fake_server.py"
    if not fake_script.exists():
        raise FileNotFoundError(f"Missing {fake_script}")

    own_temp = args.data_dir is None
    data_dir = Path(tempfile.mkdtemp(prefix="percept-aura-")) if own_temp else Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    stop_path = Path(args.stop_file) if args.stop_file else None

    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    proc = subprocess.Popen(
        [py_exe, str(fake_script), "--port", str(port), "--data", str(data_dir)],
        cwd=str(aura_root),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )

    stopping = False

    def _stop(_sig=None, _frame=None):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        _wait_ready(f"{url}/", proc, timeout_s=30.0)
        ready_path = Path(args.ready_file)
        ready_path.parent.mkdir(parents=True, exist_ok=True)
        ready_path.write_text(json.dumps({"url": url, "port": port, "pid": proc.pid}) + "\n", encoding="utf-8")

        while not stopping and proc.poll() is None:
            if stop_path and stop_path.exists():
                break
            time.sleep(0.15)
    finally:
        _terminate_tree(proc)
        if own_temp:
            for _ in range(8):
                try:
                    shutil.rmtree(data_dir)
                    break
                except OSError:
                    time.sleep(0.15)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
