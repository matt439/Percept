"""Shared safe HTML/JSON embedding and CSS/JS helpers for offline Percept reports."""

from __future__ import annotations

import json
import math
from typing import Any


def _sanitize_json_values(obj: Any) -> Any:
    """Replace non-finite floats (NaN/Infinity) with None so allow_nan=False always succeeds."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize_json_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json_values(v) for v in obj]
    if isinstance(obj, tuple):
        return [_sanitize_json_values(v) for v in obj]
    return obj


def embed_json_script(obj: Any) -> str:
    """Serialize obj safely for embedding inside <script type="application/json">."""
    clean = _sanitize_json_values(obj)
    raw = json.dumps(clean, ensure_ascii=False, allow_nan=False)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


SHARED_BASE_CSS = """  :root {
    --bg: #0f1115;
    --panel: #171a21;
    --panel-2: #1f2430;
    --border: #2c3342;
    --text: #e6eaf2;
    --muted: #98a2b3;
    --pass: #22c55e;
    --warn: #f59e0b;
    --fail: #ef4444;
    --error: #a855f7;
    --accent: #60a5fa;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 24px;
    font: 14px/1.46 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 18px;
  }
  h1 { margin: 0; font-size: 20px; }
  .meta { color: var(--muted); font-size: 12px; }
  .cards {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 18px;
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 14px;
    min-width: 115px;
  }
  .card .num { font-size: 22px; font-weight: 700; }
  .card .lbl { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
  .pass { color: var(--pass); }
  .warn { color: var(--warn); }
  .fail { color: var(--fail); }
  .error { color: var(--error); }
  .badge {
    display: inline-block;
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 4px;
    text-transform: uppercase;
  }
  .badge-pass { background: rgba(34,197,94,.16); color: var(--pass); }
  .badge-warn { background: rgba(245,158,11,.18); color: var(--warn); }
  .badge-fail { background: rgba(239,68,68,.18); color: var(--fail); }
  .badge-error { background: rgba(168,85,247,.2); color: var(--error); }
  .shot-wrap {
    position: relative;
    background: #080a0d;
    border: 1px solid var(--border);
    border-radius: 6px;
    overflow: hidden;
  }
  .shot-wrap img { display: block; width: 100%; height: auto; }
  .shot-wrap svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }
  .shot-missing {
    color: var(--muted);
    padding: 16px;
    border: 1px dashed var(--border);
    border-radius: 6px;
  }"""


SHARED_JS_HELPERS = """  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const safeNum = (v, fallback = 0) => {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  };
  const safeRgb = arr => {
    if (!Array.isArray(arr) || arr.length < 3) return null;
    const nums = arr.slice(0, 3).map(v => Math.max(0, Math.min(255, Math.round(Number(v)))));
    if (nums.some(n => !Number.isFinite(n))) return null;
    return `rgb(${nums.join(',')})`;
  };
  const safeImageSrc = relPath => {
    if (typeof relPath !== 'string' || !relPath.trim()) return null;
    const norm = relPath.replace(/\\\\/g, '/').trim();
    if (norm.startsWith('/') || norm.startsWith('//')) return null;
    const slashIdx = norm.indexOf('/');
    const colonIdx = norm.indexOf(':');
    if (colonIdx !== -1 && (slashIdx === -1 || colonIdx < slashIdx)) return null;
    const parts = norm.split('/').filter(Boolean);
    if (!parts.length || parts.some(p => p === '.' || p === '..')) return null;
    return parts.map(encodeURIComponent).join('/');
  };"""
