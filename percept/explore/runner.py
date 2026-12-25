"""CLI runner and session orchestrator for percept.explore."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from typing import Any
import urllib.error
import urllib.request

from percept.shared.process import (
    atomic_write_json,
    find_node_exe,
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

from .backends import OpenAICompatBackend, parse_agent_response
from .report import render_explore_html

SESSION_SCRIPT = Path(__file__).with_name("session.mjs")

__all__ = [
    "SESSION_SCRIPT",
    "_managed_server",
    "_serve_static",
    "_terminate_proc",
    "load_explore_spec",
    "build_study_report",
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


def _post_json(url: str, payload: dict[str, Any], timeout_s: float = 90.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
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


def _clean_stale_session_artifacts(out_dir: Path) -> None:
    (out_dir / "trace.json").unlink(missing_ok=True)
    (out_dir / "session-ready.json").unlink(missing_ok=True)
    for png in out_dir.glob("step-*.png"):
        png.unlink(missing_ok=True)


def _start_session_proc(config: dict[str, Any], out_dir: Path) -> tuple[subprocess.Popen[Any], dict[str, Any], Any]:
    node = find_node_exe(min_major=22)
    out_dir.mkdir(parents=True, exist_ok=True)
    _clean_stale_session_artifacts(out_dir)

    cfg_path = out_dir / "_session_config.json"
    ready_file = out_dir / "session-ready.json"
    log_path = out_dir / "_session.log"
    config = {**config, "output_dir": str(out_dir), "ready_file": str(ready_file)}
    cfg_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    log_handle = None
    proc: subprocess.Popen[Any] | None = None
    try:
        log_handle = log_path.open("wb")
        proc = subprocess.Popen(
            [node, str(SESSION_SCRIPT), "--config", str(cfg_path)],
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_platform_kwargs(new_session=True),
        )
        ready = wait_ready_file(
            ready_file,
            proc,
            log_path,
            timeout_s=35.0,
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


def _graceful_shutdown_session(ready_url: str | None, proc: subprocess.Popen[Any] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    if ready_url:
        try:
            _post_json(f"{ready_url}/shutdown", {}, timeout_s=3.0)
            proc.wait(timeout=6.0)
            return
        except (Exception, subprocess.TimeoutExpired):
            pass
    _terminate_proc(proc)


def cmd_serve(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_explore_spec(spec_path)
    task = _find_task(spec, args.task)
    out_dir = Path(args.output).resolve()
    viewport = task.get("viewport") or spec.get("viewport") or {"width": 1280, "height": 852}
    max_steps = _resolve_max_steps(args.max_steps, task, spec)
    ctx = resolve_server_ctx(spec, spec_dir=spec_path.parent, url=args.url, static_dir=args.static_dir)

    session_cfg: dict[str, Any] = {
        "viewport": viewport,
        "task": task,
        "max_steps": max_steps,
        "browser": args.browser,
    }
    if spec.get("api_prefixes") is not None:
        session_cfg["api_prefixes"] = spec["api_prefixes"]
    if spec.get("track_origins") is not None:
        session_cfg["track_origins"] = spec["track_origins"]

    trace_path = out_dir / "trace.json"
    with ctx as base_url:
        session_cfg["base_url"] = base_url
        proc, ready, log_handle = _start_session_proc(session_cfg, out_dir)
        print(json.dumps(ready, indent=2), flush=True)
        try:
            proc.wait()
        except KeyboardInterrupt:
            _graceful_shutdown_session(ready.get("url"), proc)
        finally:
            _terminate_proc(proc)
            log_handle.close()
    return 0 if trace_path.exists() else 1


def cmd_act(args: argparse.Namespace) -> int:
    out_dir = Path(args.dir).resolve()
    ready = json.loads((out_dir / "session-ready.json").read_text(encoding="utf-8"))
    if args.action_file:
        raw = Path(args.action_file).read_text(encoding="utf-8")
    elif args.action_json:
        raw = args.action_json
    else:
        raw = sys.stdin.buffer.read().decode("utf-8")
    parsed = parse_agent_response(raw)
    reply = _post_json(f"{ready['url']}/act", parsed, timeout_s=args.timeout)
    print(json.dumps(reply, indent=2))
    return 0


def build_study_report(study_dir: str | Path, *, title: str = "First-Time User Walkthrough") -> dict[str, Any]:
    root = Path(study_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    traces: list[dict[str, Any]] = []
    for trace_path in sorted(root.glob("*/trace.json")):
        data = json.loads(trace_path.read_text(encoding="utf-8"))
        data["_dir"] = trace_path.parent.name
        traces.append(data)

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
        ev = trace.get("evaluation") or {}
        if not isinstance(ev, dict):
            ev = {"verified": False, "checks": {}, "error": "Invalid evaluation object"}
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

        for step in trace.get("steps", []):
            total_steps += 1
            action = step.get("action") or {}
            receipt = step.get("receipt") or {}
            if action.get("type") not in ("stop", "wait") and receipt.get("screen_changed") is False:
                no_effect_steps += 1
            conf = (step.get("confusion") or "").strip()
            if conf:
                confusion_notes.append({
                    "task_id": trace["task_id"],
                    "task_dir": trace["_dir"],
                    "task_title": trace.get("task_title", trace["task_id"]),
                    "step": step["step"],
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

    study_dir = Path(args.output).resolve()
    study_dir.mkdir(parents=True, exist_ok=True)
    ctx = resolve_server_ctx(spec, spec_dir=spec_path.parent, url=args.url, static_dir=args.static_dir)
    had_error = False

    with ctx as base_url:
        for task in selected:
            tid = validate_safe_id(task["id"], "task.id")
            task_dir = study_dir / tid
            viewport = task.get("viewport") or spec.get("viewport") or {"width": 1280, "height": 852}
            max_steps = _resolve_max_steps(args.max_steps, task, spec)
            proc: subprocess.Popen[Any] | None = None
            log_handle = None
            ready_url: str | None = None
            completed_cleanly = False

            try:
                backend = OpenAICompatBackend(
                    args.endpoint,
                    args.model,
                    api_key_env=args.api_key_env,
                    temperature=args.temperature,
                )
                session_cfg: dict[str, Any] = {
                    "base_url": base_url,
                    "viewport": viewport,
                    "task": task,
                    "max_steps": max_steps,
                    "browser": args.browser,
                }
                if spec.get("api_prefixes") is not None:
                    session_cfg["api_prefixes"] = spec["api_prefixes"]
                if spec.get("track_origins") is not None:
                    session_cfg["track_origins"] = spec["track_origins"]

                proc, ready, log_handle = _start_session_proc(session_cfg, task_dir)
                ready_url = ready.get("url")
                screenshot_grid = ready["screenshot_grid"]
                receipt = None
                done = False
                while not done:
                    decision = backend.next_action(
                        goal=task["goal"],
                        viewport=viewport,
                        screenshot_grid=screenshot_grid,
                        receipt=receipt,
                    )
                    reply = _post_json(f"{ready['url']}/act", decision, timeout_s=args.timeout)
                    receipt = reply["receipt"]
                    done = bool(reply.get("done"))
                    if not done:
                        screenshot_grid = reply.get("screenshot_grid") or receipt.get("screenshot_grid")
                        if not screenshot_grid:
                            raise RuntimeError("Session /act response missing screenshot_grid")
                proc.wait(timeout=10)
                completed_cleanly = True
            except Exception as exc:
                had_error = True
                print(f"[ERROR] Task {tid!r} failed: {exc}", file=sys.stderr)
                trace_path = task_dir / "trace.json"
                if not trace_path.exists():
                    atomic_write_json(trace_path, {
                        "schema": "percept.explore.trace.v1",
                        "task_id": tid,
                        "task_title": task.get("title", tid),
                        "goal": task["goal"],
                        "viewport": {"width": viewport.get("width", 1280), "height": viewport.get("height", 852)},
                        "max_steps": max_steps,
                        "claimed_status": "error",
                        "claimed_summary": "",
                        "error": str(exc)[:800],
                        "evaluation": {"verified": False, "checks": {}, "error": str(exc)[:500]},
                        "page_errors": [],
                        "steps": [],
                    })
            finally:
                if not completed_cleanly:
                    _graceful_shutdown_session(ready_url, proc)
                _terminate_proc(proc)
                if log_handle is not None:
                    try:
                        log_handle.close()
                    except OSError:
                        pass

    summary = build_study_report(study_dir, title=spec.get("title") or "First-Time User Walkthrough")
    print(json.dumps(summary["counts"], indent=2))
    print(f"Report: {study_dir / 'index.html'}")
    return 1 if had_error else 0


def cmd_report(args: argparse.Namespace) -> int:
    summary = build_study_report(args.dir, title=args.title)
    print(json.dumps(summary["counts"], indent=2))
    print(f"Report: {Path(args.dir).resolve() / 'index.html'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m percept.explore", description="Goal-only VLM usability explorer")
    sub = parser.add_subparsers(dest="command", required=True)

    p_serve = sub.add_parser("serve", help="Start an interactive CDP session for one task")
    p_serve.add_argument("--spec", required=True)
    p_serve.add_argument("--task", required=True)
    p_serve.add_argument("--output", required=True)
    serve_src = p_serve.add_mutually_exclusive_group()
    serve_src.add_argument("--url")
    serve_src.add_argument("--static-dir")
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
    p_run.add_argument("--timeout", type=float, default=90.0)
    p_run.add_argument("--task", action="append")
    run_src = p_run.add_mutually_exclusive_group()
    run_src.add_argument("--url")
    run_src.add_argument("--static-dir")
    p_run.add_argument("--browser")
    p_run.add_argument("--max-steps", type=int)

    p_rep = sub.add_parser("report", help="Build standalone HTML walkthrough report from task traces")
    p_rep.add_argument("--dir", required=True)
    p_rep.add_argument("--title", default="First-Time User Walkthrough")

    args = parser.parse_args(argv)
    if args.command == "serve":
        return cmd_serve(args)
    if args.command == "act":
        return cmd_act(args)
    if args.command == "run":
        return cmd_run(args)
    return cmd_report(args)
