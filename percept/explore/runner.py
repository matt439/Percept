"""CLI runner and session orchestrator for percept.explore."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request

from percept.shared.process import (
    atomic_write_json,
    find_node_exe,
    install_sigterm_handler,
    loopback_urlopen,
    managed_server as _managed_server,
    popen_platform_kwargs,
    resolve_server_ctx,
    serve_static as _serve_static,
    terminate_proc as _terminate_proc,
    validate_explore_spec,
    validate_safe_id,
    wait_ready_file,
)

from .backends import OpenAICompatBackend, parse_agent_response, sanitize_receipt_for_vlm
from .report import render_explore_html

SESSION_SCRIPT = Path(__file__).with_name("session.mjs")

__all__ = [
    "SESSION_SCRIPT",
    "_managed_server",
    "_serve_static",
    "_terminate_proc",
    "load_explore_spec",
    "build_study_report",
    "cmd_list",
    "cmd_serve",
    "cmd_act",
    "cmd_run",
    "cmd_report",
    "main",
]


def load_explore_spec(path: str | Path) -> dict[str, Any]:
    spec = json.loads(Path(path).resolve(strict=True).read_text(encoding="utf-8"))
    return validate_explore_spec(spec)


def _find_task(spec: dict[str, Any], task_id: str) -> dict[str, Any]:
    for task in spec["tasks"]:
        if task["id"] == task_id:
            return task
    known = ", ".join(t["id"] for t in spec["tasks"])
    raise ValueError(f"Unknown task {task_id!r}. Available: {known}")


def _normalize_viewport(spec: dict[str, Any], task: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {
        "width": 1280,
        "height": 852,
        **(spec.get("viewport") or {}),
        **(task.get("viewport") or {}),
    }
    merged["width"] = max(1, int(round(float(merged.get("width", 1280)))))
    merged["height"] = max(1, int(round(float(merged.get("height", 852)))))
    return merged


def _compute_session_ready_timeout(task: dict[str, Any]) -> float:
    ready_ms = float(task.get("ready_timeout_ms") or 15000)
    setup_ms = 0.0
    for step in task.get("setup") or []:
        if not isinstance(step, dict):
            continue
        op = step.get("op")
        if op == "wait":
            setup_ms += float(step.get("ms") or 250)
        elif op == "wait_for":
            setup_ms += float(step.get("timeout_ms") or 15000)
        elif op == "eval":
            setup_ms += 10000.0
        else:
            setup_ms += 3000.0
    return max(35.0, 35.0 + (ready_ms + setup_ms) / 1000.0)


def _post_json(
    url: str,
    payload: dict[str, Any],
    timeout_s: float = 90.0,
    *,
    token: str | None = None,
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with loopback_urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Session returned HTTP {err.code}: {body}") from err


def _resolve_max_steps(cli_max: int | None, task: dict[str, Any], spec: dict[str, Any]) -> int:
    if cli_max is not None:
        if cli_max < 1:
            raise ValueError("--max-steps must be >= 1")
        return cli_max
    if task.get("max_steps") is not None:
        return int(task["max_steps"])
    if spec.get("max_steps") is not None:
        return int(spec["max_steps"])
    return 16


def _unlink_with_retry(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_dir() and not path.is_symlink():
        return
    for _ in range(5):
        try:
            path.unlink(missing_ok=True)
            return
        except OSError:
            time.sleep(0.05)


def _clean_stale_session_artifacts(out_dir: Path) -> None:
    _unlink_with_retry(out_dir / "trace.json")
    _unlink_with_retry(out_dir / "session-ready.json")
    for png in out_dir.glob("step-*.png"):
        if png.is_file() or png.is_symlink():
            _unlink_with_retry(png)


def _cleanup_session_files(out_dir: Path, *, keep_log: bool) -> None:
    _unlink_with_retry(out_dir / "session-ready.json")
    _unlink_with_retry(out_dir / "_session_config.json")
    if not keep_log:
        _unlink_with_retry(out_dir / "_session.log")


def _start_session_proc(
    config: dict[str, Any],
    out_dir: Path,
    *,
    strip_env: Iterable[str] = (),
) -> tuple[subprocess.Popen[Any], dict[str, Any], Any]:
    node = find_node_exe(min_major=22)
    out_dir.mkdir(parents=True, exist_ok=True)
    _clean_stale_session_artifacts(out_dir)

    cfg_path = out_dir / "_session_config.json"
    ready_file = out_dir / "session-ready.json"
    log_path = out_dir / "_session.log"
    config = {**config, "output_dir": str(out_dir), "ready_file": str(ready_file)}
    cfg_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    env = os.environ.copy()
    env["PERCEPT_MANAGED_SESSION"] = "1"
    for secret_key in strip_env:
        if secret_key:
            env.pop(secret_key, None)

    ready_timeout_s = _compute_session_ready_timeout(config.get("task") or {})
    log_handle = None
    proc: subprocess.Popen[Any] | None = None
    try:
        log_handle = log_path.open("wb")
        proc = subprocess.Popen(
            [node, str(SESSION_SCRIPT), "--config", str(cfg_path)],
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_platform_kwargs(new_session=True),
        )
        ready = wait_ready_file(
            ready_file,
            proc,
            log_path,
            timeout_s=ready_timeout_s,
            label="session.mjs",
            require_key="url",
        )
    except BaseException:
        _terminate_proc(proc)
        if log_handle is not None:
            try:
                log_handle.close()
            except OSError:
                pass
        raise
    return proc, ready, log_handle


def _graceful_shutdown_session(
    ready_url: str | None,
    proc: subprocess.Popen[Any] | None,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    if proc is None or proc.poll() is not None:
        return
    if ready_url:
        try:
            _post_json(f"{ready_url}/shutdown", payload or {}, timeout_s=6.0, token=token)
            proc.wait(timeout=8.0)
            return
        except (Exception, subprocess.TimeoutExpired):
            pass
    _terminate_proc(proc)


def cmd_list(args: argparse.Namespace) -> int:
    spec = load_explore_spec(args.spec)
    vp = spec.get("viewport") or {}
    print(f"Title: {spec.get('title') or spec.get('app') or 'Explore Walkthrough'}")
    print(f"Default viewport: {vp.get('width', 1280)}x{vp.get('height', 852)} | max_steps={spec.get('max_steps', 16)}")
    print("Tasks:")
    for t in spec["tasks"]:
        tvp = _normalize_viewport(spec, t)
        print(f"  {t['id']:<26} {tvp['width']}x{tvp['height']}  {t.get('title', '')}")
    return 0


def _attach_common_hooks(session_cfg: dict[str, Any], spec: dict[str, Any]) -> None:
    for key in ("api_prefixes", "track_origins", "extra_headers", "cookies", "local_storage", "init_js"):
        if spec.get(key) is not None:
            session_cfg[key] = spec[key]


def cmd_serve(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_explore_spec(spec_path)
    task = _find_task(spec, args.task)
    out_dir = Path(args.output).resolve()
    viewport = _normalize_viewport(spec, task)
    max_steps = _resolve_max_steps(args.max_steps, task, spec)
    ctx = resolve_server_ctx(
        spec,
        spec_dir=spec_path.parent,
        url=args.url,
        static_dir=args.static_dir,
        spa_fallback=args.spa_fallback,
    )

    session_cfg: dict[str, Any] = {
        "viewport": viewport,
        "task": task,
        "max_steps": max_steps,
        "browser": args.browser,
    }
    _attach_common_hooks(session_cfg, spec)

    trace_path = out_dir / "trace.json"
    with ctx as base_url:
        session_cfg["base_url"] = base_url
        proc, ready, log_handle = _start_session_proc(session_cfg, out_dir)
        ready_url = ready.get("url")
        ready_token = ready.get("token")
        # Omit internal bearer token from stdout only? Subagents drive via `act` which reads session-ready.json.
        public_ready = {k: v for k, v in ready.items() if k != "token"}
        try:
            print(json.dumps(public_ready, indent=2), flush=True)
            proc.wait()
        except (KeyboardInterrupt, SystemExit):
            _graceful_shutdown_session(
                ready_url,
                proc,
                token=ready_token,
                payload={"status": "aborted", "error": "Session interrupted"},
            )
            raise
        finally:
            try:
                _terminate_proc(proc)
            finally:
                try:
                    log_handle.close()
                except OSError:
                    pass
                _cleanup_session_files(out_dir, keep_log=not trace_path.exists())
    return 0 if trace_path.exists() else 1


def cmd_act(args: argparse.Namespace) -> int:
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError("--timeout must be a positive finite number")
    out_dir = Path(args.dir).resolve()
    ready = json.loads((out_dir / "session-ready.json").read_text(encoding="utf-8"))
    if args.action_file is not None:
        raw = Path(args.action_file).read_text(encoding="utf-8")
    elif args.action_json is not None:
        raw = args.action_json
    else:
        raw = sys.stdin.buffer.read().decode("utf-8")
    parsed = parse_agent_response(raw)
    reply = _post_json(
        f"{ready['url']}/act",
        parsed,
        timeout_s=args.timeout,
        token=ready.get("token"),
    )
    if isinstance(reply, dict) and "receipt" in reply:
        reply = {**reply, "receipt": sanitize_receipt_for_vlm(reply["receipt"])}
    print(json.dumps(reply, indent=2))
    return 0


def build_study_report(study_dir: str | Path, *, title: str = "First-Time User Walkthrough") -> dict[str, Any]:
    root = Path(study_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    traces: list[dict[str, Any]] = []
    for trace_path in sorted(root.glob("*/trace.json")):
        folder = trace_path.parent.name
        try:
            data = json.loads(trace_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise TypeError("trace.json root must be a JSON object")
            data["_dir"] = folder
            traces.append(data)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError, TypeError, ValueError) as exc:
            traces.append({
                "schema": "percept.explore.trace.v1",
                "task_id": folder,
                "task_title": folder,
                "_dir": folder,
                "goal": "",
                "viewport": {"width": 1280, "height": 852},
                "max_steps": 0,
                "claimed_status": "error",
                "claimed_summary": "",
                "error": f"Corrupt trace file {trace_path.name}: {exc}",
                "evaluation": {"verified": False, "checks": {}, "error": f"Corrupt trace file: {exc}"},
                "page_errors": [],
                "steps": [],
            })

    total = len(traces)
    verified_pass = 0
    claimed_but_failed = 0
    stuck_or_budget = 0
    eval_errors = 0
    unverified = 0
    task_errors = 0
    total_steps = 0
    no_effect_steps = 0
    confusion_notes: list[dict[str, Any]] = []

    for trace in traces:
        ev = trace.get("evaluation")
        if ev is None:
            ev = {}
        if not isinstance(ev, dict):
            ev = {"verified": False, "checks": {}, "error": "Invalid evaluation object"}
            trace["evaluation"] = ev
        claimed = trace.get("claimed_status")
        raw_verified = ev.get("verified")
        if claimed == "error" or trace.get("error"):
            task_errors += 1
        elif ev.get("error"):
            eval_errors += 1
        elif raw_verified is True:
            verified_pass += 1
        elif raw_verified is None:
            unverified += 1
        elif claimed == "complete":
            claimed_but_failed += 1
        else:
            stuck_or_budget += 1

        tid = str(trace.get("task_id") or trace.get("_dir") or "unknown")
        t_title = str(trace.get("task_title") or tid)
        raw_steps = trace.get("steps")
        for idx, step in enumerate(raw_steps if isinstance(raw_steps, list) else []):
            if not isinstance(step, dict):
                continue
            total_steps += 1
            action = step.get("action") if isinstance(step.get("action"), dict) else {}
            receipt = step.get("receipt") if isinstance(step.get("receipt"), dict) else {}
            if action.get("type") not in ("stop", "wait") and receipt.get("screen_changed") is False:
                no_effect_steps += 1
            conf = str(step.get("confusion") or "").strip()
            if conf:
                confusion_notes.append({
                    "task_id": tid,
                    "task_dir": trace["_dir"],
                    "task_title": t_title,
                    "step": step.get("step", idx + 1),
                    "text": conf,
                    "action_type": action.get("type"),
                })

    summary = {
        "schema": "percept.explore.study.v1",
        "title": title,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "tasks": total,
            "verified_pass": verified_pass,
            "claimed_but_failed": claimed_but_failed,
            "stuck_or_budget": stuck_or_budget,
            "eval_errors": eval_errors,
            "unverified": unverified,
            "task_errors": task_errors,
            "total_steps": total_steps,
            "no_effect_steps": no_effect_steps,
            "confusion_notes": len(confusion_notes),
        },
        "confusion_notes": confusion_notes,
        "tasks": traces,
    }
    atomic_write_json(root / "summary.json", summary)
    (root / "index.html").write_text(render_explore_html(summary), encoding="utf-8")
    return summary


def cmd_run(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_explore_spec(spec_path)
    selected = list(spec["tasks"])
    if args.task:
        available = {t["id"] for t in selected}
        unknown = sorted(set(args.task) - available)
        if unknown:
            raise ValueError(f"Unknown --task ID(s): {', '.join(unknown)}")
        wanted = set(args.task)
        selected = [t for t in selected if t["id"] in wanted]
    if not selected:
        raise ValueError("No matching tasks selected")
    if args.max_steps is not None and args.max_steps < 1:
        raise ValueError("--max-steps must be >= 1")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        raise ValueError("--timeout must be a positive finite number")
    if args.max_tokens < 1:
        raise ValueError("--max-tokens must be >= 1")
    if args.keep_images < 1:
        raise ValueError("--keep-images must be >= 1")
    if args.max_retries < 0:
        raise ValueError("--max-retries must be >= 0")

    # Fail fast on missing Node >= 22 or invalid VLM backend config BEFORE booting any server.
    find_node_exe(min_major=22)
    backend_kwargs: dict[str, Any] = {
        "api_key_env": args.api_key_env,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "timeout_s": args.timeout,
        "keep_images": args.keep_images,
        "max_retries": args.max_retries,
    }
    _ = OpenAICompatBackend(args.endpoint, args.model, **backend_kwargs)

    strip_env = (args.api_key_env,) if args.api_key_env else ()
    study_dir = Path(args.output).resolve()
    study_dir.mkdir(parents=True, exist_ok=True)
    had_error = False

    def _run_one_task(base_url: str, task: dict[str, Any]) -> bool:
        tid = validate_safe_id(task["id"], "task.id")
        task_dir = study_dir / tid
        viewport = _normalize_viewport(spec, task)
        max_steps = _resolve_max_steps(args.max_steps, task, spec)
        proc: subprocess.Popen[Any] | None = None
        log_handle = None
        ready_url: str | None = None
        ready_token: str | None = None
        completed_cleanly = False
        task_failed = False

        task_dir.mkdir(parents=True, exist_ok=True)
        # Clean stale artifacts up front so pre-session errors never reuse prior PASS traces.
        _clean_stale_session_artifacts(task_dir)

        try:
            backend = OpenAICompatBackend(args.endpoint, args.model, **backend_kwargs)
            session_cfg: dict[str, Any] = {
                "base_url": base_url,
                "viewport": viewport,
                "task": task,
                "max_steps": max_steps,
                "browser": args.browser,
            }
            _attach_common_hooks(session_cfg, spec)

            proc, ready, log_handle = _start_session_proc(session_cfg, task_dir, strip_env=strip_env)
            ready_url = ready.get("url")
            ready_token = ready.get("token")
            effective_vp = ready.get("viewport") or viewport
            screenshot_grid = ready["screenshot_grid"]
            receipt = None
            done = False
            while not done:
                decision = backend.next_action(
                    goal=task["goal"],
                    viewport=effective_vp,
                    screenshot_grid=screenshot_grid,
                    receipt=receipt,
                )
                reply = _post_json(
                    f"{ready['url']}/act",
                    decision,
                    timeout_s=args.timeout,
                    token=ready_token,
                )
                receipt = reply["receipt"]
                done = bool(reply.get("done"))
                if not done:
                    screenshot_grid = reply.get("screenshot_grid")
                    if not screenshot_grid:
                        raise RuntimeError("Session /act response missing screenshot_grid")
            proc.wait(timeout=10)
            completed_cleanly = True
        except Exception as exc:
            task_failed = True
            err_text = str(exc)[:800]
            print(f"[ERROR] Task {tid!r} failed: {err_text}", file=sys.stderr)
            # Request graceful shutdown first so session.mjs flushes collected steps into trace.json.
            if not completed_cleanly:
                try:
                    _graceful_shutdown_session(
                        ready_url,
                        proc,
                        token=ready_token,
                        payload={"status": "error", "error": err_text},
                    )
                finally:
                    _terminate_proc(proc)
            trace_path = task_dir / "trace.json"
            if not trace_path.exists():
                atomic_write_json(trace_path, {
                    "schema": "percept.explore.trace.v1",
                    "task_id": tid,
                    "task_title": task.get("title", tid),
                    "goal": task["goal"],
                    "viewport": {"width": viewport["width"], "height": viewport["height"]},
                    "max_steps": max_steps,
                    "claimed_status": "error",
                    "claimed_summary": "",
                    "error": err_text,
                    "evaluation": {"verified": False, "checks": {}, "error": err_text[:500]},
                    "page_errors": [],
                    "steps": [],
                })
        finally:
            try:
                if not completed_cleanly and not task_failed:
                    _graceful_shutdown_session(
                        ready_url,
                        proc,
                        token=ready_token,
                        payload={"status": "aborted", "error": "Run interrupted"},
                    )
            finally:
                try:
                    _terminate_proc(proc)
                finally:
                    if log_handle is not None:
                        try:
                            log_handle.close()
                        except OSError:
                            pass
                    _cleanup_session_files(task_dir, keep_log=task_failed)
        return task_failed

    if args.fresh_server_per_task:
        for task in selected:
            ctx = resolve_server_ctx(
                spec,
                spec_dir=spec_path.parent,
                url=args.url,
                static_dir=args.static_dir,
                spa_fallback=args.spa_fallback,
                strip_env=strip_env,
            )
            with ctx as base_url:
                if _run_one_task(base_url, task):
                    had_error = True
    else:
        ctx = resolve_server_ctx(
            spec,
            spec_dir=spec_path.parent,
            url=args.url,
            static_dir=args.static_dir,
            spa_fallback=args.spa_fallback,
            strip_env=strip_env,
        )
        with ctx as base_url:
            for task in selected:
                if _run_one_task(base_url, task):
                    had_error = True

    summary = build_study_report(study_dir, title=spec.get("title") or "First-Time User Walkthrough")
    print(json.dumps(summary["counts"], indent=2))
    print(f"Report: {study_dir / 'index.html'}")
    if args.no_fail_exit:
        return 0
    return 1 if (had_error or summary["counts"]["eval_errors"] > 0) else 0


def cmd_report(args: argparse.Namespace) -> int:
    summary = build_study_report(args.dir, title=args.title)
    print(json.dumps(summary["counts"], indent=2))
    print(f"Report: {Path(args.dir).resolve() / 'index.html'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    install_sigterm_handler()
    parser = argparse.ArgumentParser(prog="python -m percept.explore", description="Goal-only VLM usability explorer")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List tasks and viewports in a spec")
    p_list.add_argument("--spec", required=True)

    p_serve = sub.add_parser("serve", help="Start an interactive CDP session for one task")
    p_serve.add_argument("--spec", required=True)
    p_serve.add_argument("--task", required=True)
    p_serve.add_argument("--output", required=True)
    serve_src = p_serve.add_mutually_exclusive_group()
    serve_src.add_argument("--url")
    serve_src.add_argument("--static-dir")
    p_serve.add_argument("--spa-fallback", action="store_true")
    p_serve.add_argument("--browser")
    p_serve.add_argument("--max-steps", type=int)

    p_act = sub.add_parser("act", help="Submit one JSON action to a running explore session")
    p_act.add_argument("--dir", required=True)
    p_act.add_argument("--timeout", type=float, default=90.0)
    grp = p_act.add_mutually_exclusive_group()
    grp.add_argument("--action-json")
    grp.add_argument("--action-file")

    p_run = sub.add_parser("run", help="Run tasks end-to-end with an OpenAI-compatible VLM endpoint")
    p_run.add_argument("--spec", required=True)
    p_run.add_argument("--output", required=True)
    p_run.add_argument("--backend", choices=("openai-compat",), default="openai-compat")
    p_run.add_argument("--endpoint", required=True)
    p_run.add_argument("--model", required=True)
    p_run.add_argument("--api-key-env")
    p_run.add_argument("--temperature", type=float, default=0.2)
    p_run.add_argument("--max-tokens", type=int, default=1024)
    p_run.add_argument("--keep-images", type=int, default=4)
    p_run.add_argument("--max-retries", type=int, default=2)
    p_run.add_argument("--timeout", type=float, default=90.0)
    p_run.add_argument("--task", action="append")
    run_src = p_run.add_mutually_exclusive_group()
    run_src.add_argument("--url")
    run_src.add_argument("--static-dir")
    p_run.add_argument("--spa-fallback", action="store_true")
    p_run.add_argument("--fresh-server-per-task", action="store_true")
    p_run.add_argument("--no-fail-exit", action="store_true")
    p_run.add_argument("--browser")
    p_run.add_argument("--max-steps", type=int)

    p_rep = sub.add_parser("report", help="Build standalone HTML walkthrough report from task traces")
    p_rep.add_argument("--dir", required=True)
    p_rep.add_argument("--title", default="First-Time User Walkthrough")

    args = parser.parse_args(argv)
    if args.command == "list":
        return cmd_list(args)
    if args.command == "serve":
        return cmd_serve(args)
    if args.command == "act":
        return cmd_act(args)
    if args.command == "run":
        return cmd_run(args)
    return cmd_report(args)
