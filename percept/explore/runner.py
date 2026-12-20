"""CLI runner and session orchestrator for percept.explore."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any
import urllib.error
import urllib.request

from percept.stress.runner import _managed_server, _serve_static, _terminate_proc

from .backends import OpenAICompatBackend, parse_agent_response
from .report import render_explore_html

SESSION_SCRIPT = Path(__file__).with_name("session.mjs")


def load_explore_spec(path: str | Path) -> dict[str, Any]:
    spec = json.loads(Path(path).resolve(strict=True).read_text(encoding="utf-8"))
    if not isinstance(spec.get("tasks"), list) or not spec["tasks"]:
        raise ValueError("Explore spec must define a non-empty 'tasks' list")
    return spec


def _find_task(spec: dict[str, Any], task_id: str) -> dict[str, Any]:
    for task in spec["tasks"]:
        if task["id"] == task_id:
            return task
    known = ", ".join(t["id"] for t in spec["tasks"])
    raise ValueError(f"Unknown task {task_id!r}. Available: {known}")


def _post_json(url: str, payload: dict[str, Any], timeout_s: float = 30.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"Session returned HTTP {err.code}: {body}") from err


def _wait_session_ready(ready_file: Path, proc: subprocess.Popen[Any], log_path: Path, timeout_s: float = 35.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if ready_file.exists():
            return json.loads(ready_file.read_text(encoding="utf-8"))
        if proc.poll() is not None:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:] if log_path.exists() else ""
            raise RuntimeError(f"session.mjs exited early (code {proc.returncode}).\nLOG:\n{tail}")
        time.sleep(0.1)
    tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:] if log_path.exists() else ""
    raise TimeoutError(f"session.mjs did not write {ready_file} within {timeout_s}s.\nLOG:\n{tail}")


def _start_session_proc(config: dict[str, Any], out_dir: Path) -> tuple[subprocess.Popen[Any], dict[str, Any], Any]:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js (v22+) is required on PATH to run session.mjs")
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "_session_config.json"
    ready_file = out_dir / "session-ready.json"
    log_path = out_dir / "_session.log"
    ready_file.unlink(missing_ok=True)
    config = {**config, "output_dir": str(out_dir), "ready_file": str(ready_file)}
    cfg_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    log_handle = log_path.open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [node, str(SESSION_SCRIPT), "--config", str(cfg_path)],
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        **kwargs,
    )
    try:
        ready = _wait_session_ready(ready_file, proc, log_path)
    except Exception:
        _terminate_proc(proc)
        log_handle.close()
        raise
    return proc, ready, log_handle


def _server_ctx(spec: dict[str, Any], *, spec_dir: Path | None, url: str | None, static_dir: str | None):
    if url:
        return nullcontext(url)
    if static_dir:
        return _serve_static(Path(static_dir))
    if spec.get("server"):
        return _managed_server(spec["server"], base_dir=spec_dir)
    raise ValueError("Supply --url, --static-dir, or define 'server' in the spec")


def cmd_serve(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_explore_spec(spec_path)
    task = _find_task(spec, args.task)
    out_dir = Path(args.output).resolve()
    viewport = spec.get("viewport") or {"width": 1280, "height": 852}
    max_steps = args.max_steps or task.get("max_steps") or spec.get("max_steps") or 16

    with _server_ctx(spec, spec_dir=spec_path.parent, url=args.url, static_dir=args.static_dir) as base_url:
        proc, ready, log_handle = _start_session_proc(
            {
                "base_url": base_url,
                "viewport": viewport,
                "task": task,
                "max_steps": max_steps,
                "browser": args.browser,
            },
            out_dir,
        )
        print(json.dumps(ready, indent=2), flush=True)
        try:
            proc.wait()
        except KeyboardInterrupt:
            try:
                _post_json(f"{ready['url']}/shutdown", {}, timeout_s=3)
            except Exception:
                pass
            _terminate_proc(proc)
        finally:
            _terminate_proc(proc)
            log_handle.close()
    return 0 if (out_dir / "trace.json").exists() else 1


def cmd_act(args: argparse.Namespace) -> int:
    out_dir = Path(args.dir).resolve()
    ready = json.loads((out_dir / "session-ready.json").read_text(encoding="utf-8"))
    if args.action_file:
        raw = Path(args.action_file).read_text(encoding="utf-8")
    elif args.action_json:
        raw = args.action_json
    else:
        raw = sys.stdin.read()
    parsed = parse_agent_response(raw)
    reply = _post_json(f"{ready['url']}/act", parsed, timeout_s=40.0)
    print(json.dumps(reply, indent=2))
    return 0


def build_study_report(study_dir: str | Path, *, title: str = "First-Time User Walkthrough") -> dict[str, Any]:
    root = Path(study_dir).resolve()
    traces: list[dict[str, Any]] = []
    for trace_path in sorted(root.glob("*/trace.json")):
        data = json.loads(trace_path.read_text(encoding="utf-8"))
        data["_dir"] = trace_path.parent.name
        traces.append(data)

    total = len(traces)
    verified_pass = 0
    claimed_but_failed = 0
    stuck_or_budget = 0
    total_steps = 0
    no_effect_steps = 0
    confusion_notes: list[dict[str, Any]] = []

    for trace in traces:
        ev = trace.get("evaluation") or {}
        verified = ev.get("verified") is True
        claimed = trace.get("claimed_status")
        if verified:
            verified_pass += 1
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
            "total_steps": total_steps,
            "no_effect_steps": no_effect_steps,
            "confusion_notes": len(confusion_notes),
        },
        "confusion_notes": confusion_notes,
        "tasks": traces,
    }
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (root / "index.html").write_text(render_explore_html(summary), encoding="utf-8")
    return summary


def cmd_run(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_explore_spec(spec_path)
    selected = spec["tasks"]
    if args.task:
        wanted = set(args.task)
        selected = [t for t in selected if t["id"] in wanted]
    if not selected:
        raise ValueError("No matching tasks selected")

    study_dir = Path(args.output).resolve()
    study_dir.mkdir(parents=True, exist_ok=True)
    viewport = spec.get("viewport") or {"width": 1280, "height": 852}

    with _server_ctx(spec, spec_dir=spec_path.parent, url=args.url, static_dir=args.static_dir) as base_url:
        for task in selected:
            task_dir = study_dir / task["id"]
            max_steps = args.max_steps or task.get("max_steps") or spec.get("max_steps") or 16
            backend = OpenAICompatBackend(
                args.endpoint,
                args.model,
                api_key_env=args.api_key_env,
                temperature=args.temperature,
            )
            proc, ready, log_handle = _start_session_proc(
                {
                    "base_url": base_url,
                    "viewport": viewport,
                    "task": task,
                    "max_steps": max_steps,
                    "browser": args.browser,
                },
                task_dir,
            )
            try:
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
                    reply = _post_json(f"{ready['url']}/act", decision, timeout_s=40.0)
                    receipt = reply["receipt"]
                    done = bool(reply.get("done"))
                    if not done:
                        screenshot_grid = receipt["screenshot_grid"]
                proc.wait(timeout=10)
            finally:
                _terminate_proc(proc)
                log_handle.close()

    summary = build_study_report(study_dir, title=spec.get("title", "First-Time User Walkthrough"))
    print(json.dumps(summary["counts"], indent=2))
    print(f"Report: {study_dir / 'index.html'}")
    return 0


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
    p_serve.add_argument("--url")
    p_serve.add_argument("--static-dir")
    p_serve.add_argument("--browser")
    p_serve.add_argument("--max-steps", type=int)

    p_act = sub.add_parser("act", help="Submit one JSON action to a running explore session")
    p_act.add_argument("--dir", required=True)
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
    p_run.add_argument("--task", action="append")
    p_run.add_argument("--url")
    p_run.add_argument("--static-dir")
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
