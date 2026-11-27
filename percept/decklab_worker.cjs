'use strict';
// Trusted browser smoke-test/evidence producer; not an unrestricted persona.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { run } = require('./common.js');

async function snapshot(page) {
  // Explicitly scoped to the scenario; this is private extraction evidence.
  return page.evaluate(() => {
    const root = document.querySelector('dialog[open]') || document.querySelector('#main');
    const tree = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const text = [];
    const inside = r => r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0
      && r.right <= innerWidth && r.bottom <= innerHeight;
    const rect = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    for (let n; (n = tree.nextNode());) {
      const el = n.parentElement;
      if (el.closest('script, style, noscript') || el.getAttribute('aria-hidden') === 'true') continue;
      if (el.checkVisibility && !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
      const style = getComputedStyle(el);
      if (style.visibility !== 'visible' || +style.opacity === 0) continue;
      let segment = [];
      const flush = () => {
        if (segment.length) text.push({font_css_px:parseFloat(style.fontSize),
          fg:style.color, own_bg:style.backgroundColor, resolved_contrast:null, words:segment});
        segment = [];
      };
      for (const word of n.textContent.matchAll(/\S+/gu)) {
        const range = document.createRange();
        range.setStart(n, word.index);
        range.setEnd(n, word.index + word[0].length);
        const rs = [...range.getClientRects()];
        if (rs.length !== 1 || !inside(rs[0])) { flush(); continue; }
        const r = rs[0];
        const top = document.elementFromPoint(r.x + r.width/2, r.y + r.height/2);
        if (!top || !(el === top || el.contains(top))) { flush(); continue; }
        segment.push({text:word[0], box:rect(r)});
      }
      flush();
    }
    const controls = [...document.querySelectorAll('button')].filter(b => {
      if (document.querySelector('dialog[open]') && !root.contains(b)) return false;
      const r = b.getBoundingClientRect();
      if (!inside(r)) return false;
      return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
    }).map(b => ({bounds:rect(b.getBoundingClientRect()), label:b.innerText.trim(), disabled:b.disabled}));
    return {width:innerWidth, height:innerHeight, dpr:devicePixelRatio,
      scope:root.tagName === 'DIALOG' ? 'open dialog' : 'main', text, controls};
  });
}

function editorState(page) {
  return page.evaluate(() => ({
    title: editor.title ?? document.querySelector('#main input[type=text]')?.value ?? null,
    lists: JSON.parse(JSON.stringify(editor.lists)),
    saving: !!editor.saving,
    dialog_open: !!document.querySelector('dialog[open]'),
  }));
}

async function policyRun(review, page, mode, before, capture) {
  const env = {...process.env, PYTHONUTF8:'1'};
  delete env.PYTHONPATH;
  delete env.PYTHONNOUSERSITE;
  const child = spawn(process.env.PERCEPT_PYTHON, ['-m','percept.browser_policy',mode], {
    cwd:process.env.PERCEPT_ROOT, env, stdio:['pipe','pipe','pipe'], windowsHide:true,
  });
  const exited = new Promise(resolve => {
    child.once('error', () => resolve(-1));
    child.once('close', code => resolve(code));
  });
  let childError = '';
  child.stderr.setEncoding('utf8');
  child.stderr.on('data', d => { childError = (childError+d).slice(-1600); });
  child.stdin.on('error', () => {});
  const rl = createInterface(child.stdout);
  const timer = setTimeout(() => child.kill(), 50000);
  let applied = false, result = null, current = null;
  let n = 0;
  const reply = (v) => child.stdin.write(JSON.stringify({ok:true,value:v})+'\n');
  try {
    for await (const line of rl) {
      review.checkCancelled();
      assert(++n <= 125 && line.length < 1_500_000, 'Policy protocol limit');
      const req = JSON.parse(line);
      if (req.operation === 'capture') {
        current = await snapshot(page);
        reply(current);
      } else if (req.operation === 'click') {
        assert(Number.isFinite(req.x) && Number.isFinite(req.y) && current
          && req.x >= 0 && req.y >= 0 && req.x < current.width && req.y < current.height);
        await page.mouse.click(req.x,req.y);
        const state = await editorState(page);
        const next = await snapshot(page);
        const changed = JSON.stringify(next) !== JSON.stringify(current);
        current = next;
        if (!applied && state.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
          && state.lists.Deck?.[0]?.name === 'Llanowar Elves' && !state.dialog_open) {
          applied = true;
          await capture('applied');
        }
        reply({changed, scene: next});
      } else if (req.operation === 'evaluate') {
        const after = await editorState(page);
        const restored = applied && JSON.stringify(before) === JSON.stringify(after);
        const answerCorrect = req.answer === 98;
        if (restored) await capture('restored');
        reply({applied, restored, answer_correct:answerCorrect,
          verified_success:applied && restored && answerCorrect && req.claimed_complete === true});
      } else if (req.operation === 'finish') {
        result = req.result;
        child.stdin.end();
        break;
      } else throw new Error('Unknown policy transport request');
    }
    assert.equal(await exited, 0, 'Policy runner exited without success: '+childError);
    assert(result, 'Policy trace was not returned');
    fs.writeFileSync(path.join(review.out,'policy-trace.json'), JSON.stringify(result,null,2)+'\n', {flag:'wx'});
    return {profile:mode, evaluation:result.evaluation, metrics:result.metrics};
  } finally {
    clearTimeout(timer);
    rl.close();
    if (child.exitCode === null) child.kill();
    await exited;
  }
}

run('percept-qualification', async review => {
  const report = review.report;
  report.mode = 'trusted scripted baseline; not a persona trial';
  report.page_errors = [];
  report.http_errors = [];
  report.milestones = {};
  report.limits = ['Visible word-range center sampling is not a full visibility proof',
    'Resolved contrast and assistive-technology experience are not measured',
    'Trusted setup and proof may use named locators; task clicks use supplied CSS coordinates'];
  review.select();
  const context = await review.context({width:393, height:852, coarse:true, theme:'light'});
  const page = await context.newPage();
  review.observe(page, report.page_errors, report.http_errors);
  const name = 'Marwyn, the Nurturer';
  const face = {name, free:1, incoming:0, card:null};
  const pick = {name:'Llanowar Elves', quantity:1, reason:'Provides ramp'};
  report.fixture = {commander:name, pick:pick.name, expected_open_slots:98};
  const unexpectedWrites = [];
  const attemptedTelemetry = [];
  page.on('request', req => {
    const endpoint = new URL(req.url()).pathname;
    if (req.method() === 'POST' && ['/api/visit','/api/errors/report'].includes(endpoint)) {
      attemptedTelemetry.push(endpoint);
      return;  // independently corroborated by the fixture network report before qualification
    }
    const approved = ['GET', 'HEAD', 'OPTIONS'].includes(req.method()) ||
      (req.method() === 'POST' && ['/api/commanders/draft','/api/deck/check',
        '/api/deck/cuts','/api/deck/bracket-replacements','/api/goldfish/what-if'].includes(endpoint));
    if (!approved) unexpectedWrites.push({method:req.method(), endpoint});
  });
  await page.route('**/api/commanders/candidates?*', route => {
    const found = new URL(route.request().url()).searchParams.get('q') === 'Marwyn';
    return route.fulfill({json:{total:found ? 1 : 0, candidates:found ? [{
      name, names:[name], faces:[face], kind:'single', cards:1, lands:0,
      categories:[], covered:1, of:40,
    }] : []}});
  });
  await page.route('**/api/commanders/candidate?*', route => route.fulfill({json:{categories:[]}}));
  await page.route('**/api/commanders/draft', route => {
    assert.equal(route.request().method(), 'POST');
    assert.equal(route.request().postDataJSON().name, name);
    return route.fulfill({json:{commanders:[face], picks:[pick], picked:1,
      target:99, open_slots:98, open_lands:38, open_spells:60, roles:[], mana_sources:[], incoming:[]}});
  });
  const capture = async phase => {
    const data = await snapshot(page);
    fs.writeFileSync(path.join(review.out, phase+'.json'), JSON.stringify(data,null,2)+'\n', {flag:'wx'});
    return data;
  };
  const clickCoordinate = async (shot, label) => {
    const matching = shot.controls.filter(c => c.label === label && !c.disabled);
    assert.equal(matching.length, 1, 'Expected a unique visible control for coordinate baseline');
    const b = matching[0].bounds;
    await page.mouse.click(b.x + b.width/2, b.y + b.height/2);
  };
  try {
    await page.goto(review.pageUrl('#/new?kind=commander'));
    await page.evaluate(() => document.fonts.ready);
    const build = page.getByRole('button', {name:'Build from my cards', exact:true});
    await build.waitFor();
    const before = await editorState(page);
    await build.click();
    await page.getByRole('button', {name:'Find commanders', exact:true}).click();
    await page.getByRole('searchbox', {name:'Find a commander by name'}).fill('Marwyn');
    await page.locator('.pcov-pick').filter({hasText:name}).click();
    await page.getByRole('button', {name:'Build from cards free tonight', exact:true}).click();
    await page.getByText(/98 open slots/).waitFor();
    await page.getByText(/Provides ramp/).waitFor();
    const preview = await capture('preview');
    const lines = preview.text.map(line => line.words.map(w => w.text).join(' '));
    assert.match(lines.join(' '), /98 open slots/);
    report.milestones.open_slots_observed = 98;
    const mode = process.env.PERCEPT_POLICY;
    if (mode) {
      report.mode = 'live coordinate-only observation-policy trial';
      report.policy = await policyRun(review,page,mode,before,capture);
    } else {
    await clickCoordinate(preview, 'Use this draft');
    await page.waitForFunction(() => editor.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
      && editor.lists.Deck?.[0]?.name === 'Llanowar Elves' && !document.querySelector('dialog[open]'));
    report.milestones.applied_privately_verified = true;
    const applied = await capture('applied');
    await clickCoordinate(applied, 'Undo');
    await build.waitFor();
    const after = await editorState(page);
    assert.deepEqual(after, before);
    report.milestones.original_editor_restored = true;
    await capture('restored');
    }
    assert.deepEqual(unexpectedWrites, []);
    const suppressed = report.network.blocked.filter(row => row.category === 'expected_fixture_telemetry')
      .map(row => row.url).sort();
    assert.deepEqual(suppressed, attemptedTelemetry.sort());
    report.milestones.telemetry_suppressed_in_browser = suppressed.length;
    report.milestones.no_persistent_write_requested = true;
    assert.equal(report.page_errors.length, 0);
    assert(!report.http_errors.some(row => row.category === 'unexpected_http_error'));
  } finally {
    report.unexpected_write_requests = unexpectedWrites;
  }
});
