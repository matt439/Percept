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
    const root = [...document.querySelectorAll('dialog[open]')].at(-1) || document.querySelector('#main');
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
        if (segment.length && Math.abs(segment.at(-1).box.y - r.y) > 4) flush();
        segment.push({text:word[0], box:rect(r)});
      }
      flush();
    }
    const controls = [...document.querySelectorAll('button, summary')].filter(b => {
      if (document.querySelector('dialog[open]') && !root.contains(b)) return false;
      const r = b.getBoundingClientRect();
      if (!inside(r)) return false;
      return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
    }).map(b => ({bounds:rect(b.getBoundingClientRect()), label:b.innerText.trim(), disabled:!!b.disabled}));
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

async function positionUndo(page, layout) {
  const undo = page.locator('.bar-undo');
  const before = await undo.boundingBox();
  assert(before, 'Undo has no layout geometry');
  if (layout === 'raised-undo') {
    await undo.evaluate(el => {
      el.style.position = 'relative';
      el.style.zIndex = '3';
      el.style.transform = 'translateY(-300px)';
    });
  }
  const after = await undo.boundingBox();
  assert(after && Math.abs(after.y - before.y + (layout === 'raised-undo' ? 300 : 0)) < 1);
  assert(Math.abs(after.x - before.x) < 1 && Math.abs(after.width - before.width) < 1);
  return {before, after};
}

async function wheel(page, {x,y,dx,dy}) {
  // Track the actual wheel target's ancestor chain, including a nested sheet.
  // Neither the ancestor identity nor its offsets are returned to the actor.
  await page.mouse.move(x,y);
  const chain = await page.evaluateHandle(({x,y}) => {
    const nodes = new Set([document.scrollingElement]);
    for (let el = document.elementFromPoint(x,y); el; el = el.parentElement) nodes.add(el);
    return [...nodes].filter(Boolean);
  }, {x,y});
  try {
    const offsets = () => chain.evaluate(nodes => JSON.stringify(nodes.map(el => [el.scrollLeft,el.scrollTop])));
    const beforeOffsets = await offsets();
    await page.mouse.wheel(dx,dy);
    const start = Date.now();
    let previous = beforeOffsets, current, stable = 0;
    do {
      await new Promise(resolve => setTimeout(resolve, 25));
      current = await offsets();
      stable = current === previous ? stable + 1 : 0;
      previous = current;
    } while (Date.now()-start < 360 && (Date.now()-start < 100 || stable < 3));
    return beforeOffsets !== current;
  } finally {
    await chain.dispose();
  }
}

async function policyRun(review, page, mode, hooks) {
  const strategy = process.env.PERCEPT_SCAN_STRATEGY || 'coverage';
  const env = {...process.env, PYTHONUTF8:'1'};
  delete env.PYTHONPATH;
  delete env.PYTHONNOUSERSITE;
  const child = spawn(process.env.PERCEPT_PYTHON, ['-m','percept.browser_policy',mode,review.report.task,strategy], {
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
  let result = null, current = null;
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
      } else if (req.operation === 'click' || req.operation === 'scroll') {
        assert(Number.isFinite(req.x) && Number.isFinite(req.y) && current
          && req.x >= 0 && req.y >= 0 && req.x < current.width && req.y < current.height);
        let moved = false;
        if (req.operation === 'click') {
          await page.mouse.click(req.x,req.y);
          await hooks.clicked?.(current);
        } else {
          assert(hooks.allowScroll && [req.dx, req.dy].every(d => Number.isFinite(d) && Math.abs(d) <= 1500)
            && (req.dx || req.dy), 'Unsupported wheel command');
          moved = await wheel(page, req);
        }
        const next = await snapshot(page);
        const changed = JSON.stringify(next) !== JSON.stringify(current);
        current = next;
        reply({changed, moved, scene:next});
      } else if (req.operation === 'evaluate') {
        reply(await hooks.evaluate(req, current));
      } else if (req.operation === 'finish') {
        assert.equal(req.scan_strategy, strategy, 'Policy reported a different scan strategy');
        result = req.result;
        child.stdin.end();
        break;
      } else throw new Error('Unknown policy transport request');
    }
    assert.equal(await exited, 0, 'Policy runner exited without success: '+childError);
    assert(result, 'Policy trace was not returned');
    fs.writeFileSync(path.join(review.out,'policy-trace.json'), JSON.stringify(result,null,2)+'\n', {flag:'wx'});
    return {profile:mode, scan_strategy:strategy, evaluation:result.evaluation, metrics:result.metrics};
  } finally {
    clearTimeout(timer);
    rl.close();
    if (child.exitCode === null) child.kill();
    await exited;
  }
}

function marwynHooks(review, page, before, capture) {
  let applied = false;
  return {
    async clicked() {
      const state = await editorState(page);
      if (!applied && state.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
        && state.lists.Deck?.[0]?.name === 'Llanowar Elves' && !state.dialog_open) {
        applied = true;
        review.report.undo_treatment = await positionUndo(page, review.report.layout);
        await capture('applied');
      }
    },
    async evaluate(req) {
      const after = await editorState(page);
      const restored = applied && JSON.stringify(before) === JSON.stringify(after);
      const fragments = req.proof.slots || [];
      const direct = fragments.some(fragment => /\b98 open slots\b/.test(fragment));
      const wrapped = fragments.some(fragment => /\b98 open$/.test(fragment))
        && fragments.some(fragment => /^slots\b/.test(fragment));
      const answerCorrect = req.answers.slots === 98;
      const evidenceBacked = direct || wrapped;
      if (restored) await capture('restored');
      return {applied, restored, answer_correct:answerCorrect, observed_answer_supported:evidenceBacked,
        verified_success:applied && restored && answerCorrect && evidenceBacked && req.claimed_complete === true};
    }
  };
}

function csvHooks(review, page) {
  return {
    allowScroll:true,
    async clicked(before) {
      // A sheet can close before its replacement opens on popstate. Let that browser
      // handoff settle, but don't wait for a named task target or expose its state.
      if (before.scope === 'open dialog' && !await page.locator('dialog[open]').count()) {
        await page.locator('dialog[open]').first().waitFor({timeout:500})
          .catch(error => { if (error.name !== 'TimeoutError') throw error; });
      }
    },
    async evaluate(req, current) {
      const details = page.locator('dialog[open] details.col-import-help[open]');
      const disclosureOpened = await details.count() === 1;
      const correctGuide = disclosureOpened && /set code, collector number/.test(await details.innerText());
      const templateVisible = disclosureOpened
        && current.controls.some(r => r.label === 'Download blank collection CSV' && !r.disabled);
      const takesWords = (proof, words) => words.every(word => (proof || []).some(fragment =>
        fragment.toLowerCase().split(/[^a-z]+/).includes(word)));
      const setCode = req.answers.set_code === 'set code' && takesWords(req.proof.set_code, ['set','code']);
      const collector = req.answers.collector_number === 'collector number'
        && takesWords(req.proof.collector_number, ['collector','number']);
      const template = req.answers.blank_template === true && takesWords(req.proof.blank_template, ['blank','collection']);
      if (disclosureOpened) {
        fs.writeFileSync(path.join(review.out,'csv-at-stop.json'),JSON.stringify(current,null,2)+'\n',{flag:'wx'});
      }
      return {disclosure_opened:disclosureOpened, guidance_verified:correctGuide,
        set_code_supported:setCode, collector_number_supported:collector,
        template_visible:templateVisible, template_observation_supported:template,
        verified_success:correctGuide && setCode && collector && templateVisible && template && req.claimed_complete === true};
    }
  };
}

async function qualifyCsv(review) {
  const report = review.report;
  report.task = 'csv-guidance';
  report.layout = 'native';
  report.mode = 'trusted scripted baseline; not a persona trial';
  report.page_errors = [];
  report.http_errors = [];
  const blocked = [], downloads = [];
  const empty = {space:'home',editable:true,total:0,page:1,pages:1,cards:[],
    sha256:'a'.repeat(64),warnings:[],filters:{},spaces:[{id:'home',name:'Home'}]};
  let collectionReads = 0;
  review.select('matt');
  const context = await review.context({width:393,height:900,coarse:true,theme:'light',acceptDownloads:false});
  const page = await context.newPage();
  review.observe(page,report.page_errors,report.http_errors);
  const fileChoosers = [];
  page.on('download', file => downloads.push(file.suggestedFilename()));
  page.on('filechooser', () => fileChoosers.push(true));
  page.on('request', request => {
    const endpoint = new URL(request.url()).pathname;
    if (!['GET','HEAD','OPTIONS'].includes(request.method()) &&
        !['/api/visit','/api/errors/report'].includes(endpoint)) blocked.push(endpoint);
  });
  await page.route('**/api/collection?*', route => {
    assert.equal(route.request().method(),'GET');
    collectionReads++;
    return route.fulfill({status:200,json:empty});
  });
  await page.goto(review.pageUrl('/#/collection','light'),{waitUntil:'domcontentloaded'});
  const add = page.getByRole('button',{name:'Add cards',exact:true});
  await add.waitFor();
  await page.getByText('No cards recorded yet.',{exact:false}).waitFor();
  await page.evaluate(() => document.fonts.ready);
  const emptyText = await page.locator('#main').innerText();
  const mode = process.env.PERCEPT_POLICY;
  if (mode) {
    report.mode = 'live coordinate-only observation-policy trial';
    report.policy = await policyRun(review,page,mode,csvHooks(review,page));
    const sheet = page.locator('dialog[open]').last();
    if (await sheet.count()) {
      // Post-episode reset is never part of the actor's trace or proof.
      await sheet.getByRole('button',{name:/^(?:Cancel|Close)$/}).last().click({timeout:2500});
    }
  } else {
    await add.click();
    await page.getByRole('button',{name:'Import a list',exact:true}).click();
    const sheet = page.locator('dialog[open]').last();
    assert.match(await sheet.innerText(), /name-only list[\s\S]+?set and number/);
    const disclosure = sheet.getByText('Where to export, or start a CSV',{exact:true});
    await disclosure.click();
    const template = sheet.getByRole('button',{name:'Download blank collection CSV',exact:true});
    await template.waitFor();
    assert.match(await sheet.locator('details[open]').innerText(), /set code, collector number/);
    // Trusted qualification may scroll to capture; the download itself is never clicked.
    await template.scrollIntoViewIfNeeded();
    const captured = await snapshot(page);
    assert(captured.controls.some(r => r.label === 'Download blank collection CSV' && !r.disabled));
    fs.writeFileSync(path.join(review.out,'csv-template.json'),JSON.stringify(captured,null,2)+'\n',{flag:'wx'});
    await sheet.getByRole('button',{name:'Cancel',exact:true}).click();
    report.milestones = {required_fields:['set code','collector number'],disclosure_opened:true,
      blank_template_visible:true};
  }
  await add.waitFor();
  await page.locator('dialog[open]').first().waitFor({state:'detached',timeout:2500});
  assert.equal(await page.locator('#main').innerText(),emptyText);
  assert(collectionReads > 0);
  assert.deepEqual(blocked,[]);
  assert.deepEqual(downloads,[]);
  assert.deepEqual(fileChoosers,[]);
  assert.equal(report.page_errors.length,0);
  assert(!report.http_errors.some(row => row.category === 'unexpected_http_error'));
  report.milestones = {...report.milestones, empty_collection_verified:true,
    download_requested:false,file_picker_opened:false,no_persistent_write_requested:true};
}

run('percept-qualification', async review => {
  if (process.env.PERCEPT_TASK === 'csv-guidance') return qualifyCsv(review);
  review.report.task = 'marwyn';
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
  const layout = process.env.PERCEPT_LAYOUT || 'native';
  assert(['native','raised-undo'].includes(layout));
  report.layout = layout;
  // Actor policy never receives the variant, selector, or offset. Preserve the same
  // original DOM node and event handlers and leave adjacent controls in place.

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
    if (phase === 'applied') {
      const control = data.controls.find(c => c.label === 'Undo' && !c.disabled);
      report.undo_box = control?.bounds || null;
      assert(control, 'Undo must remain visible after the layout treatment');
    }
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
      report.policy = await policyRun(review,page,mode,marwynHooks(review,page,before,capture));
    } else {
    await clickCoordinate(preview, 'Use this draft');
    await page.waitForFunction(() => editor.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
      && editor.lists.Deck?.[0]?.name === 'Llanowar Elves' && !document.querySelector('dialog[open]'));
    report.milestones.applied_privately_verified = true;
    report.undo_treatment = await positionUndo(page, layout);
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
