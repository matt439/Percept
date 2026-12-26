"""Runner, cross-profile scaling checks, baseline diffing, and CLI."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from percept.shared.process import (
    REPO_ROOT,
    find_node_exe,
    install_sigterm_handler,
    managed_server as _managed_server,
    popen_platform_kwargs,
    read_log_tail,
    resolve_server_ctx,
    serve_static as _serve_static,
    terminate_proc as _terminate_proc,
    validate_stress_spec,
)

from .report import render_html

DRIVER_PATH = Path(__file__).with_name("cdp_driver.mjs")
_LOOPBACK_PORT_RE = re.compile(r"https?://(?:127\.0\.0\.1|localhost|\[::1\]):\d+", re.IGNORECASE)

# Re-exported aliases for callers/tests importing these helpers directly.
__all__ = [
    "DRIVER_PATH",
    "REPO_ROOT",
    "_managed_server",
    "_serve_static",
    "_terminate_proc",
    "load_spec",
    "apply_non_scaling_text_checks",
    "summarize_report",
    "diff_reports",
    "run_spec",
    "main",
]


def load_spec(path: str | Path) -> dict[str, Any]:
    spec_path = Path(path).resolve(strict=True)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    return validate_stress_spec(spec)


def _baseline_width_key(vp: dict[str, Any]) -> tuple[str, int, float]:
    device_kind = "mobile" if vp.get("mobile") else "desktop"
    zoom = round(float(vp.get("zoom") if vp.get("zoom") is not None else 1.0), 2)
    base_w = round(float(vp["width"]))
    return (device_kind, base_w, zoom)


def _lookup_baseline(
    baselines: dict[tuple[str, int, float], dict[str, Any]],
    key: tuple[str, int, float],
) -> dict[str, Any] | None:
    if key in baselines:
        return baselines[key]
    device_kind, base_w, zoom = key
    for delta in (-1, 1):
        cand = baselines.get((device_kind, base_w + delta, zoom))
        if cand is not None:
            return cand
    return None


def apply_non_scaling_text_checks(cells: list[dict[str, Any]], severity: str = "fail") -> None:
    """Compare font sizes across root_font_scale=100 and >100 profiles at matching viewport & zoom."""
    if severity not in ("fail", "warn"):
        raise ValueError(f"non_scaling_text severity must be 'fail' or 'warn', got {severity!r}")

    by_scenario: dict[str, list[dict[str, Any]]] = {}
    for cell in cells:
        if cell.get("status") == "error":
            continue
        by_scenario.setdefault(cell["scenario_id"], []).append(cell)

    for scenario_cells in by_scenario.values():
        baselines: dict[tuple[str, int, float], dict[str, Any]] = {}
        for cell in scenario_cells:
            vp = cell["viewport"]
            scale = vp.get("root_font_scale", 100)
            if scale == 100:
                bkey = _baseline_width_key(vp)
                baselines.setdefault(bkey, cell)

        for cell in scenario_cells:
            vp = cell["viewport"]
            scale = vp.get("root_font_scale", 100)
            if scale <= 100:
                continue
            key = _baseline_width_key(vp)
            base = _lookup_baseline(baselines, key)
            if not base:
                cell["non_scaling_skipped_reason"] = (
                    f"no matching baseline for {key[0]} width ~{key[1]}px at zoom {key[2]}"
                )
                continue
            base_fonts = base.get("font_samples") or {}
            cur_fonts = cell.get("font_samples") or {}
            common = [k for k in base_fonts if k in cur_fonts and base_fonts[k] > 0]
            if len(common) < 3:
                cell["non_scaling_skipped_reason"] = f"only {len(common)} common font samples (need >= 3)"
                continue

            factor = scale / 100.0
            # Require at least 80% of the requested growth delta so 101%-125% scaling cannot false-pass.
            min_expected = 1.0 + 0.8 * (factor - 1.0)
            scaled = 0
            fixed_examples: list[str] = []
            for sample_key in common:
                ratio = cur_fonts[sample_key] / base_fonts[sample_key]
                if ratio >= min_expected:
                    scaled += 1
                elif len(fixed_examples) < 5:
                    fixed_examples.append(f"{sample_key} ({base_fonts[sample_key]}→{cur_fonts[sample_key]}px)")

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
    cells = report.get("cells", [])
    counts = {"total": len(cells), "pass": 0, "warn": 0, "fail": 0, "error": 0}
    by_kind: dict[str, int] = {}
    for cell in cells:
        st = cell.get("status", "error")
        counts[st] = counts.get(st, 0) + 1
        for f in cell.get("findings", []):
            kind = f["kind"]
            by_kind[kind] = by_kind.get(kind, 0) + 1
    return {"cells": counts, "findings_by_kind": dict(sorted(by_kind.items()))}


def _finding_key(finding: dict[str, Any]) -> tuple[str, str, str]:
    kind = str(finding.get("kind", ""))
    element = str(finding.get("element", ""))
    # Differentiate distinct page_error / network entries and focus_not_restored messages,
    # normalizing ephemeral loopback ports so identical errors match across runs.
    if kind in ("page_error", "focus_not_restored"):
        msg = _LOOPBACK_PORT_RE.sub("http://<loopback>", str(finding.get("message", "")))
        sig = hashlib.sha1(msg.encode("utf-8", errors="replace")).hexdigest()[:10]
        return (kind, element, sig)
    return (kind, element, "")


def _index_cell_map(report: Any, label: str) -> dict[tuple[str, str], dict[str, Any]]:
    if not isinstance(report, dict) or not isinstance(report.get("cells"), list):
        raise ValueError(f"Invalid {label} report: expected JSON object with a 'cells' list")
    mapping: dict[tuple[str, str], dict[str, Any]] = {}
    for idx, cell in enumerate(report["cells"]):
        if not isinstance(cell, dict):
            raise ValueError(f"Invalid {label} report: cells[{idx}] must be an object")
        sid = cell.get("scenario_id")
        pid = cell.get("profile_id")
        if not isinstance(sid, str) or not isinstance(pid, str):
            raise ValueError(f"Invalid {label} report: cells[{idx}] requires string 'scenario_id' and 'profile_id'")
        key = (sid, pid)
        if key in mapping:
            raise ValueError(f"Duplicate cell key {key!r} in {label} report")
        mapping[key] = cell
    return mapping


def _group_multiset(findings: list[dict[str, Any]], severity: str) -> dict[tuple[str, str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for f in findings:
        if f.get("severity") != severity:
            continue
        grouped.setdefault(_finding_key(f), []).append(f)
    return grouped


def diff_reports(baseline: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Compare two stress report dicts using multiset matching and explicit cell-status tracking."""
    base_map = _index_cell_map(baseline, "baseline")
    cur_map = _index_cell_map(current, "current")

    regressions: list[dict[str, Any]] = []
    fixed: list[dict[str, Any]] = []
    new_warnings: list[dict[str, Any]] = []
    unchanged_fails: list[dict[str, Any]] = []
    added_cells: list[dict[str, Any]] = []
    removed_cells: list[dict[str, Any]] = []
    errored_cells: list[dict[str, Any]] = []

    for cell_key in sorted(set(base_map) | set(cur_map)):
        b_cell = base_map.get(cell_key)
        c_cell = cur_map.get(cell_key)
        sid, pid = cell_key

        if not b_cell and c_cell:
            added_cells.append({"scenario_id": sid, "profile_id": pid, "status": c_cell.get("status", "unknown")})
            if c_cell.get("status") == "error":
                errored_cells.append({
                    "scenario_id": sid,
                    "profile_id": pid,
                    "error": c_cell.get("error"),
                })
            for f in c_cell.get("findings", []):
                if f.get("severity") == "fail":
                    regressions.append({"scenario_id": sid, "profile_id": pid, **f})
                elif f.get("severity") == "warn":
                    new_warnings.append({"scenario_id": sid, "profile_id": pid, **f})
            continue

        if b_cell and not c_cell:
            removed_cells.append({"scenario_id": sid, "profile_id": pid, "status": b_cell.get("status", "unknown")})
            continue

        assert b_cell is not None and c_cell is not None
        if c_cell.get("status") == "error":
            errored_cells.append({
                "scenario_id": sid,
                "profile_id": pid,
                "error": c_cell.get("error"),
            })
            # Do NOT report baseline failures on a crashed cell as fixed.
            if b_cell.get("status") == "error":
                b_fails = _group_multiset(b_cell.get("findings", []), "fail")
                c_fails = _group_multiset(c_cell.get("findings", []), "fail")
                b_fail_counts = Counter({k: len(v) for k, v in b_fails.items()})
                for fkey, items in c_fails.items():
                    matched = min(len(items), b_fail_counts.get(fkey, 0))
                    for item in items[:matched]:
                        unchanged_fails.append({"scenario_id": sid, "profile_id": pid, **item})
                    for item in items[matched:]:
                        regressions.append({"scenario_id": sid, "profile_id": pid, **item})
            else:
                for f in c_cell.get("findings", []):
                    if f.get("severity") == "fail":
                        regressions.append({"scenario_id": sid, "profile_id": pid, **f})
            for f in c_cell.get("findings", []):
                if f.get("severity") == "warn":
                    new_warnings.append({"scenario_id": sid, "profile_id": pid, **f})
            continue

        b_fails = _group_multiset(b_cell.get("findings", []), "fail")
        c_fails = _group_multiset(c_cell.get("findings", []), "fail")
        b_warns = _group_multiset(b_cell.get("findings", []), "warn")
        c_warns = _group_multiset(c_cell.get("findings", []), "warn")

        b_fail_counts = Counter({k: len(v) for k, v in b_fails.items()})
        c_fail_counts = Counter({k: len(v) for k, v in c_fails.items()})
        b_warn_counts = Counter({k: len(v) for k, v in b_warns.items()})

        for fkey, items in c_fails.items():
            matched = min(len(items), b_fail_counts.get(fkey, 0))
            for item in items[:matched]:
                unchanged_fails.append({"scenario_id": sid, "profile_id": pid, **item})
            for item in items[matched:]:
                regressions.append({"scenario_id": sid, "profile_id": pid, **item})

        for fkey, items in b_fails.items():
            matched = min(len(items), c_fail_counts.get(fkey, 0))
            for item in items[matched:]:
                fixed.append({"scenario_id": sid, "profile_id": pid, **item})

        for fkey, items in c_warns.items():
            # Only credit resolved baseline fails (not still-active ones) when suppressing fail->warn downgrades.
            resolved_fails = max(0, b_fail_counts.get(fkey, 0) - c_fail_counts.get(fkey, 0))
            prior = b_warn_counts.get(fkey, 0) + resolved_fails
            for item in items[prior:]:
                new_warnings.append({"scenario_id": sid, "profile_id": pid, **item})

    return {
        "regressions": regressions,
        "fixed": fixed,
        "new_warnings": new_warnings,
        "unchanged_fails": unchanged_fails,
        "added_cells": added_cells,
        "removed_cells": removed_cells,
        "errored_cells": errored_cells,
        "counts": {
            "regressions": len(regressions),
            "fixed": len(fixed),
            "new_warnings": len(new_warnings),
            "unchanged_fails": len(unchanged_fails),
            "added_cells": len(added_cells),
            "removed_cells": len(removed_cells),
            "errored_cells": len(errored_cells),
        },
    }


def _copy_report_screenshots(report: dict[str, Any], src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """Copy screenshots referenced by report from src_dir into dst_dir so diff HTML stays self-contained."""
    src_root = src_dir.resolve()
    dst_root = dst_dir.resolve()
    copied_cells: list[dict[str, Any]] = []
    for cell in report.get("cells", []):
        new_cell = dict(cell)
        for field in ("screenshot", "screenshot_after"):
            rel = new_cell.get(field)
            if not rel or not isinstance(rel, str):
                new_cell[field] = None
                continue
            try:
                norm = rel.replace("\\", "/").strip()
                if (
                    not norm
                    or norm.startswith("/")
                    or ":" in norm.split("/", 1)[0]
                    or any(part in (".", "..") for part in norm.split("/"))
                ):
                    new_cell[field] = None
                    continue
                src = (src_root / norm).resolve(strict=False)
                dst = (dst_root / norm).resolve(strict=False)
                if (
                    src.is_relative_to(src_root)
                    and dst.is_relative_to(dst_root)
                    and src.is_file()
                ):
                    if src != dst:
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
                    new_cell[field] = dst.relative_to(dst_root).as_posix()
                else:
                    new_cell[field] = None
            except (OSError, ValueError, RuntimeError):
                new_cell[field] = None
        copied_cells.append(new_cell)
    return {**report, "cells": copied_cells}


def _run_cdp_driver(job: dict[str, Any], out_dir: Path, *, timeout_s: float = 600.0) -> dict[str, Any]:
    job_path = out_dir / "_job.json"
    res_path = out_dir / "_driver_result.json"
    log_path = out_dir / "_driver.log"
    res_path.unlink(missing_ok=True)
    job_path.write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")

    node = find_node_exe(min_major=22)
    env = os.environ.copy()
    env["PERCEPT_MANAGED_SESSION"] = "1"
    log_handle = None
    proc: subprocess.Popen[Any] | None = None
    succeeded = False
    try:
        log_handle = log_path.open("wb")
        proc = subprocess.Popen(
            [node, str(DRIVER_PATH), "--job", str(job_path), "--out", str(res_path)],
            env=env,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            **popen_platform_kwargs(new_session=True),
        )
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            log_handle.flush()
            tail = read_log_tail(log_path, limit=2500)
            raise RuntimeError(f"CDP driver timed out after {timeout_s}s.\nLOG:\n{tail}") from exc
        log_handle.flush()
        if proc.returncode != 0:
            tail = read_log_tail(log_path, limit=2500)
            raise RuntimeError(f"CDP driver failed (exit {proc.returncode}).\nLOG:\n{tail}")
        try:
            data = json.loads(res_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            tail = read_log_tail(log_path, limit=2500)
            raise RuntimeError(f"CDP driver produced invalid result JSON: {exc}\nLOG:\n{tail}") from exc
        succeeded = True
        return data
    finally:
        _terminate_proc(proc)
        if log_handle is not None:
            try:
                log_handle.close()
            except OSError:
                pass
        job_path.unlink(missing_ok=True)
        res_path.unlink(missing_ok=True)
        if succeeded:
            log_path.unlink(missing_ok=True)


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
    timeout_s: float = 600.0,
    spa_fallback: bool = False,
) -> dict[str, Any]:
    validate_stress_spec(spec)
    if not math.isfinite(timeout_s) or timeout_s <= 0:
        raise ValueError("--timeout must be a positive finite number")
    out_dir = Path(output_dir).resolve()

    # Load and fully validate baseline BEFORE launching any server or browser.
    baseline_data: dict[str, Any] | None = None
    if baseline_path:
        bpath = Path(baseline_path).resolve(strict=True)
        baseline_data = json.loads(bpath.read_text(encoding="utf-8"))
        _index_cell_map(baseline_data, "baseline")

    profiles = list(spec["profiles"])
    scenarios = list(spec["scenarios"])
    if profiles_filter:
        available_p = {p["id"] for p in profiles}
        unknown_p = sorted(set(profiles_filter) - available_p)
        if unknown_p:
            raise ValueError(f"Unknown --profile ID(s): {', '.join(unknown_p)}")
        wanted = set(profiles_filter)
        profiles = [p for p in profiles if p["id"] in wanted]
    if scenarios_filter:
        available_s = {s["id"] for s in scenarios}
        unknown_s = sorted(set(scenarios_filter) - available_s)
        if unknown_s:
            raise ValueError(f"Unknown --scenario ID(s): {', '.join(unknown_s)}")
        wanted = set(scenarios_filter)
        scenarios = [s for s in scenarios if s["id"] in wanted]
    if not profiles or not scenarios:
        raise ValueError("No matching profiles or scenarios selected")

    # Verify at least one (scenario, profile) cell will actually execute.
    matched_cells = 0
    for s in scenarios:
        for p in profiles:
            dev = "mobile" if p.get("mobile") else "desktop"
            if s.get("devices") is not None and dev not in s["devices"]:
                continue
            if s.get("profiles") is not None and p["id"] not in s["profiles"]:
                continue
            matched_cells += 1
    if matched_cells == 0:
        raise ValueError("Selected profiles and scenarios produce zero runnable cells")

    scale_sev = non_scaling_severity or spec.get("non_scaling_text_severity", "fail")
    if scale_sev not in ("fail", "warn"):
        raise ValueError(f"non_scaling_text severity must be 'fail' or 'warn', got {scale_sev!r}")

    out_dir.mkdir(parents=True, exist_ok=True)
    ctx = resolve_server_ctx(
        spec,
        spec_dir=spec_dir,
        url=base_url,
        static_dir=static_dir,
        spa_fallback=spa_fallback,
    )

    start_ts = datetime.now(timezone.utc).isoformat()
    with ctx as resolved_url:
        job: dict[str, Any] = {
            "base_url": resolved_url,
            "profiles": profiles,
            "scenarios": scenarios,
            "screenshots": screenshots,
            "screenshot_dir": str(out_dir / "screenshots"),
            "browser": browser,
        }
        for key in ("track_origins", "extra_headers", "cookies", "local_storage", "init_js"):
            if spec.get(key) is not None:
                job[key] = spec[key]
        driver_data = _run_cdp_driver(job, out_dir, timeout_s=timeout_s)

    cells = driver_data["cells"]
    apply_non_scaling_text_checks(cells, severity=scale_sev)

    # Prune provisional screenshots for scaled-font cells that remained clean after scaling check.
    for cell in cells:
        provisional = cell.pop("_provisional_screenshot", False)
        if provisional and screenshots == "fail" and cell.get("status") == "pass":
            rel = cell.get("screenshot")
            if isinstance(rel, str):
                try:
                    p = (out_dir / rel).resolve()
                    if p.is_relative_to(out_dir):
                        p.unlink(missing_ok=True)
                except OSError:
                    pass
            cell["screenshot"] = None

    report: dict[str, Any] = {
        "schema": "percept.stress.v1",
        "title": spec.get("title") or "UI Stress Gate",
        "app": spec.get("app", "unknown"),
        "timestamp": start_ts,
        "browser_path": driver_data.get("browser_path"),
        "browser_version": driver_data.get("browser_version"),
        "profiles": profiles,
        "scenarios": [{"id": s["id"], "title": s.get("title", s["id"])} for s in scenarios],
        "cells": cells,
    }
    report["summary"] = summarize_report(report)

    if baseline_data is not None:
        report["diff"] = diff_reports(baseline_data, report)

    report_json = out_dir / "report.json"
    report_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    html_path = out_dir / "index.html"
    html_path.write_text(render_html(report), encoding="utf-8")
    return report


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
        print(
            f"Diff vs baseline: {dc['regressions']} regressions | {dc['fixed']} fixed | "
            f"{dc['new_warnings']} new warnings | {dc.get('added_cells', 0)} added | "
            f"{dc.get('removed_cells', 0)} removed | {dc.get('errored_cells', 0)} errored"
        )
    print("\nMatrix:")
    for cell in report["cells"]:
        fails = sum(1 for f in cell["findings"] if f["severity"] == "fail")
        warns = sum(1 for f in cell["findings"] if f["severity"] == "warn")
        tag = cell["status"].upper()
        skipped = cell.get("non_scaling_skipped_reason")
        note = f"  [scaling skipped: {skipped}]" if skipped else ""
        print(f"  [{tag:<5}] {cell['scenario_id']:<20} x {cell['profile_id']:<18} (fail={fails}, warn={warns}, {cell['duration_ms']}ms){note}")
    print(f"\nReport: {out_dir / 'index.html'}")


def main(argv: list[str] | None = None) -> int:
    install_sigterm_handler()
    parser = argparse.ArgumentParser(prog="python -m percept.stress", description="Deterministic UI Stress Gate")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List profiles and scenarios in a spec")
    p_list.add_argument("--spec", required=True)

    p_run = sub.add_parser("run", help="Run stress checks and emit report.json + index.html")
    p_run.add_argument("--spec", required=True)
    p_run.add_argument("--output", required=True)
    src_grp = p_run.add_mutually_exclusive_group()
    src_grp.add_argument("--url")
    src_grp.add_argument("--static-dir")
    p_run.add_argument("--spa-fallback", action="store_true")
    p_run.add_argument("--profile", action="append")
    p_run.add_argument("--scenario", action="append")
    p_run.add_argument("--screenshots", choices=("all", "fail", "none"), default="fail")
    p_run.add_argument("--browser")
    p_run.add_argument("--baseline")
    p_run.add_argument("--non-scaling-severity", choices=("fail", "warn"))
    p_run.add_argument("--timeout", type=float, default=600.0)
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
            zoom = p.get("zoom") if p.get("zoom") is not None else 1
            text_scale = p.get("root_font_scale") if p.get("root_font_scale") is not None else 100
            print(f"  {p['id']:<20} {p['width']}x{p['height']} zoom={zoom} text={text_scale}% mobile={bool(p.get('mobile'))}")
        print("Scenarios:")
        for s in spec["scenarios"]:
            print(f"  {s['id']:<22} {s.get('title', '')}")
        return 0

    if args.command == "diff":
        base_path = Path(args.baseline).resolve(strict=True)
        cur_path = Path(args.current).resolve(strict=True)
        base = json.loads(base_path.read_text(encoding="utf-8"))
        cur = json.loads(cur_path.read_text(encoding="utf-8"))
        diff = diff_reports(base, cur)
        print(json.dumps(diff["counts"], indent=2))
        if args.output:
            out_dir = Path(args.output).resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            copied_cur = _copy_report_screenshots(cur, cur_path.parent, out_dir)
            merged = {**copied_cur, "diff": diff}
            (out_dir / "diff.json").write_text(json.dumps(diff, indent=2) + "\n", encoding="utf-8")
            (out_dir / "index.html").write_text(render_html(merged), encoding="utf-8")
        return 1 if (diff["counts"]["regressions"] > 0 or diff["counts"]["errored_cells"] > 0) else 0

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
        non_scaling_severity=args.non_scaling_severity,
        timeout_s=args.timeout,
        spa_fallback=args.spa_fallback,
    )
    _print_summary(report, Path(args.output).resolve())
    counts = report["summary"]["cells"]
    if args.no_fail_exit:
        return 0
    return 1 if (counts["fail"] > 0 or counts["error"] > 0) else 0
