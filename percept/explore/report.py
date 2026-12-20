"""Generate a standalone visual storyboard HTML report for percept.explore studies."""

from __future__ import annotations

import html
import json
from typing import Any


def render_explore_html(summary: dict[str, Any]) -> str:
    title = html.escape(str(summary.get("title", "First-Time User Walkthrough")))
    data_json = json.dumps(summary, ensure_ascii=False).replace("</", "<\\/")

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
    --accent: #60a5fa;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 24px;
    font: 14px/1.48 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
  }}
  header {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 16px;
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
    min-width: 120px;
  }}
  .card .num {{ font-size: 22px; font-weight: 700; }}
  .card .lbl {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }}
  .pass {{ color: var(--pass); }}
  .warn {{ color: var(--warn); }}
  .fail {{ color: var(--fail); }}
  .friction-digest {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-left: 4px solid var(--warn);
    border-radius: 8px;
    padding: 14px 16px;
    margin-bottom: 18px;
  }}
  .friction-digest h2 {{ margin: 0 0 8px; font-size: 14px; color: var(--warn); }}
  .friction-item {{
    padding: 6px 0;
    border-top: 1px solid var(--border);
    font-size: 13px;
  }}
  .friction-item:first-of-type {{ border-top: 0; }}
  .friction-link {{
    background: none;
    border: 0;
    color: var(--accent);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
    padding: 0;
  }}
  .tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 14px;
  }}
  .tab {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 12px;
    cursor: pointer;
    font: inherit;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .tab.active {{ border-color: var(--accent); background: #1e283b; }}
  .badge {{
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    text-transform: uppercase;
  }}
  .badge-pass {{ background: rgba(34,197,94,.16); color: var(--pass); }}
  .badge-fail {{ background: rgba(239,68,68,.18); color: var(--fail); }}
  .badge-warn {{ background: rgba(245,158,11,.18); color: var(--warn); }}
  .task-box {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px;
  }}
  .goal-bar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 12px;
    align-items: center;
    margin-bottom: 12px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
  }}
  .goal-text {{ font-size: 15px; font-weight: 600; max-width: 780px; }}
  .nav-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 14px;
  }}
  .nav-btn {{
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--text);
    padding: 6px 12px;
    cursor: pointer;
    font: inherit;
  }}
  .nav-btn:disabled {{ opacity: .45; cursor: not-allowed; }}
  .step-pills {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .pill {{
    background: var(--panel-2);
    border: 1px solid var(--border);
    color: var(--muted);
    border-radius: 4px;
    padding: 3px 8px;
    font-size: 12px;
    cursor: pointer;
  }}
  .pill.active {{ background: var(--accent); color: #09111f; border-color: var(--accent); font-weight: 700; }}
  .pill.has-confusion {{ border-color: var(--warn); color: var(--warn); }}
  .pill.has-confusion.active {{ background: var(--warn); color: #161004; }}
  .pill.no-effect {{ text-decoration: line-through; }}
  .stage {{
    display: grid;
    grid-template-columns: minmax(320px, 1.35fr) minmax(300px, 1fr);
    gap: 18px;
    align-items: start;
  }}
  @media (max-width: 980px) {{
    .stage {{ grid-template-columns: 1fr; }}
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
  .info-card {{
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
    margin-bottom: 10px;
  }}
  .info-card.confusion {{
    border-color: rgba(245,158,11,.55);
    border-left: 4px solid var(--warn);
    background: rgba(245,158,11,.08);
  }}
  .info-card h3 {{
    margin: 0 0 4px;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: .04em;
    color: var(--muted);
  }}
  .info-card.confusion h3 {{ color: var(--warn); }}
  .mono {{
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 12px;
    word-break: break-word;
  }}
  .checks {{ list-style: none; padding: 0; margin: 4px 0 0; }}
  .checks li {{ font-size: 12px; padding: 2px 0; }}
  .action-pill {{
    display: inline-block;
    background: #10203a;
    border: 1px solid #30558f;
    color: var(--accent);
    border-radius: 5px;
    padding: 3px 8px;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 12px;
  }}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <div class="meta" id="meta"></div>
</header>
<section class="cards" id="cards"></section>
<section class="friction-digest" id="friction-digest" hidden></section>
<nav class="tabs" id="tabs"></nav>
<main class="task-box" id="task-box"></main>
<script id="study-data" type="application/json">{data_json}</script>
<script>
(() => {{
  const study = JSON.parse(document.getElementById('study-data').textContent);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));

  document.getElementById('meta').textContent = `Generated ${{study.timestamp || ''}}`;

  const cnt = study.counts || {{}};
  document.getElementById('cards').innerHTML = [
    ['Tasks', cnt.tasks ?? 0, ''],
    ['Verified Pass', cnt.verified_pass ?? 0, 'pass'],
    ['Claimed / Failed', cnt.claimed_but_failed ?? 0, cnt.claimed_but_failed ? 'fail' : ''],
    ['Stuck / Budget', cnt.stuck_or_budget ?? 0, cnt.stuck_or_budget ? 'warn' : ''],
    ['Total Steps', cnt.total_steps ?? 0, ''],
    ['No-Effect Actions', cnt.no_effect_steps ?? 0, cnt.no_effect_steps ? 'warn' : ''],
    ['Confusion Notes', cnt.confusion_notes ?? 0, cnt.confusion_notes ? 'warn' : ''],
  ].map(([lbl, num, cls]) => `<div class="card"><div class="num ${{cls}}">${{num}}</div><div class="lbl">${{lbl}}</div></div>`).join('');

  let curTask = 0;
  let curStep = 0;

  const notes = study.confusion_notes || [];
  if (notes.length) {{
    const digest = document.getElementById('friction-digest');
    digest.hidden = false;
    digest.innerHTML = `<h2>All Friction & Confusion Notes (${{notes.length}})</h2>` + notes.map(n =>
      `<div class="friction-item">`
      + `<button class="friction-link" data-task="${{esc(n.task_id)}}" data-step="${{n.step}}">${{esc(n.task_title)}} · step ${{n.step}}</button>: `
      + `${{esc(n.text)}}</div>`
    ).join('');
    digest.querySelectorAll('.friction-link').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const ti = study.tasks.findIndex(t => t.task_id === btn.dataset.task);
        if (ti >= 0) {{
          curTask = ti;
          curStep = Math.max(0, Number(btn.dataset.step) - 1);
          render();
          document.getElementById('task-box').scrollIntoView({{ behavior: 'smooth', block: 'start' }});
        }}
      }});
    }});
  }}

  function taskBadge(t) {{
    const v = t.evaluation?.verified;
    if (v === true) return ['PASS', 'badge-pass'];
    if (t.claimed_status === 'complete') return ['FALSE PASS', 'badge-fail'];
    return [t.claimed_status === 'stuck' ? 'STUCK' : 'FAIL', 'badge-warn'];
  }}

  function actionSvg(action, vw, vh) {{
    if (!action) return '';
    if (action.type === 'click' || action.type === 'double_click') {{
      const color = '#ef4444';
      return `<circle cx="${{action.x}}" cy="${{action.y}}" r="18" fill="${{color}}28" stroke="${{color}}" stroke-width="2.5"/>`
        + `<circle cx="${{action.x}}" cy="${{action.y}}" r="4" fill="${{color}}"/>`
        + `<line x1="${{action.x - 24}}" y1="${{action.y}}" x2="${{action.x + 24}}" y2="${{action.y}}" stroke="${{color}}" stroke-width="1.5"/>`
        + `<line x1="${{action.x}}" y1="${{action.y - 24}}" x2="${{action.x}}" y2="${{action.y + 24}}" stroke="${{color}}" stroke-width="1.5"/>`;
    }}
    if (action.type === 'hover') {{
      const color = '#f59e0b';
      return `<circle cx="${{action.x}}" cy="${{action.y}}" r="20" fill="${{color}}22" stroke="${{color}}" stroke-width="2.5" stroke-dasharray="5 4"/>`
        + `<circle cx="${{action.x}}" cy="${{action.y}}" r="3.5" fill="${{color}}"/>`;
    }}
    if (action.type === 'scroll') {{
      const x = action.x ?? vw / 2;
      const y = action.y ?? vh / 2;
      const dy = Math.sign(action.dy || 1) * Math.min(120, Math.max(40, Math.abs(action.dy || 200) / 4));
      return `<line x1="${{x}}" y1="${{y}}" x2="${{x}}" y2="${{y + dy}}" stroke="#60a5fa" stroke-width="4" stroke-linecap="round"/>`
        + `<circle cx="${{x}}" cy="${{y + dy}}" r="6" fill="#60a5fa"/>`;
    }}
    return '';
  }}

  function formatAction(a) {{
    if (!a) return 'none';
    if (a.type === 'click' || a.type === 'double_click' || a.type === 'hover') return `${{a.type}}(${{a.x}}, ${{a.y}})`;
    if (a.type === 'type') return `type(${{JSON.stringify(a.text)}}${{a.clear ? ', clear=true' : ''}})`;
    if (a.type === 'key') return `key(${{JSON.stringify(a.key)}})`;
    if (a.type === 'scroll') return `scroll(dy=${{a.dy}} at ${{a.x}},${{a.y}})`;
    if (a.type === 'wait') return `wait(${{a.ms}}ms)`;
    if (a.type === 'stop') return `stop(${{a.status}})`;
    return JSON.stringify(a);
  }}

  function render() {{
    const tasks = study.tasks || [];
    const tabsEl = document.getElementById('tabs');
    if (!tasks.length) {{
      tabsEl.innerHTML = '';
      document.getElementById('task-box').innerHTML = '<p>No task traces found.</p>';
      return;
    }}
    tabsEl.innerHTML = tasks.map((t, i) => {{
      const [label, cls] = taskBadge(t);
      return `<button class="tab ${{i === curTask ? 'active' : ''}}" data-i="${{i}}">`
        + `<span>${{esc(t.task_title || t.task_id)}}</span>`
        + `<span class="badge ${{cls}}">${{label}}</span></button>`;
    }}).join('');
    tabsEl.querySelectorAll('.tab').forEach(btn => {{
      btn.addEventListener('click', () => {{ curTask = Number(btn.dataset.i); curStep = 0; render(); }});
    }});

    const t = tasks[curTask];
    const steps = t.steps || [];
    const step = steps[curStep];
    const vw = t.viewport?.width || 1280;
    const vh = t.viewport?.height || 852;
    const [badgeLbl, badgeCls] = taskBadge(t);
    const checks = t.evaluation?.checks || {{}};
    const checkItems = Object.entries(checks).map(([k, v]) =>
      `<li><span class="${{v ? 'pass' : 'fail'}}">${{v ? '✓' : '✗'}}</span> <span class="mono">${{esc(k)}}</span>: ${{esc(String(v))}}</li>`
    ).join('');

    const pills = steps.map((s, idx) => {{
      const cls = ['pill'];
      if (idx === curStep) cls.push('active');
      if (s.confusion && s.confusion.trim()) cls.push('has-confusion');
      if (s.action?.type !== 'stop' && s.action?.type !== 'wait' && s.receipt?.screen_changed === false) cls.push('no-effect');
      return `<button class="${{cls.join(' ')}}" data-s="${{idx}}">${{s.step}}</button>`;
    }}).join('');

    let stageHtml = '<p>No steps recorded.</p>';
    if (step) {{
      const imgPath = `${{t._dir || t.task_id}}/${{step.screenshot_before}}`;
      const netLines = (step.private?.network || []).map(n => `${{n.method}} ${{n.path}} → ${{n.status}}`);
      const receipt = step.receipt || {{}};
      stageHtml = `<div class="stage">
        <div>
          <div class="shot-wrap">
            <img src="${{esc(imgPath)}}" alt="Step ${{step.step}} before action">
            <svg viewBox="0 0 ${{vw}} ${{vh}}" preserveAspectRatio="none">${{actionSvg(step.action, vw, vh)}}</svg>
          </div>
          <div style="margin-top:8px;font-size:12px;color:var(--muted)">
            Showing screen <strong>before</strong> step ${{step.step}}: <span class="action-pill">${{esc(formatAction(step.action))}}</span>
          </div>
        </div>
        <div>
          <div class="info-card">
            <h3>What the newcomer saw</h3>
            <div>${{esc(step.observation || '(none)')}}</div>
          </div>
          ${{step.confusion && step.confusion.trim() ? `<div class="info-card confusion"><h3>Confusion / Friction</h3><div>${{esc(step.confusion)}}</div></div>` : ''}}
          <div class="info-card">
            <h3>Reasoning</h3>
            <div>${{esc(step.thought || '(none)')}}</div>
          </div>
          <div class="info-card">
            <h3>Action & Outcome</h3>
            <div><span class="action-pill">${{esc(formatAction(step.action))}}</span></div>
            <div style="margin-top:6px;font-size:12px;color:var(--muted)">
              screen_changed: <strong class="${{receipt.screen_changed ? 'pass' : 'warn'}}">${{String(receipt.screen_changed)}}</strong> (${{receipt.change_pct ?? 0}}%) · focused_input: ${{String(receipt.focused_input)}}
            </div>
            ${{step.private?.hit ? `<div style="margin-top:6px;font-size:12px"><span style="color:var(--muted)">Trusted hit target:</span> <span class="mono">${{esc(step.private.hit)}}</span></div>` : ''}}
            ${{netLines.length ? `<div style="margin-top:6px;font-size:12px"><span style="color:var(--muted)">API calls:</span><div class="mono">${{netLines.map(esc).join('<br>')}}</div></div>` : ''}}
            ${{step.private?.error ? `<div class="fail" style="margin-top:6px;font-size:12px">Error: ${{esc(step.private.error)}}</div>` : ''}}
          </div>
          <div class="info-card">
            <h3>Independent Evaluator (claimed: ${{esc(t.claimed_status)}})</h3>
            <div class="mono" style="margin-bottom:4px">verified: <strong class="${{t.evaluation?.verified ? 'pass' : 'fail'}}">${{esc(String(t.evaluation?.verified))}}</strong></div>
            ${{t.claimed_summary ? `<div style="font-size:12px;color:var(--muted);margin-bottom:4px">Summary: ${{esc(t.claimed_summary)}}</div>` : ''}}
            ${{checkItems ? `<ul class="checks">${{checkItems}}</ul>` : ''}}
            ${{t.evaluation?.error ? `<div class="fail" style="font-size:12px">Evaluator error: ${{esc(t.evaluation.error)}}</div>` : ''}}
          </div>
        </div>
      </div>`;
    }}

    document.getElementById('task-box').innerHTML = `
      <div class="goal-bar">
        <div class="goal-text">Goal: ${{esc(t.goal)}}</div>
        <div><span class="badge ${{badgeCls}}">${{badgeLbl}}</span> <span class="meta">${{steps.length}} / ${{t.max_steps}} steps</span></div>
      </div>
      <div class="nav-row">
        <button class="nav-btn" id="prev-btn" ${{curStep <= 0 ? 'disabled' : ''}}>← Prev</button>
        <button class="nav-btn" id="next-btn" ${{curStep >= steps.length - 1 ? 'disabled' : ''}}>Next →</button>
        <div class="step-pills">${{pills}}</div>
      </div>
      ${{stageHtml}}`;

    document.getElementById('prev-btn')?.addEventListener('click', () => {{ if (curStep > 0) {{ curStep--; render(); }} }});
    document.getElementById('next-btn')?.addEventListener('click', () => {{ if (curStep < steps.length - 1) {{ curStep++; render(); }} }});
    document.querySelectorAll('.pill').forEach(p => p.addEventListener('click', () => {{ curStep = Number(p.dataset.s); render(); }}));
  }}

  window.addEventListener('keydown', e => {{
    if (e.key === 'ArrowLeft' && curStep > 0) {{ curStep--; render(); }}
    else if (e.key === 'ArrowRight') {{
      const len = (study.tasks[curTask]?.steps || []).length;
      if (curStep < len - 1) {{ curStep++; render(); }}
    }}
  }});

  render();
}})();
</script>
</body>
</html>
"""
