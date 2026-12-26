"""Generate a standalone HTML report with SVG finding overlays over screenshots."""

from __future__ import annotations

import html
from typing import Any

from percept.shared.html_util import SHARED_BASE_CSS, SHARED_JS_HELPERS, embed_json_script, sanitize_text


def _slim_report_for_html(report: dict[str, Any]) -> dict[str, Any]:
    """Strip unused font_samples and local host browser_path from inline HTML JSON."""
    slim_cells = []
    for cell in report.get("cells") or []:
        if isinstance(cell, dict):
            slim_cells.append({k: v for k, v in cell.items() if k != "font_samples"})
        else:
            slim_cells.append(cell)
    trimmed = {k: v for k, v in report.items() if k != "browser_path"}
    return {**trimmed, "cells": slim_cells}


def render_html(report: dict[str, Any]) -> str:
    raw_title = report.get("title") or "UI Stress Gate"
    title = html.escape(sanitize_text(raw_title))
    data_json = embed_json_script(_slim_report_for_html(report))

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
{SHARED_BASE_CSS}
  .cats {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 18px;
  }}
  .chip {{
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    color: var(--text);
    cursor: pointer;
    font-family: inherit;
  }}
  .chip.active {{
    border-color: var(--accent);
    background: #1e283b;
  }}
  .chip:focus-visible, .shot-toggle:focus-visible, .diff-jump:focus-visible {{
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }}
  .diff-box {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    margin-bottom: 18px;
  }}
  .diff-box details {{ margin-top: 8px; }}
  .diff-box summary {{ cursor: pointer; font-weight: 600; font-size: 13px; }}
  .diff-list {{ list-style: none; padding: 0; margin: 6px 0 0; }}
  .diff-list li {{ padding: 4px 0; border-top: 1px solid var(--border); font-size: 12px; }}
  .diff-list li:first-child {{ border-top: 0; }}
  .diff-jump {{
    background: none;
    border: 0;
    padding: 0;
    color: var(--accent);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
  }}
  .matrix-wrap {{
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--panel);
    margin-bottom: 20px;
  }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{
    border: 1px solid var(--border);
    padding: 8px 10px;
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: var(--panel-2); font-size: 12px; white-space: nowrap; }}
  td.cell-wrap {{ padding: 0; min-width: 118px; }}
  button.cell-trigger {{
    width: 100%;
    height: 100%;
    background: transparent;
    border: 0;
    color: inherit;
    text-align: left;
    padding: 8px 10px;
    cursor: pointer;
    font: inherit;
    transition: background .12s ease;
  }}
  button.cell-trigger:hover {{ background: #232a38; }}
  button.cell-trigger:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  button.cell-trigger.active {{ outline: 2px solid var(--accent); outline-offset: -2px; background: #1e283b; }}
  td.na {{ color: var(--muted); text-align: center; font-size: 12px; }}
  .counts {{ font-size: 11px; color: var(--muted); margin-top: 4px; }}
  #detail {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px;
  }}
  .detail-grid {{
    display: grid;
    grid-template-columns: minmax(280px, 1.15fr) minmax(300px, 1fr);
    gap: 18px;
    align-items: start;
  }}
  @media (max-width: 960px) {{
    .detail-grid {{ grid-template-columns: 1fr; }}
  }}
  .shot-controls {{
    display: flex;
    gap: 6px;
    margin-bottom: 8px;
  }}
  .shot-toggle {{
    background: var(--panel-2);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 12px;
    cursor: pointer;
  }}
  .shot-toggle.active {{ border-color: var(--accent); color: var(--accent); }}
  .metrics {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin: 10px 0 14px;
    font-size: 12px;
    color: var(--muted);
  }}
  .metrics span {{ background: var(--panel-2); padding: 3px 8px; border-radius: 4px; }}
  .finding {{
    border: 1px solid var(--border);
    border-left-width: 4px;
    border-radius: 6px;
    padding: 9px 11px;
    margin-bottom: 8px;
    background: var(--panel-2);
    font-size: 13px;
  }}
  .finding.sev-fail {{ border-left-color: var(--fail); }}
  .finding.sev-warn {{ border-left-color: var(--warn); }}
  .finding.highlighted {{ outline: 2px solid var(--accent); }}
  .finding-head {{ display: flex; justify-content: space-between; gap: 8px; font-weight: 600; }}
  .finding-num {{
    display: inline-block;
    background: #0f172a;
    border: 1px solid var(--border);
    color: var(--accent);
    font-size: 11px;
    border-radius: 4px;
    padding: 0 5px;
    margin-right: 5px;
  }}
  .finding-el {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; color: var(--accent); margin: 3px 0; word-break: break-word; }}
  .finding-msg {{ color: var(--text); font-size: 12px; }}
  .swatch {{
    display: inline-block;
    width: 12px;
    height: 12px;
    border: 1px solid #fff6;
    vertical-align: -2px;
    margin: 0 3px;
    border-radius: 2px;
  }}
</style>
</head>
<body>
<header>
  <h1 id="title">{title}</h1>
  <div class="meta" id="meta"></div>
</header>
<section class="cards" id="summary-cards"></section>
<section class="cats" id="cat-chips"></section>
<section class="diff-box" id="diff-box" hidden></section>
<div class="matrix-wrap"><table id="matrix"></table></div>
<section id="detail"></section>
<script id="report-data" type="application/json">{data_json}</script>
<script>
(() => {{
  const report = JSON.parse(document.getElementById('report-data').textContent) || {{}};
{SHARED_JS_HELPERS}
  const cellKeyOf = (sid, pid) => JSON.stringify([String(sid ?? ''), String(pid ?? '')]);
  const cells = Array.isArray(report.cells) ? report.cells : [];
  const profiles = Array.isArray(report.profiles) ? report.profiles : [];
  const scenarios = Array.isArray(report.scenarios) ? report.scenarios : [];

  document.getElementById('meta').textContent =
    `${{report.app || ''}} · ${{report.browser_version || 'Chromium'}} · ${{report.timestamp || ''}}`;

  // Compute fallback summary counts/byKind directly from cells if report.summary is absent.
  function computeFallbackSummary() {{
    const counts = {{ total: cells.length, pass: 0, warn: 0, fail: 0, error: 0 }};
    const byKind = {{}};
    for (const c of cells) {{
      const st = String(c?.status || 'error');
      counts[st] = (counts[st] || 0) + 1;
      for (const f of (Array.isArray(c?.findings) ? c.findings : [])) {{
        if (f?.kind) byKind[f.kind] = (byKind[f.kind] || 0) + 1;
      }}
    }}
    return {{ cells: counts, findings_by_kind: byKind }};
  }}
  const summary = report.summary || computeFallbackSummary();
  const sc = summary.cells || {{ total: cells.length, pass: 0, warn: 0, fail: 0, error: 0 }};
  document.getElementById('summary-cards').innerHTML = [
    ['Total Cells', safeNum(sc.total), ''],
    ['Pass', safeNum(sc.pass), 'pass'],
    ['Warn', safeNum(sc.warn), 'warn'],
    ['Fail', safeNum(sc.fail), 'fail'],
    ['Error', safeNum(sc.error), 'error'],
  ].map(([lbl, num, cls]) => `<div class="card"><div class="num ${{cls}}">${{num}}</div><div class="lbl">${{esc(lbl)}}</div></div>`).join('');

  let activeKindFilter = null;
  let activeCellKey = null;
  let shotMode = 'before';

  const cellMap = new Map();
  for (const c of cells) cellMap.set(cellKeyOf(c.scenario_id, c.profile_id), c);

  const byKind = summary.findings_by_kind || {{}};
  const chipsEl = document.getElementById('cat-chips');
  function restoreFocus(container, selector) {{
    if (!selector) return;
    container.querySelector(selector)?.focus?.({{ preventScroll: true }});
  }}

  function renderChips(focusSelector = null) {{
    const entries = Object.entries(byKind);
    if (!entries.length) {{ chipsEl.innerHTML = ''; return; }}
    chipsEl.innerHTML = entries
      .map(([k, v]) => `<button type="button" class="chip ${{activeKindFilter === k ? 'active' : ''}}" data-kind="${{esc(k)}}" aria-pressed="${{activeKindFilter === k ? 'true' : 'false'}}"><strong>${{esc(k)}}</strong>: ${{safeNum(v)}}</button>`)
      .join('')
      + (activeKindFilter ? `<button type="button" class="chip" id="clear-kind">Clear filter</button>` : '');
    chipsEl.querySelectorAll('.chip[data-kind]').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const k = btn.dataset.kind;
        activeKindFilter = activeKindFilter === k ? null : k;
        renderChips(`.chip[data-kind="${{CSS.escape(k)}}"]`);
        renderMatrix();
        if (activeCellKey) showCell(cellMap.get(activeCellKey));
      }});
    }});
    document.getElementById('clear-kind')?.addEventListener('click', () => {{
      activeKindFilter = null;
      renderChips('.chip[data-kind]');
      renderMatrix();
      if (activeCellKey) showCell(cellMap.get(activeCellKey));
    }});
    restoreFocus(chipsEl, focusSelector);
  }}

  function renderDiff() {{
    if (!report.diff) return;
    const box = document.getElementById('diff-box');
    const dc = report.diff.counts || {{}};
    box.hidden = false;

    const sectionHtml = (label, cls, items, openByDefault, allowJump = true) => {{
      if (!Array.isArray(items) || !items.length) return '';
      const rows = items.map(it => {{
        const key = cellKeyOf(it.scenario_id, it.profile_id);
        const detail = it.kind ? `${{esc(it.kind)}}: ${{esc(it.message || it.element || '')}}` : esc(it.error || it.status || '');
        const head = (allowJump && cellMap.has(key))
          ? `<button type="button" class="diff-jump" data-key="${{esc(key)}}">${{esc(it.scenario_id)}} × ${{esc(it.profile_id)}}</button>`
          : `<strong>${{esc(it.scenario_id)}} × ${{esc(it.profile_id)}}</strong>`;
        return `<li>${{head}} — ${{detail}}</li>`;
      }}).join('');
      return `<details ${{openByDefault ? 'open' : ''}}><summary class="${{cls}}">${{esc(label)}} (${{items.length}})</summary><ul class="diff-list">${{rows}}</ul></details>`;
    }};

    box.innerHTML = `<div><strong>Baseline Diff:</strong> `
      + `<span class="fail">${{safeNum(dc.regressions)}} regressions</span> · `
      + `<span class="pass">${{safeNum(dc.fixed)}} fixed</span> · `
      + `<span class="warn">${{safeNum(dc.new_warnings)}} new warnings</span> · `
      + `<span style="color:var(--muted)">${{safeNum(dc.unchanged_fails)}} unchanged fails</span>`
      + (dc.added_cells ? ` · <span style="color:var(--accent)">${{safeNum(dc.added_cells)}} added cells</span>` : '')
      + (dc.removed_cells ? ` · <span style="color:var(--muted)">${{safeNum(dc.removed_cells)}} removed cells</span>` : '')
      + (dc.errored_cells ? ` · <span class="error">${{safeNum(dc.errored_cells)}} errored cells</span>` : '')
      + `</div>`
      + sectionHtml('Regressions', 'fail', report.diff.regressions, true)
      + sectionHtml('Fixed', 'pass', report.diff.fixed, false)
      + sectionHtml('New Warnings', 'warn', report.diff.new_warnings, false)
      + sectionHtml('Added Cells', '', report.diff.added_cells, false)
      + sectionHtml('Removed Cells', '', report.diff.removed_cells, false, false)
      + sectionHtml('Errored Cells (not counted as fixed)', 'error', report.diff.errored_cells, true);

    box.querySelectorAll('.diff-jump').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const c = cellMap.get(btn.dataset.key);
        if (c) {{
          activeCellKey = btn.dataset.key;
          shotMode = 'before';
          renderMatrix(`.cell-trigger[data-key="${{CSS.escape(activeCellKey)}}"]`);
          showCell(c);
          document.getElementById('detail').scrollIntoView({{ behavior: 'smooth', block: 'start' }});
        }}
      }});
    }});
  }}

  const table = document.getElementById('matrix');
  function renderMatrix(focusSelector = null) {{
    const head = '<tr><th scope="col">Scenario</th>' + profiles.map(p =>
      `<th scope="col">${{esc(p.label || p.id)}}<div class="counts">${{safeNum(p.width)}}×${{safeNum(p.height)}}${{p.zoom && p.zoom !== 1 ? ' · ' + Math.round(safeNum(p.zoom, 1)*100) + '% zoom' : ''}}${{p.root_font_scale && p.root_font_scale !== 100 ? ' · ' + safeNum(p.root_font_scale, 100) + '% text' : ''}}</div></th>`
    ).join('') + '</tr>';

    let body = '';
    for (const s of scenarios) {{
      body += `<tr><th scope="row">${{esc(s.title || s.id)}}<div class="counts">${{esc(s.id)}}</div></th>`;
      for (const p of profiles) {{
        const key = cellKeyOf(s.id, p.id);
        const c = cellMap.get(key);
        if (!c) {{
          body += '<td class="na">—</td>';
          continue;
        }}
        const fs = Array.isArray(c.findings) ? c.findings : [];
        const fails = fs.filter(f => f.severity === 'fail').length;
        const warns = fs.filter(f => f.severity === 'warn').length;
        const hasMatch = !activeKindFilter || fs.some(f => f.kind === activeKindFilter);
        const isActive = key === activeCellKey;
        const status = String(c.status || 'error');
        body += `<td class="cell-wrap" style="${{hasMatch ? '' : 'opacity:.35'}}">`
          + `<button type="button" class="cell-trigger ${{isActive ? 'active' : ''}}" data-key="${{esc(key)}}" aria-pressed="${{isActive ? 'true' : 'false'}}">`
          + `<span class="badge badge-${{esc(status)}}">${{esc(status)}}</span>`
          + `<div class="counts">${{fails}} fail · ${{warns}} warn · ${{safeNum(c.duration_ms)}}ms</div></button></td>`;
      }}
      body += '</tr>';
    }}
    table.innerHTML = `<thead>${{head}}</thead><tbody>${{body}}</tbody>`;

    table.querySelectorAll('button.cell-trigger').forEach(btn => {{
      btn.addEventListener('click', () => {{
        activeCellKey = btn.dataset.key;
        shotMode = 'before';
        renderMatrix(`.cell-trigger[data-key="${{CSS.escape(activeCellKey)}}"]`);
        showCell(cellMap.get(activeCellKey));
      }});
    }});
    restoreFocus(table, focusSelector);
  }}

  function buildOverlaySvg(findingsWithIdx, vw, vh, mode) {{
    const items = [];
    for (const {{ f, num }} of findingsWithIdx) {{
      const b = f.box;
      if (!b || !Number.isFinite(Number(b.width)) || !Number.isFinite(Number(b.height))) continue;
      if (Number(b.width) <= 0 || Number(b.height) <= 0) continue;
      const isPost = Boolean(f.post_scroll);
      if (mode === 'after' && !isPost) continue;
      // Never draw post_scroll boxes onto the pre-scroll Audit Frame even if screenshot_after is missing.
      if (mode === 'before' && isPost) continue;
      const color = f.severity === 'fail' ? '#f87171' : '#f59e0b';
      const x = safeNum(b.x), y = safeNum(b.y), w = Math.max(2, safeNum(b.width)), h = Math.max(2, safeNum(b.height));
      const offRight = x >= vw, offLeft = x + w <= 0, offBottom = y >= vh, offTop = y + h <= 0;
      if (offRight || offLeft || offBottom || offTop) {{
        const px = Math.max(6, Math.min(vw - 14, x + w / 2));
        const py = Math.max(6, Math.min(vh - 14, y + h / 2));
        items.push(`<circle data-num="${{num}}" cx="${{px}}" cy="${{py}}" r="7" fill="${{color}}" stroke="#0f1115" stroke-width="2" vector-effect="non-scaling-stroke"><title>${{esc(num + '. [offscreen] ' + f.kind + ': ' + f.message)}}</title></circle>`);
      }} else {{
        items.push(`<rect data-num="${{num}}" x="${{x}}" y="${{y}}" width="${{w}}" height="${{h}}" fill="${{color}}22" stroke="${{color}}" stroke-width="2" vector-effect="non-scaling-stroke"><title>${{esc(num + '. ' + f.kind + ': ' + f.message)}}</title></rect>`);
      }}
    }}
    return items.join('');
  }}

  function showCell(c, focusSelector = null) {{
    const detail = document.getElementById('detail');
    if (!c) {{ detail.innerHTML = '<p style="color:var(--muted)">No cells available.</p>'; return; }}
    const vp = c.viewport || {{ width: 1280, height: 800, dpr: 1 }};
    const lvp = c.layout_viewport || vp;
    const vw = Math.max(1, safeNum(lvp.width, 1280));
    const vh = Math.max(1, safeNum(lvp.height, 800));
    const allFindings = Array.isArray(c.findings) ? c.findings : [];
    const indexed = allFindings.map((f, i) => ({{ f, num: i + 1 }}));
    const visibleFindings = activeKindFilter ? indexed.filter(x => x.f.kind === activeKindFilter) : indexed;

    const metrics = [
      `viewport: ${{safeNum(vp.width, vw)}}×${{safeNum(vp.height, vh)}} (dpr ${{safeNum(vp.dpr, 1)}})`,
      `scope: ${{c.scope || 'n/a'}}`,
      `controls: ${{safeNum(c.controls_count)}}`,
      `overflow: ${{safeNum(c.overflow_px)}}px`,
      `contrast_checked: ${{safeNum(c.contrast_checked)}}`,
    ];
    if (c.contrast_truncated) metrics.push(`contrast_truncated: ${{safeNum(c.contrast_candidates_total)}} total`);
    if (c.contrast_unparsed) metrics.push(`contrast_unparsed: ${{safeNum(c.contrast_unparsed)}}`);
    if (c.non_scaling_skipped_reason) metrics.push(`scaling_skipped: ${{c.non_scaling_skipped_reason}}`);
    if (c.action) {{
      metrics.push(`above_fold: ${{c.action.above_fold}}`);
      metrics.push(`scroll_screens: ${{c.action.scroll_screens}}`);
      metrics.push(`centre_hit: ${{c.action.centre_hit}}`);
      metrics.push(`action_verified: ${{c.action.verified}}`);
    }}
    if (c.keyboard) {{
      metrics.push(`tabs_to_target: ${{c.keyboard.tabs_to_target}}`);
      metrics.push(`focus_visible: ${{c.keyboard.focus_visible}}`);
      metrics.push(`focus_restored: ${{c.keyboard.focus_restored}}`);
    }}

    const beforeSrc = safeImageSrc(c.screenshot);
    const afterSrc = safeImageSrc(c.screenshot_after);
    const activeMode = (shotMode === 'after' && afterSrc) ? 'after' : (!beforeSrc && afterSrc ? 'after' : 'before');
    const activeSrc = activeMode === 'after' ? afterSrc : beforeSrc;
    const toggleHtml = (beforeSrc && afterSrc)
      ? `<div class="shot-controls">`
        + `<button type="button" class="shot-toggle ${{activeMode === 'before' ? 'active' : ''}}" data-mode="before" aria-pressed="${{activeMode === 'before' ? 'true' : 'false'}}">Audit Frame</button>`
        + `<button type="button" class="shot-toggle ${{activeMode === 'after' ? 'active' : ''}}" data-mode="after" aria-pressed="${{activeMode === 'after' ? 'true' : 'false'}}">Post-Scroll Frame</button>`
        + `</div>`
      : '';

    const rects = buildOverlaySvg(visibleFindings, vw, vh, activeMode);
    const shotHtml = activeSrc
      ? `${{toggleHtml}}<div class="shot-wrap"><img src="${{esc(activeSrc)}}" alt="Viewport capture" onerror="this.nextElementSibling.style.display='none'"><svg viewBox="0 0 ${{vw}} ${{vh}}" preserveAspectRatio="none">${{rects}}</svg></div>`
      : '<div class="shot-missing">No screenshot saved for this cell.</div>';

    const findingsHtml = visibleFindings.length
      ? visibleFindings.map(({{ f, num }}) => {{
          const fgCss = safeRgb(f.fg);
          const bgCss = safeRgb(f.bg);
          const swatches = (fgCss && bgCss)
            ? ` <span class="swatch" style="background:${{fgCss}}"></span>on<span class="swatch" style="background:${{bgCss}}"></span>`
            : '';
          const postTag = f.post_scroll ? ' <span class="counts">[post-scroll]</span>' : '';
          return `<div class="finding sev-${{esc(f.severity)}}" data-num="${{num}}">`
            + `<div class="finding-head"><span><span class="finding-num">${{num}}</span>${{esc(f.kind)}}${{postTag}}</span><span class="${{esc(f.severity)}}">${{esc(f.severity)}}</span></div>`
            + `<div class="finding-el">${{esc(f.element)}}</div>`
            + `<div class="finding-msg">${{esc(f.message)}}${{swatches}}</div>`
            + `</div>`;
        }}).join('')
      : `<div class="pass">${{activeKindFilter ? 'No matching findings for this filter.' : 'Zero findings in this cell.'}}</div>`;

    detail.innerHTML = `<h2 style="margin:0 0 6px;font-size:16px">${{esc(c.scenario_title || c.scenario_id)}} × ${{esc(c.profile_label || c.profile_id)}}</h2>`
      + `<div class="metrics">${{metrics.map(m => `<span>${{esc(m)}}</span>`).join('')}}</div>`
      + `<div class="detail-grid"><div>${{shotHtml}}</div><div>${{findingsHtml}}</div></div>`;

    const setHighlight = (num, on) => {{
      if (!num) return;
      detail.querySelector(`.finding[data-num="${{CSS.escape(num)}}"]`)?.classList.toggle('highlighted', on);
    }};
    detail.querySelectorAll('.shot-wrap svg [data-num]').forEach(el => {{
      el.addEventListener('mouseenter', () => setHighlight(el.dataset.num, true));
      el.addEventListener('mouseleave', () => setHighlight(el.dataset.num, false));
    }});
    detail.querySelectorAll('.shot-toggle').forEach(btn => {{
      btn.addEventListener('click', () => {{
        shotMode = btn.dataset.mode;
        showCell(c, `.shot-toggle[data-mode="${{CSS.escape(shotMode)}}"]`);
      }});
    }});
    restoreFocus(detail, focusSelector);
  }}

  renderChips();
  renderDiff();
  const initial = cells.find(c => c.status === 'fail' || c.status === 'error') || cells[0];
  if (initial) activeCellKey = cellKeyOf(initial.scenario_id, initial.profile_id);
  renderMatrix();
  showCell(initial || null);
}})();
</script>
</body>
</html>
"""
