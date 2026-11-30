'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {setTimeout: delay} = require('node:timers/promises');

const env = process.env;
const {capture: capturePage, settle, measureRendering} = require(path.join(env.PERCEPT_ROOT, 'percept/auradream_capture.cjs'));
const {chromium} = require(env.PERCEPT_PLAYWRIGHT);
const selective = require('./selective.cjs');
const origin = 'http://manual-course.test';
const target = '#clearChecks';
const sourceLayout = env.PERCEPT_LAYOUT === 'source';
const editItem = ['untick-design', 'untick-source'].includes(env.PERCEPT_TASK);
const viewport = {width: 960, height: 720};
const seed = ['shoes', 'radio'];
const storageKey = 'bite-point-checklist';
const seededState = {checked: seed, stored: seed, count: '2 OF 13 TICKED', total: 13};
const clearedState = {checked: [], stored: [], count: '0 OF 13 TICKED', total: 13};
const equal = (left, right) => JSON.stringify(left) === JSON.stringify(right);
const save = (name, value) => fs.writeFileSync(path.join(env.PERCEPT_OUTPUT, name),
  JSON.stringify(value, null, 2) + '\n', {flag: 'wx'});

async function capture(page, readingTarget = target) {
  const scene = await capturePage(page, readingTarget);
  // Both goals in the three-design comparison expose the same native label controls.
  const includeItems = sourceLayout || ['clear-design', 'untick-design'].includes(env.PERCEPT_TASK);
  const additional = await page.evaluate(includeItems => {
    const visible = [];
    const controls = 'a[href],input[type="checkbox"]' + (includeItems ? ',.checks label .what' : '');
    for (const el of document.querySelectorAll(controls)) {
      const {x, y, width, height} = el.getBoundingClientRect();
      if (width > 0 && height > 0 && x >= 0 && y >= 0 && x + width <= innerWidth && y + height <= innerHeight
          && el.checkVisibility({opacityProperty:true, visibilityProperty:true})
          && el.contains(document.elementFromPoint(x + width / 2, y + height / 2))) {
        const control = {bounds:{x, y, width, height}, disabled:el.disabled === true};
        // A visible checkbox changing its checkmark is an observable input effect.
        if (includeItems && el.matches('input[type="checkbox"]')) control.checked = el.checked;
        visible.push(control);
      }
    }
    return visible;
  }, includeItems);
  scene.controls.push(...additional);
  return scene;
}

// No web server. Serve precisely the checklist's checked-out assets into a disposable origin.
async function serve(context, blocked) {
  const asset = /^\/(?:checklist\.html|icon\.svg|manifest\.webmanifest|css\/(?:base|lesson|fonts)\.css|js\/(?:site|checklist|print)\.js|fonts\/[\w-]+\.woff2)$/;
  const mime = {'.html':'text/html; charset=utf-8', '.css':'text/css; charset=utf-8',
    '.js':'application/javascript; charset=utf-8', '.woff2':'font/woff2', '.svg':'image/svg+xml',
    '.webmanifest':'application/manifest+json'};
  await context.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url());
    if (req.method() !== 'GET' || url.origin !== origin || !asset.test(url.pathname)) {
      blocked.push({method: req.method(), path: url.pathname});
      return route.abort();
    }
    await route.fulfill({path: path.join(env.PERCEPT_SOURCE, url.pathname.slice(1)),
      contentType: mime[path.extname(url.pathname)]});
  });
}

async function state(page) {
  return page.evaluate(key => {
    const boxes = [...document.querySelectorAll('.checks input[data-id]')];
    return {checked:boxes.filter(box => box.checked).map(box => box.dataset.id),
      stored:JSON.parse(localStorage.getItem(key)), count:document.getElementById('checkCount').innerText,
      total:boxes.length};
  }, storageKey);
}

async function reset(page) {
  // Rehydrate using the real app's normal startup and tally code. Reload also removes the treatment.
  await page.evaluate(({seed, storageKey}) => localStorage.setItem(storageKey, JSON.stringify(seed)),
    {seed, storageKey});
  await page.reload({waitUntil:'load'});
  await page.evaluate(async () => {
    await document.fonts.ready;
    window.scrollTo({top:document.scrollingElement.scrollHeight, behavior:'instant'});
  });
  await page.mouse.move(0, 0);
  await settle(page);
  assert.deepEqual(await state(page), seededState);
}

async function typography(page) {
  return page.locator(target).evaluate(el => {
    const box = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    const toolbar = el.closest('.checktools');
    const words = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode());) {
      for (const match of node.textContent.matchAll(/\S+/gu)) {
        const range = document.createRange();
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        words.push({text:match[0], box:box(range.getBoundingClientRect())});
      }
    }
    return {font_css_px:parseFloat(getComputedStyle(el).fontSize), label:el.textContent.trim(),
      button:box(el.getBoundingClientRect()), words, print:box(toolbar.querySelector('[data-print]').getBoundingClientRect()),
      tally:box(toolbar.querySelector('#checkCount').getBoundingClientRect()),
      toolbar:box(toolbar.getBoundingClientRect()), scroll_y:scrollY};
  });
}

async function place(page, layout, broken, original) {
  if (layout === 'source') {
    // Read the ordinary stylesheet on every visit without applying a treatment.
    const actual = await typography(page);
    const after = actual.button;
    const center = {x:after.x + after.width / 2, y:after.y + after.height / 2};
    const hit = await recipient(page, center) === 'clearChecks';
    const qualified = !broken && hit && equal(original, actual) && actual.label === 'Clear the ticks';
    return {actual, nativeSized:actual, treatment:{layout, before:original.button, after, viewport,
      expected_anchor:null, center_receives_input:hit, qualified, reason:qualified ? null : 'unexpected-source-layout'}};
  }
  const [position, requestedSize] = layout.split('-');
  const before = original.button;
  const raised = position === 'raised';
  let beforeRevert;
  // A broken sized placement retains the requested typography and omits only the move.
  if (layout === 'restored-11') {
    const button = page.locator(target);
    const originalStyle = await button.getAttribute('style');
    await button.evaluate(el => { el.style.fontSize = '13px'; });
    await settle(page);
    beforeRevert = await typography(page);
    await button.evaluate((el, style) => {
      if (style === null) el.removeAttribute('style');
      else el.setAttribute('style', style);
    }, originalStyle);
  } else if (requestedSize && (!broken || raised)) {
    await page.locator(target).evaluate((el, size) => { el.style.fontSize = size + 'px'; }, requestedSize);
  }
  await settle(page);
  const nativeSized = await typography(page);
  const resized = nativeSized.button;
  const anchor = raised ? {x:24, y:(viewport.height - resized.height) / 2} : {x:before.x, y:before.y};
  if (!broken && (resized.x !== anchor.x || resized.y !== anchor.y)) {
    // Translate the actual button without removing its space in the toolbar's normal flow.
    await page.locator(target).evaluate((el, offset) => { el.style.translate = offset; },
      (anchor.x - resized.x) + 'px ' + (anchor.y - resized.y) + 'px');
  }
  await settle(page);
  const actual = await typography(page);
  const after = actual.button;
  const center = {x:after.x + after.width / 2, y:after.y + after.height / 2};
  const hit = await recipient(page, center) === 'clearChecks';
  const sized = original.font_css_px === 11 && actual.font_css_px === Number(requestedSize || 11);
  const placed = after.width === resized.width && after.height === resized.height
    && Math.abs(after.x - anchor.x) < .1 && Math.abs(after.y - anchor.y) < .1;
  const reverted = !beforeRevert || (beforeRevert.font_css_px === 13 && equal(actual, original));
  const qualified = hit && sized && placed && reverted && original.label === 'Clear the ticks' && actual.label === original.label;
  const treatment = {layout, before, after, viewport, expected_anchor:['native','restored-11'].includes(layout) ? null : anchor,
    center_receives_input:hit, qualified, reason:qualified ? null :
      !sized ? 'requested-font-size-absent' : raised && !placed && broken ? 'requested-placement-absent' : 'unexpected-placement'};
  return {treatment, nativeSized, actual, beforeRevert};
}

const recipient = (page, point) => page.evaluate(({x, y}) =>
  document.elementFromPoint(x, y)?.closest('button')?.id || '', point);

async function interruptCheckpoint(browser) {
  const session = await browser.newBrowserCDPSession();
  const {processInfo} = await session.send('SystemInfo.getProcessInfo');
  await session.detach();
  const pid = processInfo.find(entry => entry.type === 'browser')?.id;
  assert(Number.isInteger(pid) && pid > 0);
  const ready = path.join(env.PERCEPT_SCRATCH, 'browser-ready.json');
  fs.writeFileSync(ready + '.tmp', JSON.stringify({browser_pid:pid}), {flag:'wx'});
  fs.renameSync(ready + '.tmp', ready);
  await delay(20000);
  throw new Error('The launcher did not interrupt the running fixture');
}

async function runPolicy(page, report) {
  const profile = env.PERCEPT_POLICY, strategy = env.PERCEPT_SCAN_STRATEGY || 'coverage';
  const edit = editItem;
  const readingTarget = edit ? selective.target : target;
  const script = edit ? 'selective_policy.py' : 'policy.py';
  const args = [path.join(__dirname, script), '--profile', profile, '--scan-strategy', strategy];
  if (env.PERCEPT_CONFORMANCE === '1') args.push('--conformance');
  const policyEnv = {PYTHONPATH:env.PERCEPT_ROOT, PYTHONUTF8:'1', PYTHONDONTWRITEBYTECODE:'1'};
  for (const key of ['PATH', 'SystemRoot', 'WINDIR', 'SYSTEMDRIVE', 'TEMP', 'TMP', 'LOCALAPPDATA']) {
    if (env[key]) policyEnv[key] = env[key];
  }
  const child = spawn(env.PERCEPT_PYTHON, args, {env:policyEnv, cwd:env.PERCEPT_ROOT,
    stdio:['pipe', 'pipe', 'inherit'], windowsHide:true});
  const done = new Promise(resolve => {
    child.once('close', resolve);
    child.once('error', () => resolve(-1));
  });
  const messages = createInterface({input:child.stdout});
  child.stdin.on('error', () => {});
  const timeout = setTimeout(() => child.kill(), 60000);
  const reply = value => child.stdin.write(JSON.stringify({ok:true, value}) + '\n');
  let current, result, pointerIndex = 0, requests = 0;
  try {
    for await (const line of messages) {
      assert(++requests < 160 && line.length < 3500000);
      const req = JSON.parse(line);
      if (req.operation === 'finish') {
        assert.equal(req.scan_strategy, strategy);
        result = req.result;
        child.stdin.end();
        break;
      }
      if (req.operation === 'capture') {
        current = await capture(page, readingTarget);
        if (edit && !report.selective.positions.length) {
          report.selective.positions.push(await selective.position(page, 0));
        }
        reply(current);
        continue;
      }
      if (req.operation === 'evaluate') {
        if (edit) {
          const result = await selective.evaluate(page, state, report.input_witnesses.item_unticked,
            req.claimed_complete === true);
          report.selective.after = result.after;
          report.selective.reloaded = result.reloaded;
          reply(result.evaluation);
          continue;
        }
        const after = await state(page);
        const checks = {checklist_cleared:!!report.input_witnesses.checklist_cleared &&
          after.total === seededState.total && equal(after.checked, []),
          storage_cleared:equal(after.stored, []), count_cleared:after.count === clearedState.count};
        if (sourceLayout) {
          report.checklist.before_reload = after;
          await page.reload({waitUntil:'load'});
          report.checklist.reloaded = await state(page);
          checks.reload_cleared = equal(report.checklist.reloaded, clearedState);
        }
        reply({...checks, verified_success:req.claimed_complete === true && Object.values(checks).every(Boolean)});
        continue;
      }
      assert(['click', 'scroll'].includes(req.operation));
      const {x, y} = req;
      assert(Number.isFinite(x) && Number.isFinite(y) && x >= 0 && y >= 0 && x < viewport.width && y < viewport.height);
      const fresh = await capture(page, readingTarget);
      if (!equal(current, fresh)) {
        current = fresh;
        reply({accepted:false, changed:false, moved:false, scene:current});
        continue;
      }
      let moved = false;
      if (req.operation === 'click') {
        const hit = edit ? await selective.hit(page, req) : {x, y, recipient:await recipient(page, req)};
        const click = {...hit, pointer_index:++pointerIndex};
        const start = await state(page);
        await page.mouse.click(x, y);
        await settle(page);
        const after = await state(page);
        if (edit && selective.edited(start, click, after)) {
          report.input_witnesses.item_unticked = click;
        } else if (click.recipient === 'clearChecks' && equal(start, seededState) && equal(after, clearedState)) {
          report.input_witnesses.checklist_cleared = click;
        }
      } else {
        assert([req.dx, req.dy].every(v => Number.isFinite(v) && Math.abs(v) <= 1500) && (req.dx || req.dy));
        const offset = () => page.evaluate(() => [window.scrollX, window.scrollY]);
        const start = await offset();
        await page.mouse.move(x, y);
        await page.mouse.wheel(req.dx, req.dy);
        await settle(page);
        moved = !equal(start, await offset());
        if (edit && moved) {
          report.selective.positions.push(await selective.position(page, report.selective.positions.length));
        }
      }
      const next = await capture(page, readingTarget);
      reply({accepted:true, changed:!equal(current, next), moved, scene:next});
      current = next;
    }
    assert.equal(await done, 0, 'Checklist policy failed');
    assert(result?.trace?.length && result.evaluation);
    save('policy-trace.json', result);
    return {profile, scan_strategy:strategy, metrics:result.metrics, evaluation:result.evaluation};
  } finally {
    clearTimeout(timeout);
    messages.close();
    if (child.exitCode === null) child.kill();
    await done;
  }
}

async function main() {
  const layout = env.PERCEPT_LAYOUT;
  assert(sourceLayout || layout === 'restored-11' || /^(?:native|raised)(?:-1[23])?$/.test(layout));
  const broken = env.PERCEPT_BROKEN === '1';
  const task = env.PERCEPT_TASK || 'clear-checklist';
  assert.equal(sourceLayout, ['clear-source', 'untick-source'].includes(task));
  const browser = await chromium.launch({headless:true, executablePath:env.PERCEPT_BROWSER});
  const report = {task, layout, completed:false, browser_version:browser.version(),
    playwright_core_version:require(path.join(env.PERCEPT_PLAYWRIGHT, 'package.json')).version,
    fixture:{checked:seed, start:'bottom of checklist'}, checklist:{}, milestones:{},
    input_witnesses:{checklist_cleared:null},
    cleanup:{contexts_closed:false, browser_closed:false, controls_restored:false}};
  let context;
  try {
    context = await browser.newContext({viewport, deviceScaleFactor:1, reducedMotion:'reduce',
      locale:'en-US', timezoneId:'UTC', serviceWorkers:'block'});
    const blocked = [];
    await serve(context, blocked);
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    await page.goto(origin + '/checklist.html');
    assert.deepEqual(await state(page), {...clearedState, stored:null});
    await reset(page);
    const checklist = report.checklist;
    checklist.before = await state(page);
    report.milestones.isolated_start_verified = equal(checklist.before, seededState);
    if (env.PERCEPT_INTERRUPT === '1') await interruptCheckpoint(browser);
    const start = await capture(page);
    save('suite-start.json', start);
    // The Print button measures the surrounding rendering while source revisions change Clear.
    report.rendering = await measureRendering(page, sourceLayout ? '.checktools [data-print]' : target, 'default');
    const original = await typography(page);
    const placement = await place(page, layout, broken, original);
    report.treatment = placement.treatment;
    let treated;
    if (task !== 'clear-checklist') {
      report.typography = {before:original, native_sized:placement.nativeSized, actual:placement.actual};
      if (placement.beforeRevert) report.typography.before_revert = placement.beforeRevert;
      treated = await capture(page);
      save('suite-treated.json', treated);
    }
    const box = report.treatment.after;
    const point = {x:box.x + box.width / 2, y:box.y + box.height / 2};
    checklist.probe_click = {...point, recipient:await recipient(page, point)};
    await page.mouse.click(point.x, point.y);
    checklist.probe_after = await state(page);
    report.milestones.ordinary_clear_verified = checklist.probe_click.recipient === 'clearChecks'
      && equal(checklist.probe_after, clearedState);
    assert(report.milestones.ordinary_clear_verified);
    if (editItem) {
      report.selective = {positions:[]};
      report.input_witnesses.item_unticked = null;
      for (const [name, id] of [['right', 'radio'], ['wrong', 'shoes']]) {
        await reset(page);
        assert.deepEqual(await place(page, layout, broken, original), placement);
        report.selective[name] = await selective.probe(page, id, state, settle);
      }
      report.milestones.ordinary_item_verified = report.selective.right.evaluation.verified_success;
      const wrong = report.selective.wrong;
      const wrongState = {checked:['radio'], stored:['radio'], count:'1 OF 13 TICKED', total:13};
      report.milestones.wrong_item_rejected = !wrong.evaluation.verified_success
        && equal(wrong.after, wrongState) && equal(wrong.reloaded, wrongState);
      assert(report.milestones.ordinary_item_verified && report.milestones.wrong_item_rejected);
    }
    await reset(page);
    assert.deepEqual(await capture(page), start, 'Probe did not restore pre-treatment scene');
    assert.deepEqual(await place(page, layout, broken, original), placement);
    if (treated) assert.deepEqual(await capture(page), treated, 'Policy did not start at the measured treatment');
    report.policy = await runPolicy(page, report);
    checklist.after = await state(page);
    await reset(page);
    checklist.restored = await state(page);
    const restored = await typography(page);
    if (report.typography) report.typography.restored = restored;
    report.cleanup.controls_restored = equal(checklist.restored, checklist.before)
      && equal(restored, original) && equal(await capture(page), start);
    report.milestones.no_persistent_write_requested = blocked.length === 0;
    report.completed = true;
  } finally {
    if (context) {
      await context.close();
      report.cleanup.contexts_closed = true;
    }
    await browser.close();
    report.cleanup.browser_closed = !browser.isConnected();
    save('summary.json', report);
  }
  return report.treatment.qualified && report.rendering.qualified && Object.values(report.milestones).every(Boolean)
    && Object.values(report.cleanup).every(Boolean);
}

main().then(ok => { process.exitCode = ok ? 0 : 1; }).catch(error => { console.error(error); process.exitCode = 1; });
