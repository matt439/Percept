"""Generate a standalone visual storyboard HTML report for percept.explore studies."""

from __future__ import annotations

import html
from typing import Any

from percept.shared.html_util import SHARED_BASE_CSS, SHARED_JS_HELPERS, embed_json_script, sanitize_text


def _slim_summary_for_html(summary: dict[str, Any]) -> dict[str, Any]:
    """Keep inline HTML payload responsive by dropping oversized probe blobs when > 4 KB."""
    tasks_out = []
    for task in summary.get("tasks") or []:
        if not isinstance(task, dict):
            tasks_out.append(task)
            continue
        steps_out = []
        for step in task.get("steps") or []:
            if not isinstance(step, dict):
                steps_out.append(step)
                continue
            priv = step.get("private")
            if isinstance(priv, dict) and "probe" in priv and priv["probe"] is not None:
                probe_txt = str(priv["probe"])
                if len(probe_txt) > 4096:
                    step = {**step, "private": {**priv, "probe": probe_txt[:4096] + "…(truncated)"}}
            steps_out.append(step)
        tasks_out.append({**task, "steps": steps_out})
    return {**summary, "tasks": tasks_out}


def render_explore_html(summary: dict[str, Any]) -> str:
    raw_title = summary.get("title") or "First-Time User Walkthrough"
    title = html.escape(sanitize_text(raw_title))
    data_json = embed_json_script(_slim_summary_for_html(summary))

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
{SHARED_BASE_CSS}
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
  .tab:focus-visible, .nav-btn:focus-visible, .pill:focus-visible, .shot-toggle:focus-visible, .friction-link:focus-visible {{
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }}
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
  .shot-controls {{ display: flex; gap: 6px; margin-bottom: 8px; }}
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
  .stage {{
    display: grid;
    grid-template-columns: minmax(320px, 1.35fr) minmax(300px, 1fr);
    gap: 18px;
    align-items: start;
  }}
  @media (max-width: 980px) {{
    .stage {{ grid-template-columns: 1fr; }}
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
  .info-card.page-errors {{
    border-color: rgba(248,113,113,.55);
    border-left: 4px solid var(--fail);
    background: rgba(248,113,113,.08);
  }}
  .info-card h3 {{
    margin: 0 0 4px;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: .04em;
    color: var(--muted);
  }}
  .info-card.confusion h3 {{ color: var(--warn); }}
  .info-card.page-errors h3 {{ color: var(--fail); }}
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
<nav class="tabs" id="tabs" role="tablist" aria-label="Walkthrough tasks"></nav>
<main class="task-box" id="task-box" role="tabpanel"></main>
<script id="study-data" type="application/json">{data_json}</script>
<script>
(() => {{
  const study = JSON.parse(document.getElementById('study-data').textContent) || {{}};
{SHARED_JS_HELPERS}
  const tasks = Array.isArray(study.tasks) ? study.tasks : [];

  document.getElementById('meta').textContent = `Generated ${{study.timestamp || ''}}`;

  const cnt = study.counts || {{}};
  const summaryCards = [
    ['Tasks', safeNum(cnt.tasks, tasks.length), ''],
    ['Verified Pass', safeNum(cnt.verified_pass), 'pass'],
    ['Claimed / Failed', safeNum(cnt.claimed_but_failed), cnt.claimed_but_failed ? 'fail' : ''],
    ['Stuck / Budget', safeNum(cnt.stuck_or_budget), cnt.stuck_or_budget ? 'warn' : ''],
    ['Total Steps', safeNum(cnt.total_steps), ''],
    ['No-Effect Actions', safeNum(cnt.no_effect_steps), cnt.no_effect_steps ? 'warn' : ''],
    ['Confusion Notes', safeNum(cnt.confusion_notes), cnt.confusion_notes ? 'warn' : ''],
  ];
  if (cnt.unverified) summaryCards.push(['Unverified', safeNum(cnt.unverified), 'warn']);
  if (cnt.eval_errors) summaryCards.push(['Eval Errors', safeNum(cnt.eval_errors), 'error']);
  if (cnt.task_errors) summaryCards.push(['Task Errors', safeNum(cnt.task_errors), 'error']);
  document.getElementById('cards').innerHTML = summaryCards
    .map(([lbl, num, cls]) => `<div class="card"><div class="num ${{cls}}">${{num}}</div><div class="lbl">${{esc(lbl)}}</div></div>`).join('');

  let curTask = 0;
  let curStep = 0;
  let shotMode = 'before';

  const strictNum = v => {{
    if (v === null || v === undefined || typeof v === 'boolean') return null;
    if (typeof v === 'string' && v.trim() === '') return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }};

  function taskBadge(t) {{
    if (t.claimed_status === 'error' || t.error) return ['ERROR', 'badge-error'];
    if (t.evaluation?.error) return ['EVAL ERROR', 'badge-error'];
    const v = t.evaluation?.verified;
    if (v === true) return ['PASS', 'badge-pass'];
    if (v === null || v === undefined) return ['UNVERIFIED', 'badge-warn'];
    if (t.claimed_status === 'complete') return ['FALSE PASS', 'badge-fail'];
    if (t.claimed_status === 'budget_exhausted') return ['BUDGET', 'badge-warn'];
    if (t.claimed_status === 'stuck') return ['STUCK', 'badge-warn'];
    return ['FAIL', 'badge-warn'];
  }}

  const notes = Array.isArray(study.confusion_notes) ? study.confusion_notes : [];
  if (notes.length) {{
    const digest = document.getElementById('friction-digest');
    digest.hidden = false;
    digest.innerHTML = `<h2>All Friction &amp; Confusion Notes (${{notes.length}})</h2>` + notes.map(n =>
      `<div class="friction-item">`
      + `<button type="button" class="friction-link" data-dir="${{esc(n.task_dir || '')}}" data-task="${{esc(n.task_id)}}" data-step="${{safeNum(n.step, 1)}}">${{esc(n.task_title || n.task_id)}} · step ${{safeNum(n.step, 1)}}</button>: `
      + `${{esc(n.text)}}</div>`
    ).join('');
    digest.querySelectorAll('.friction-link').forEach(btn => {{
      btn.addEventListener('click', () => {{
        let ti = -1;
        if (btn.dataset.dir) ti = tasks.findIndex(t => (t._dir || '') === btn.dataset.dir);
        if (ti < 0) ti = tasks.findIndex(t => t.task_id === btn.dataset.task);
        if (ti >= 0) {{
          curTask = ti;
          const tSteps = Array.isArray(tasks[ti].steps) ? tasks[ti].steps : [];
          const wantStep = Number(btn.dataset.step);
          const si = tSteps.findIndex(s => Number(s.step) === wantStep);
          curStep = si >= 0 ? si : Math.max(0, Math.min(tSteps.length - 1, wantStep - 1));
          shotMode = 'before';
          render(`.pill[data-s="${{curStep}}"]`);
          document.getElementById('task-box').scrollIntoView({{ behavior: 'smooth', block: 'start' }});
        }}
      }});
    }});
  }}

  function actionSvg(action, vw, vh) {{
    if (!action) return '';
    if (action.type === 'click' || action.type === 'double_click') {{
      const x = strictNum(action.x), y = strictNum(action.y);
      if (x === null || y === null) return '';
      const color = '#f87171';
      const extra = action.type === 'double_click'
        ? `<circle cx="${{x}}" cy="${{y}}" r="26" fill="none" stroke="${{color}}" stroke-width="2" stroke-dasharray="4 3"/>`
        : '';
      return extra
        + `<circle cx="${{x}}" cy="${{y}}" r="18" fill="${{color}}28" stroke="${{color}}" stroke-width="2.5"/>`
        + `<circle cx="${{x}}" cy="${{y}}" r="4" fill="${{color}}"/>`
        + `<line x1="${{x - 24}}" y1="${{y}}" x2="${{x + 24}}" y2="${{y}}" stroke="${{color}}" stroke-width="1.5"/>`
        + `<line x1="${{x}}" y1="${{y - 24}}" x2="${{x}}" y2="${{y + 24}}" stroke="${{color}}" stroke-width="1.5"/>`;
    }}
    if (action.type === 'hover') {{
      const x = strictNum(action.x), y = strictNum(action.y);
      if (x === null || y === null) return '';
      const color = '#f59e0b';
      return `<circle cx="${{x}}" cy="${{y}}" r="20" fill="${{color}}22" stroke="${{color}}" stroke-width="2.5" stroke-dasharray="5 4"/>`
        + `<circle cx="${{x}}" cy="${{y}}" r="3.5" fill="${{color}}"/>`;
    }}
    if (action.type === 'scroll') {{
      const rawX = action.x === undefined ? vw / 2 : strictNum(action.x);
      const rawY = action.y === undefined ? vh / 2 : strictNum(action.y);
      const rawDy = strictNum(action.dy);
      if (rawX === null || rawY === null || rawDy === null) return '';
      const x = Math.max(6, Math.min(vw - 6, rawX));
      const y = Math.max(6, Math.min(vh - 6, rawY));
      if (rawDy === 0) {{
        return `<circle cx="${{x}}" cy="${{y}}" r="8" fill="#60a5fa33" stroke="#60a5fa" stroke-width="2"/>`;
      }}
      const delta = Math.sign(rawDy) * Math.min(120, Math.max(40, Math.abs(rawDy) / 4));
      const y2 = Math.max(6, Math.min(vh - 6, y + delta));
      return `<line x1="${{x}}" y1="${{y}}" x2="${{x}}" y2="${{y2}}" stroke="#60a5fa" stroke-width="4" stroke-linecap="round"/>`
        + `<circle cx="${{x}}" cy="${{y2}}" r="6" fill="#60a5fa"/>`;
    }}
    return '';
  }}

  function formatAction(a) {{
    if (!a || !a.type) return 'none';
    const fmtCoord = (x, y) => {{
      const nx = strictNum(x), ny = strictNum(y);
      return (nx !== null && ny !== null) ? `${{nx}}, ${{ny}}` : 'invalid';
    }};
    const reqNote = (a.requested && typeof a.requested === 'object')
      ? ` [requested ${{fmtCoord(a.requested.x, a.requested.y)}}]`
      : '';
    if (a.type === 'click' || a.type === 'double_click' || a.type === 'hover') {{
      return `${{a.type}}(${{fmtCoord(a.x, a.y)}})${{reqNote}}`;
    }}
    if (a.type === 'type') return `type(${{JSON.stringify(a.text ?? '')}}${{a.clear ? ', clear=true' : ''}})`;
    if (a.type === 'key') return `key(${{JSON.stringify(a.key ?? '')}})`;
    if (a.type === 'scroll') {{
      const dy = strictNum(a.dy);
      return `scroll(dy=${{dy !== null ? dy : 'invalid'}} at ${{fmtCoord(a.x, a.y)}})${{reqNote}}`;
    }}
    if (a.type === 'wait') {{
      const ms = strictNum(a.ms);
      return `wait(${{ms !== null ? ms + 'ms' : 'invalid'}})`;
    }}
    if (a.type === 'stop') return `stop(${{a.status ?? 'stuck'}})`;
    return JSON.stringify(a);
  }}

  function render(focusTargetSelector = null) {{
    const tabsEl = document.getElementById('tabs');
    const taskBox = document.getElementById('task-box');
    if (!tasks.length) {{
      tabsEl.innerHTML = '';
      taskBox.removeAttribute('aria-labelledby');
      taskBox.innerHTML = '<p>No task traces found.</p>';
      return;
    }}
    tabsEl.innerHTML = tasks.map((t, i) => {{
      const [label, cls] = taskBadge(t);
      const peCount = Array.isArray(t.page_errors) ? t.page_errors.length : 0;
      const peBadge = peCount ? ` <span class="badge badge-fail" title="${{peCount}} page error(s)">${{peCount}} err</span>` : '';
      const active = i === curTask;
      return `<button type="button" role="tab" id="tab-${{i}}" aria-controls="task-box" tabindex="${{active ? '0' : '-1'}}" aria-selected="${{active ? 'true' : 'false'}}" class="tab ${{active ? 'active' : ''}}" data-i="${{i}}">`
        + `<span>${{esc(t.task_title || t.task_id)}}</span>`
        + `<span class="badge ${{cls}}">${{esc(label)}}</span>${{peBadge}}</button>`;
    }}).join('');
    tabsEl.querySelectorAll('.tab').forEach(btn => {{
      btn.addEventListener('click', () => {{
        curTask = Number(btn.dataset.i);
        curStep = 0;
        shotMode = 'before';
        render(`.tab[data-i="${{curTask}}"]`);
      }});
    }});
    taskBox.setAttribute('aria-labelledby', `tab-${{curTask}}`);

    const t = tasks[curTask];
    const steps = Array.isArray(t.steps) ? t.steps : [];
    const step = steps[curStep];
    const vw = Math.max(1, safeNum(t.viewport?.width, 1280));
    const vh = Math.max(1, safeNum(t.viewport?.height, 852));
    const [badgeLbl, badgeCls] = taskBadge(t);
    const checks = (t.evaluation?.checks && typeof t.evaluation.checks === 'object') ? t.evaluation.checks : {{}};
    const checkItems = Object.entries(checks).map(([k, v]) =>
      `<li><span class="${{v ? 'pass' : 'fail'}}">${{v ? '✓' : '✗'}}</span> <span class="mono">${{esc(k)}}</span>: ${{esc(String(v))}}</li>`
    ).join('');
    const pageErrors = Array.isArray(t.page_errors) ? t.page_errors : [];
    const pageErrorsHtml = pageErrors.length
      ? `<div class="info-card page-errors"><h3>Page Errors (${{pageErrors.length}})</h3><div class="mono">${{pageErrors.map(esc).join('<br>')}}</div></div>`
      : '';
    const taskErrorHtml = t.error
      ? `<div class="info-card page-errors"><h3>Task Error</h3><div class="mono">${{esc(t.error)}}</div></div>`
      : '';
    const verifiedVal = t.evaluation?.verified;
    const verifiedCls = verifiedVal === true ? 'pass' : (verifiedVal === null || verifiedVal === undefined ? 'warn' : 'fail');
    const evalCardHtml = `<div class="info-card">
      <h3>Independent Evaluator (claimed: ${{esc(t.claimed_status)}})</h3>
      <div class="mono" style="margin-bottom:4px">verified: <strong class="${{verifiedCls}}">${{esc(String(verifiedVal))}}</strong></div>
      ${{t.claimed_summary ? `<div style="font-size:12px;color:var(--muted);margin-bottom:4px">Summary: ${{esc(t.claimed_summary)}}</div>` : ''}}
      ${{checkItems ? `<ul class="checks">${{checkItems}}</ul>` : ''}}
      ${{t.evaluation?.error ? `<div class="fail" style="font-size:12px">Evaluator error: ${{esc(t.evaluation.error)}}</div>` : ''}}
    </div>`;

    const pills = steps.map((s, idx) => {{
      const cls = ['pill'];
      const notesArr = [];
      if (idx === curStep) cls.push('active');
      if (s.confusion && s.confusion.trim()) {{ cls.push('has-confusion'); notesArr.push('has confusion'); }}
      if (s.action?.type !== 'stop' && s.action?.type !== 'wait' && s.receipt?.screen_changed === false) {{
        cls.push('no-effect');
        notesArr.push('no screen change');
      }}
      const label = `Step ${{safeNum(s.step, idx + 1)}}${{notesArr.length ? ' (' + notesArr.join(', ') + ')' : ''}}`;
      return `<button type="button" class="${{cls.join(' ')}}" data-s="${{idx}}" aria-label="${{esc(label)}}" ${{idx === curStep ? 'aria-current="step"' : ''}}>${{safeNum(s.step, idx + 1)}}</button>`;
    }}).join('');

    const navRowHtml = steps.length
      ? `<div class="nav-row">
          <button type="button" class="nav-btn" id="prev-btn" ${{curStep <= 0 ? 'disabled' : ''}}>← Prev</button>
          <button type="button" class="nav-btn" id="next-btn" ${{curStep >= steps.length - 1 ? 'disabled' : ''}}>Next →</button>
          <div class="step-pills">${{pills}}</div>
        </div>`
      : '';

    let stageHtml = `${{taskErrorHtml}}${{pageErrorsHtml}}${{evalCardHtml}}<p style="color:var(--muted)">No steps recorded.</p>`;
    if (step) {{
      const taskFolder = t._dir || t.task_id;
      const beforeSrc = step.screenshot_before ? safeImageSrc(`${{taskFolder}}/${{step.screenshot_before}}`) : null;
      const afterSrc = (step.screenshot_after && step.screenshot_after !== step.screenshot_before)
        ? safeImageSrc(`${{taskFolder}}/${{step.screenshot_after}}`)
        : null;
      const showAfter = shotMode === 'after' && Boolean(afterSrc);
      const activeSrc = showAfter ? afterSrc : beforeSrc;
      const toggleHtml = (beforeSrc && afterSrc)
        ? `<div class="shot-controls">`
          + `<button type="button" class="shot-toggle ${{!showAfter ? 'active' : ''}}" data-mode="before" aria-pressed="${{!showAfter ? 'true' : 'false'}}">Before Action</button>`
          + `<button type="button" class="shot-toggle ${{showAfter ? 'active' : ''}}" data-mode="after" aria-pressed="${{showAfter ? 'true' : 'false'}}">After Action</button>`
          + `</div>`
        : '';

      const shotHtml = activeSrc
        ? `${{toggleHtml}}<div class="shot-wrap"><img src="${{esc(activeSrc)}}" alt="Step ${{safeNum(step.step, curStep + 1)}} ${{showAfter ? 'after' : 'before'}} action" onerror="this.nextElementSibling.style.display='none'"><svg viewBox="0 0 ${{vw}} ${{vh}}" preserveAspectRatio="none">${{showAfter ? '' : actionSvg(step.action, vw, vh)}}</svg></div>`
        : '<div class="shot-missing">Screenshot unavailable for this step.</div>';

      const netLines = (step.private?.network || []).map(n => `${{n.method}} ${{n.origin ? n.origin : ''}}${{n.path}} → ${{n.status}}${{n.error ? ' (' + n.error + ')' : ''}}`);
      const receipt = step.receipt || {{}};
      const appliedWarn = receipt.action_applied === false
        ? `<span class="fail"> · action_applied: false</span>`
        : '';

      stageHtml = `<div class="stage">
        <div>
          ${{shotHtml}}
          <div style="margin-top:8px;font-size:12px;color:var(--muted)">
            Showing screen <strong>${{showAfter ? 'after' : 'before'}}</strong> step ${{safeNum(step.step, curStep + 1)}}: <span class="action-pill">${{esc(formatAction(step.action))}}</span>
          </div>
        </div>
        <div>
          ${{taskErrorHtml}}
          ${{pageErrorsHtml}}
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
            <h3>Action &amp; Outcome</h3>
            <div><span class="action-pill">${{esc(formatAction(step.action))}}</span></div>
            <div style="margin-top:6px;font-size:12px;color:var(--muted)">
              screen_changed: <strong class="${{receipt.screen_changed ? 'pass' : 'warn'}}">${{esc(String(receipt.screen_changed))}}</strong> (${{safeNum(receipt.change_pct)}}%) · focused_input: ${{esc(String(receipt.focused_input))}}${{appliedWarn}}
            </div>
            ${{step.private?.hit ? `<div style="margin-top:6px;font-size:12px"><span style="color:var(--muted)">Trusted hit target:</span> <span class="mono">${{esc(step.private.hit)}}</span></div>` : ''}}
            ${{netLines.length ? `<div style="margin-top:6px;font-size:12px"><span style="color:var(--muted)">API calls:</span><div class="mono">${{netLines.map(esc).join('<br>')}}</div></div>` : ''}}
            ${{step.private?.error ? `<div class="fail" style="margin-top:6px;font-size:12px">Error: ${{esc(step.private.error)}}</div>` : ''}}
          </div>
          ${{evalCardHtml}}
        </div>
      </div>`;
    }}

    taskBox.innerHTML = `
      <div class="goal-bar">
        <div class="goal-text">Goal: ${{esc(t.goal)}}</div>
        <div><span class="badge ${{badgeCls}}">${{esc(badgeLbl)}}</span> <span class="meta">${{steps.length}} / ${{safeNum(t.max_steps)}} steps</span></div>
      </div>
      ${{navRowHtml}}
      ${{stageHtml}}`;

    document.getElementById('prev-btn')?.addEventListener('click', () => {{
      if (curStep > 0) {{
        curStep--;
        shotMode = 'before';
        render(curStep === 0 && steps.length > 1 ? '#next-btn' : '#prev-btn');
      }}
    }});
    document.getElementById('next-btn')?.addEventListener('click', () => {{
      if (curStep < steps.length - 1) {{
        curStep++;
        shotMode = 'before';
        render(curStep === steps.length - 1 && steps.length > 1 ? '#prev-btn' : '#next-btn');
      }}
    }});
    document.querySelectorAll('.pill').forEach(p => p.addEventListener('click', () => {{
      curStep = Number(p.dataset.s);
      shotMode = 'before';
      render(`.pill[data-s="${{curStep}}"]`);
    }}));
    document.querySelectorAll('.shot-toggle').forEach(btn => btn.addEventListener('click', () => {{
      shotMode = btn.dataset.mode;
      render(`.shot-toggle[data-mode="${{shotMode}}"]`);
    }}));

    if (focusTargetSelector) {{
      document.querySelector(focusTargetSelector)?.focus?.({{ preventScroll: true }});
    }}
  }}

  window.addEventListener('keydown', e => {{
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    const target = e.target;
    const tag = target?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable) return;

    // WAI-ARIA tablist keyboard navigation when focus is on a tab.
    if (target?.getAttribute?.('role') === 'tab' && tasks.length) {{
      let nextTask = curTask;
      if (e.key === 'ArrowLeft') nextTask = (curTask - 1 + tasks.length) % tasks.length;
      else if (e.key === 'ArrowRight') nextTask = (curTask + 1) % tasks.length;
      else if (e.key === 'Home') nextTask = 0;
      else if (e.key === 'End') nextTask = tasks.length - 1;
      else return;
      e.preventDefault();
      curTask = nextTask;
      curStep = 0;
      shotMode = 'before';
      render(`.tab[data-i="${{curTask}}"]`);
      return;
    }}

    const active = document.activeElement;
    const restoreSel = active?.id
      ? `#${{CSS.escape(active.id)}}`
      : active?.classList?.contains('pill')
        ? '.pill.active'
        : active?.classList?.contains('shot-toggle')
          ? `.shot-toggle[data-mode="${{CSS.escape(shotMode)}}"]`
          : null;

    if (e.key === 'ArrowLeft' && curStep > 0) {{
      e.preventDefault();
      curStep--;
      shotMode = 'before';
      const targetSel = (restoreSel === '#prev-btn' && curStep === 0) ? '#next-btn' : restoreSel;
      render(targetSel);
    }} else if (e.key === 'ArrowRight') {{
      const len = (tasks[curTask]?.steps || []).length;
      if (curStep < len - 1) {{
        e.preventDefault();
        curStep++;
        shotMode = 'before';
        const targetSel = (restoreSel === '#next-btn' && curStep === len - 1) ? '#prev-btn' : restoreSel;
        render(targetSel);
      }}
    }}
  }});

  render();
}})();
</script>
</body>
</html>
"""
