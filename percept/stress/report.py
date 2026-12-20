"""Generate a standalone HTML report with SVG finding overlays over screenshots."""

from __future__ import annotations

import html
import json
from typing import Any


def render_html(report: dict[str, Any]) -> str:
    title = html.escape(str(report.get("title", "UI Stress Gate")))
    data_json = json.dumps(report, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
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
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font: 14px/1.45 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    padding: 24px;
  }}
  header {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 18px;
  }}
  h1 {{ margin: 0; font-size: 20px; }}
  .meta {{ color: var(--muted); font-size: 12px; }}
  .cards {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 18px;
  }}
  .card {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 14px;
    min-width: 110px;
  }}
  .card .num {{ font-size: 22px; font-weight: 700; }}
  .card .lbl {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .pass {{ color: var(--pass); }}
  .warn {{ color: var(--warn); }}
  .fail {{ color: var(--fail); }}
  .error {{ color: var(--error); }}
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
  }}
  .diff-box {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px;
    margin-bottom: 18px;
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
  td.cell-btn {{
    cursor: pointer;
    min-width: 115px;
    transition: background .12s ease;
  }}
  td.cell-btn:hover {{ background: #232a38; }}
  td.cell-btn.active {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  td.na {{ color: var(--muted); text-align: center; font-size: 12px; }}
  .badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 4px;
    text-transform: uppercase;
  }}
  .badge-pass {{ background: rgba(34,197,94,.16); color: var(--pass); }}
  .badge-warn {{ background: rgba(245,158,11,.16); color: var(--warn); }}
  .badge-fail {{ background: rgba(239,68,68,.18); color: var(--fail); }}
  .badge-error {{ background: rgba(168,85,247,.2); color: var(--error); }}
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
  .shot-wrap {{
    position: relative;
    background: #080a0d;
    border: 1px solid var(--border);
    border-radius: 6px;
    overflow: hidden;
  }}
  .shot-wrap img {{ display: block; width: 100%; height: auto; }}
  .shot-wrap svg {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
  }}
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
  .finding-head {{ display: flex; justify-content: space-between; gap: 8px; font-weight: 600; }}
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
  const report = JSON.parse(document.getElementById('report-data').textContent);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));

  document.getElementById('meta').textContent =
    `${{report.app || ''}} · ${{report.browser_version || 'Chromium'}} · ${{report.timestamp || ''}}`;

  const sc = report.summary.cells;
  document.getElementById('summary-cards').innerHTML = [
    ['Total Cells', sc.total, ''],
    ['Pass', sc.pass, 'pass'],
    ['Warn', sc.warn, 'warn'],
    ['Fail', sc.fail, 'fail'],
    ['Error', sc.error, 'error'],
  ].map(([lbl, num, cls]) => `<div class="card"><div class="num ${{cls}}">${{num}}</div><div class="lbl">${{lbl}}</div></div>`).join('');

  const byKind = report.summary.findings_by_kind || {{}};
  document.getElementById('cat-chips').innerHTML = Object.entries(byKind)
    .map(([k, v]) => `<span class="chip"><strong>${{esc(k)}}</strong>: ${{v}}</span>`).join('');

  if (report.diff) {{
    const box = document.getElementById('diff-box');
    const dc = report.diff.counts;
    box.hidden = false;
    box.innerHTML = `<strong>Baseline Diff:</strong> `
      + `<span class="fail">${{dc.regressions}} regressions</span> · `
      + `<span class="pass">${{dc.fixed}} fixed</span> · `
      + `<span class="warn">${{dc.new_warnings}} new warnings</span> · `
      + `<span style="color:var(--muted)">${{dc.unchanged_fails}} unchanged fails</span>`;
  }}

  const cellMap = new Map();
  for (const c of report.cells) cellMap.set(`${{c.scenario_id}}||${{c.profile_id}}`, c);

  const table = document.getElementById('matrix');
  let head = '<tr><th>Scenario</th>' + report.profiles.map(p =>
    `<th>${{esc(p.label || p.id)}}<div class="counts">${{p.width}}×${{p.height}}${{p.zoom && p.zoom !== 1 ? ' · ' + Math.round(p.zoom*100) + '% zoom' : ''}}${{p.root_font_scale && p.root_font_scale !== 100 ? ' · ' + p.root_font_scale + '% text' : ''}}</div></th>`
  ).join('') + '</tr>';

  let body = '';
  for (const s of report.scenarios) {{
    body += `<tr><th>${{esc(s.title || s.id)}}<div class="counts">${{esc(s.id)}}</div></th>`;
    for (const p of report.profiles) {{
      const c = cellMap.get(`${{s.id}}||${{p.id}}`);
      if (!c) {{
        body += '<td class="na">—</td>';
        continue;
      }}
      const fails = c.findings.filter(f => f.severity === 'fail').length;
      const warns = c.findings.filter(f => f.severity === 'warn').length;
      body += `<td class="cell-btn" data-key="${{esc(s.id + '||' + p.id)}}">`
        + `<span class="badge badge-${{esc(c.status)}}">${{esc(c.status)}}</span>`
        + `<div class="counts">${{fails}} fail · ${{warns}} warn · ${{c.duration_ms}}ms</div></td>`;
    }}
    body += '</tr>';
  }}
  table.innerHTML = `<thead>${{head}}</thead><tbody>${{body}}</tbody>`;

  function showCell(c) {{
    const detail = document.getElementById('detail');
    if (!c) {{ detail.innerHTML = '<p>No cell selected.</p>'; return; }}
    const vp = c.viewport;
    const metrics = [
      `viewport: ${{vp.width}}×${{vp.height}} (dpr ${{vp.dpr}})`,
      `scope: ${{c.scope || 'n/a'}}`,
      `controls: ${{c.controls_count}}`,
      `overflow: ${{c.overflow_px}}px`,
    ];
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

    const rects = c.findings.filter(f => f.box && f.box.width > 0 && f.box.height > 0).map((f, idx) => {{
      const color = f.severity === 'fail' ? '#ef4444' : '#f59e0b';
      const b = f.box;
      return `<rect x="${{b.x}}" y="${{b.y}}" width="${{Math.max(2, b.width)}}" height="${{Math.max(2, b.height)}}" fill="${{color}}22" stroke="${{color}}" stroke-width="2"><title>${{esc((idx+1) + '. ' + f.kind + ': ' + f.message)}}</title></rect>`;
    }}).join('');

    const shotHtml = c.screenshot
      ? `<div class="shot-wrap"><img src="${{esc(c.screenshot)}}" alt="Viewport capture"><svg viewBox="0 0 ${{vp.width}} ${{vp.height}}" preserveAspectRatio="none">${{rects}}</svg></div>`
      : '<div style="color:var(--muted);padding:16px;border:1px dashed var(--border);border-radius:6px">No screenshot saved for this cell.</div>';

    const findingsHtml = c.findings.length
      ? c.findings.map(f => {{
          const swatches = (f.fg && f.bg)
            ? ` <span class="swatch" style="background:rgb(${{f.fg.join(',')}})"></span>on<span class="swatch" style="background:rgb(${{f.bg.join(',')}})"></span>`
            : '';
          return `<div class="finding sev-${{esc(f.severity)}}">`
            + `<div class="finding-head"><span>${{esc(f.kind)}}</span><span class="${{esc(f.severity)}}">${{esc(f.severity)}}</span></div>`
            + `<div class="finding-el">${{esc(f.element)}}</div>`
            + `<div class="finding-msg">${{esc(f.message)}}${{swatches}}</div>`
            + `</div>`;
        }}).join('')
      : '<div class="pass">Zero findings in this cell.</div>';

    detail.innerHTML = `<h2 style="margin:0 0 6px;font-size:16px">${{esc(c.scenario_title)}} × ${{esc(c.profile_label)}}</h2>`
      + `<div class="metrics">${{metrics.map(m => `<span>${{esc(m)}}</span>`).join('')}}</div>`
      + `<div class="detail-grid"><div>${{shotHtml}}</div><div>${{findingsHtml}}</div></div>`;
  }}

  const btns = [...table.querySelectorAll('td.cell-btn')];
  for (const btn of btns) {{
    btn.addEventListener('click', () => {{
      btns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      showCell(cellMap.get(btn.dataset.key));
    }});
  }}
  const initial = report.cells.find(c => c.status === 'fail' || c.status === 'error') || report.cells[0];
  if (initial) {{
    const key = `${{initial.scenario_id}}||${{initial.profile_id}}`;
    const activeBtn = btns.find(b => b.dataset.key === key);
    if (activeBtn) activeBtn.classList.add('active');
    showCell(initial);
  }}
}})();
</script>
</body>
</html>
"""
