"""Runner, cross-profile scaling checks, baseline diffing, and CLI."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

from .report import render_html

DRIVER_PATH = Path(__file__).with_name("cdp_driver.mjs")
REPO_ROOT = Path(__file__).resolve().parents[2]


def load_spec(path: str | Path) -> dict[str, Any]:
    spec_path = Path(path).resolve(strict=True)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec.get("profiles"), list) or not spec["profiles"]:
        raise ValueError("Spec must define a non-empty 'profiles' list")
    if not isinstance(spec.get("scenarios"), list) or not spec["scenarios"]:
        raise ValueError("Spec must define a non-empty 'scenarios' list")
    return spec


class _QuietStaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


@contextmanager
def _serve_static(directory: Path):
    handler = partial(_QuietStaticHandler, directory=str(directory.resolve()))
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


def _format_cmd(tokens: list[str], variables: dict[str, str]) -> list[str]:
    out = []
    for token in tokens:
        val = token
        for k, v in variables.items():
            val = val.replace("{" + k + "}", v)
        out.append(val)
    return out


def _terminate_proc(proc: subprocess.Popen[Any]) -> None:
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


@contextmanager
def _managed_server(server_cfg: dict[str, Any], *, base_dir: Path | None = None):
    scratch = Path(tempfile.mkdtemp(prefix="percept-stress-srv-"))
    ready_file = scratch / "ready.json"
    stop_file = scratch / "stop"
    log_path = scratch / "server.log"
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    for k, v in (server_cfg.get("env") or {}).items():
        env[k] = str(v)

    variables = {
        "python": sys.executable,
        "repo_root": str(REPO_ROOT),
        "ready_file": str(ready_file),
        "stop_file": str(stop_file),
        "scratch": str(scratch),
        "spec_dir": str(base_dir or REPO_ROOT),
    }
    cmd = _format_cmd(list(server_cfg["command"]), variables)
    cwd = server_cfg.get("cwd")
    cwd_path = Path(cwd.replace("{repo_root}", str(REPO_ROOT))) if cwd else REPO_ROOT
    timeout_s = float(server_cfg.get("ready_timeout_s", 30))

    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    log_handle = log_path.open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd_path),
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
        **kwargs,
    )
    try:
        deadline = time.monotonic() + timeout_s
        url = None
        while time.monotonic() < deadline:
            if ready_file.exists():
                payload = json.loads(ready_file.read_text(encoding="utf-8"))
                url = payload.get("url")
                if url:
                    break
            if proc.poll() is not None:
                log_handle.flush()
                log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
                raise RuntimeError(f"Server exited early (code {proc.returncode}).\nLOG:\n{log_tail}")
            time.sleep(0.1)
        if not url:
            log_handle.flush()
            log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise TimeoutError(f"Server did not write ready URL to {ready_file} within {timeout_s}s.\nLOG:\n{log_tail}")
        yield str(url)
    finally:
        try:
            stop_file.write_text("stop\n", encoding="utf-8")
            proc.wait(timeout=6)
        except (OSError, subprocess.TimeoutExpired):
            pass
        _terminate_proc(proc)
        log_handle.close()
        for _ in range(8):
            try:
                shutil.rmtree(scratch)
                break
            except OSError:
                time.sleep(0.15)


def apply_non_scaling_text_checks(cells: list[dict[str, Any]], severity: str = "fail") -> None:
    """Compare font sizes across root_font_scale=100 and >100 profiles at matching base widths."""
    by_scenario: dict[str, list[dict[str, Any]]] = {}
    for cell in cells:
        if cell.get("status") == "error":
            continue
        by_scenario.setdefault(cell["scenario_id"], []).append(cell)

    for scenario_cells in by_scenario.values():
        baselines: dict[int, dict[str, Any]] = {}
        for cell in scenario_cells:
            vp = cell["viewport"]
            scale = vp.get("root_font_scale", 100)
            base_w = round(vp["width"] * vp.get("zoom", 1))
            if scale == 100 and vp.get("zoom", 1) == 1:
                baselines[base_w] = cell

        for cell in scenario_cells:
            vp = cell["viewport"]
            scale = vp.get("root_font_scale", 100)
            if scale <= 100:
                continue
            base_w = round(vp["width"] * vp.get("zoom", 1))
            base = baselines.get(base_w)
            if not base:
                continue
            base_fonts = base.get("font_samples") or {}
            cur_fonts = cell.get("font_samples") or {}
            common = [k for k in base_fonts if k in cur_fonts and base_fonts[k] > 0]
            if len(common) < 3:
                continue

            factor = scale / 100.0
            min_expected = 0.8 * factor
            scaled = 0
            fixed_examples: list[str] = []
            for key in common:
                ratio = cur_fonts[key] / base_fonts[key]
                if ratio >= min_expected:
                    scaled += 1
                elif len(fixed_examples) < 5:
                    fixed_examples.append(f"{key} ({base_fonts[key]}→{cur_fonts[key]}px)")

            pct_scaled = (scaled / len(common)) * 100.0
            if pct_scaled < 50.0:
                examples_txt = ", ".join(fixed_examples)
                cell["findings"].append({
                    "kind": "non_scaling_text",
                    "severity": severity,
                    "element": "root-font-scaling",
                    "message": (
                        f"Only {pct_scaled:.0f}% ({scaled}/{len(common)}) of text elements scaled "
                        f"at {scale}% root font size (examples: {examples_txt})"
                    ),
                    "value": round(pct_scaled, 1),
                    "threshold": 50.0,
                    "box": None,
                })
                if severity == "fail":
                    cell["status"] = "fail"
                elif cell["status"] == "pass":
                    cell["status"] = "warn"


def summarize_report(report: dict[str, Any]) -> dict[str, Any]:
    cells = report["cells"]
    counts = {"total": len(cells), "pass": 0, "warn": 0, "fail": 0, "error": 0}
    by_kind: dict[str, int] = {}
    for cell in cells:
        st = cell.get("status", "error")
        counts[st] = counts.get(st, 0) + 1
        for f in cell.get("findings", []):
            kind = f["kind"]
            by_kind[kind] = by_kind.get(kind, 0) + 1
    return {"cells": counts, "findings_by_kind": dict(sorted(by_kind.items()))}


def _finding_key(finding: dict[str, Any]) -> tuple[str, str]:
    return (str(finding.get("kind", "")), str(finding.get("element", "")))


def diff_reports(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two stress report dicts and classify regressions, fixes, and new warnings."""
    base_map = {(c["scenario_id"], c["profile_id"]): c for c in baseline.get("cells", [])}
    cur_map = {(c["scenario_id"], c["profile_id"]): c for c in current.get("cells", [])}

    regressions: list[dict[str, Any]] = []
    fixed: list[dict[str, Any]] = []
    new_warnings: list[dict[str, Any]] = []
    unchanged_fails: list[dict[str, Any]] = []

    for cell_key in sorted(set(base_map) | set(cur_map)):
        b_cell = base_map.get(cell_key)
        c_cell = cur_map.get(cell_key)
        if not b_cell or not c_cell:
            continue
        b_fails = {_finding_key(f): f for f in b_cell.get("findings", []) if f.get("severity") == "fail"}
        c_fails = {_finding_key(f): f for f in c_cell.get("findings", []) if f.get("severity") == "fail"}
        b_warns = {_finding_key(f): f for f in b_cell.get("findings", []) if f.get("severity") == "warn"}
        c_warns = {_finding_key(f): f for f in c_cell.get("findings", []) if f.get("severity") == "warn"}

        for fkey, finding in c_fails.items():
            item = {"scenario_id": cell_key[0], "profile_id": cell_key[1], **finding}
            if fkey in b_fails:
                unchanged_fails.append(item)
            else:
                regressions.append(item)
        for fkey, finding in b_fails.items():
            if fkey not in c_fails:
                fixed.append({"scenario_id": cell_key[0], "profile_id": cell_key[1], **finding})
        for fkey, finding in c_warns.items():
            if fkey not in b_warns and fkey not in b_fails:
                new_warnings.append({"scenario_id": cell_key[0], "profile_id": cell_key[1], **finding})

    return {
        "regressions": regressions,
        "fixed": fixed,
        "new_warnings": new_warnings,
        "unchanged_fails": unchanged_fails,
        "counts": {
            "regressions": len(regressions),
            "fixed": len(fixed),
            "new_warnings": len(new_warnings),
            "unchanged_fails": len(unchanged_fails),
        },
    }


def _run_cdp_driver(job: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    job_path = out_dir / "_job.json"
    res_path = out_dir / "_driver_result.json"
    job_path.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")

    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js (v22+) is required on PATH to run cdp_driver.mjs")

    kwargs: dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    proc = subprocess.run(
        [node, str(DRIVER_PATH), "--job", str(job_path), "--out", str(res_path)],
        capture_output=True,
        text=True,
        timeout=600,
        **kwargs,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"CDP driver failed (exit {proc.returncode}).\nSTDOUT: {proc.stdout[-1500:]}\nSTDERR: {proc.stderr[-1500:]}"
        )
    data = json.loads(res_path.read_text(encoding="utf-8"))
    job_path.unlink(missing_ok=True)
    res_path.unlink(missing_ok=True)
    return data


def run_spec(
    spec: dict[str, Any],
    *,
    output_dir: str | Path,
    base_url: str | None = None,
    static_dir: str | Path | None = None,
    spec_dir: Path | None = None,
    profiles_filter: list[str] | None = None,
    scenarios_filter: list[str] | None = None,
    screenshots: str = "fail",
    browser: str | None = None,
    baseline_path: str | Path | None = None,
    non_scaling_severity: str | None = None,
) -> dict[str, Any]:
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    profiles = list(spec["profiles"])
    scenarios = list(spec["scenarios"])
    if profiles_filter:
        wanted = set(profiles_filter)
        profiles = [p for p in profiles if p["id"] in wanted]
    if scenarios_filter:
        wanted = set(scenarios_filter)
        scenarios = [s for s in scenarios if s["id"] in wanted]
    if not profiles or not scenarios:
        raise ValueError("No matching profiles or scenarios selected")

    if base_url:
        ctx = _null_url(base_url)
    elif static_dir:
        ctx = _serve_static(Path(static_dir))
    elif spec.get("server"):
        ctx = _managed_server(spec["server"], base_dir=spec_dir)
    else:
        raise ValueError("Supply --url, --static-dir, or define 'server' in the spec")

    start_ts = datetime.now(timezone.utc).isoformat()
    with ctx as resolved_url:
        job = {
            "base_url": resolved_url,
            "profiles": profiles,
            "scenarios": scenarios,
            "screenshots": screenshots,
            "screenshot_dir": str(out_dir / "screenshots"),
            "browser": browser,
        }
        driver_data = _run_cdp_driver(job, out_dir)

    cells = driver_data["cells"]
    scale_sev = non_scaling_severity or spec.get("non_scaling_text_severity", "fail")
    apply_non_scaling_text_checks(cells, severity=scale_sev)

    report: dict[str, Any] = {
        "schema": "percept.stress.v1",
        "title": spec.get("title", "UI Stress Gate"),
        "app": spec.get("app", "unknown"),
        "timestamp": start_ts,
        "browser_path": driver_data.get("browser_path"),
        "browser_version": driver_data.get("browser_version"),
        "profiles": profiles,
        "scenarios": [{"id": s["id"], "title": s.get("title", s["id"])} for s in scenarios],
        "cells": cells,
    }
    report["summary"] = summarize_report(report)

    if baseline_path:
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
        report["diff"] = diff_reports(baseline, report)

    report_json = out_dir / "report.json"
    report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    html_path = out_dir / "index.html"
    html_path.write_text(render_html(report), encoding="utf-8")
    return report


@contextmanager
def _null_url(url: str):
    yield url


def _print_summary(report: dict[str, Any], out_dir: Path) -> None:
    s = report["summary"]["cells"]
    print(f"\n{report['title']} ({report.get('browser_version') or 'Chromium'})")
    print(f"Cells: {s['total']} total | {s['pass']} pass | {s['warn']} warn | {s['fail']} fail | {s['error']} error")
    if report["summary"]["findings_by_kind"]:
        print("Findings by kind:")
        for kind, count in report["summary"]["findings_by_kind"].items():
            print(f"  {kind:<24} {count}")
    if diff := report.get("diff"):
        dc = diff["counts"]
        print(f"Diff vs baseline: {dc['regressions']} regressions | {dc['fixed']} fixed | {dc['new_warnings']} new warnings")
    print("\nMatrix:")
    for cell in report["cells"]:
        fails = sum(1 for f in cell["findings"] if f["severity"] == "fail")
        warns = sum(1 for f in cell["findings"] if f["severity"] == "warn")
        tag = cell["status"].upper()
        print(f"  [{tag:<5}] {cell['scenario_id']:<20} x {cell['profile_id']:<18} (fail={fails}, warn={warns}, {cell['duration_ms']}ms)")
    print(f"\nReport: {out_dir / 'index.html'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m percept.stress", description="Deterministic UI Stress Gate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List profiles and scenarios in a spec")
    p_list.add_argument("--spec", required=True)

    p_run = sub.add_parser("run", help="Run stress checks and emit report.json + index.html")
    p_run.add_argument("--spec", required=True)
    p_run.add_argument("--output", required=True)
    p_run.add_argument("--url")
    p_run.add_argument("--static-dir")
    p_run.add_argument("--profile", action="append")
    p_run.add_argument("--scenario", action="append")
    p_run.add_argument("--screenshots", choices=("all", "fail", "none"), default="fail")
    p_run.add_argument("--browser")
    p_run.add_argument("--baseline")
    p_run.add_argument("--no-fail-exit", action="store_true")

    p_diff = sub.add_parser("diff", help="Compare two saved report.json files")
    p_diff.add_argument("baseline")
    p_diff.add_argument("current")
    p_diff.add_argument("--output")

    args = parser.parse_args(argv)

    if args.command == "list":
        spec = load_spec(args.spec)
        print("Profiles:")
        for p in spec["profiles"]:
            print(f"  {p['id']:<20} {p['width']}x{p['height']} zoom={p.get('zoom', 1)} text={p.get('root_font_scale', 100)}% mobile={bool(p.get('mobile'))}")
        print("Scenarios:")
        for s in spec["scenarios"]:
            print(f"  {s['id']:<22} {s.get('title', '')}")
        return 0

    if args.command == "diff":
        base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        cur = json.loads(Path(args.current).read_text(encoding="utf-8"))
        diff = diff_reports(base, cur)
        print(json.dumps(diff["counts"], indent=2))
        if args.output:
            out_dir = Path(args.output).resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            merged = {**cur, "diff": diff}
            (out_dir / "diff.json").write_text(json.dumps(diff, indent=2) + "\n", encoding="utf-8")
            (out_dir / "index.html").write_text(render_html(merged), encoding="utf-8")
        return 1 if diff["counts"]["regressions"] > 0 else 0

    spec_path = Path(args.spec).resolve(strict=True)
    spec = load_spec(spec_path)
    report = run_spec(
        spec,
        output_dir=args.output,
        base_url=args.url,
        static_dir=args.static_dir,
        spec_dir=spec_path.parent,
        profiles_filter=args.profile,
        scenarios_filter=args.scenario,
        screenshots=args.screenshots,
        browser=args.browser,
        baseline_path=args.baseline,
    )
    _print_summary(report, Path(args.output).resolve())
    counts = report["summary"]["cells"]
    if args.no_fail_exit:
        return 0
    return 1 if (counts["fail"] > 0 or counts["error"] > 0) else 0
