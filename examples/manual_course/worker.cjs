'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {setTimeout: delay} = require('node:timers/promises');

const env = process.env;
const {capture: capturePage, settle, rect, measureRendering} = require(path.join(env.PERCEPT_ROOT, 'percept/auradream_capture.cjs'));
const {chromium} = require(env.PERCEPT_PLAYWRIGHT);
const origin = 'http://manual-course.test';
const target = '#clearChecks';
const viewport = {width: 960, height: 720};
const seed = ['shoes', 'radio'];
const storageKey = 'bite-point-checklist';
const seededState = {checked: seed, stored: seed, count: '2 OF 13 TICKED', total: 13};
const clearedState = {checked: [], stored: [], count: '0 OF 13 TICKED', total: 13};
const equal = (left, right) => JSON.stringify(left) === JSON.stringify(right);
const save = (name, value) => fs.writeFileSync(path.join(env.PERCEPT_OUTPUT, name),
  JSON.stringify(value, null, 2) + '\n', {flag: 'wx'});

async function capture(page) {
  const scene = await capturePage(page, target);
  const additional = await page.evaluate(() => {
    const visible = [];
    for (const el of document.querySelectorAll('a[href],input[type="checkbox"]')) {
      const {x, y, width, height} = el.getBoundingClientRect();
      if (width > 0 && height > 0 && x >= 0 && y >= 0 && x + width <= innerWidth && y + height <= innerHeight
          && el.checkVisibility({opacityProperty:true, visibilityProperty:true})
          && el.contains(document.elementFromPoint(x + width / 2, y + height / 2))) {
        visible.push({bounds:{x, y, width, height}, disabled:el.disabled === true});
      }
    }
    return visible;
  });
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

async function place(page, layout, install, before) {
  const anchor = {x:24, y:(viewport.height - before.height) / 2};
  if (install) {
    // Translate in place: Print and the count keep their native positions.
    await page.locator(target).evaluate((el, offset) => {
      el.style.translate = offset;
    }, (anchor.x - before.x) + 'px ' + (anchor.y - before.y) + 'px');
  }
  await settle(page);
  const after = await rect(page, target);
  const center = {x:after.x + after.width / 2, y:after.y + after.height / 2};
  const hit = await recipient(page, center) === 'clearChecks';
  const stationary = equal(before, after);
  const placed = after.width === before.width && after.height === before.height
    && Math.abs(after.x - anchor.x) < .1 && Math.abs(after.y - anchor.y) < .1;
  const qualified = hit && (layout === 'native' ? stationary : !stationary && placed);
  return {layout, before, after, viewport, expected_anchor:layout === 'native' ? null : anchor,
    center_receives_input:hit, qualified, reason:qualified ? null :
      (layout !== 'native' && stationary ? 'requested-placement-absent' : 'unexpected-placement')};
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
  const args = [path.join(__dirname, 'policy.py'), '--profile', profile, '--scan-strategy', strategy];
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
        current = await capture(page);
        reply(current);
        continue;
      }
      if (req.operation === 'evaluate') {
        const after = await state(page);
        const checks = {checklist_cleared:!!report.input_witnesses.checklist_cleared &&
          after.total === seededState.total && equal(after.checked, []),
          storage_cleared:equal(after.stored, []), count_cleared:after.count === clearedState.count};
        reply({...checks, verified_success:req.claimed_complete === true && Object.values(checks).every(Boolean)});
        continue;
      }
      assert(['click', 'scroll'].includes(req.operation));
      const {x, y} = req;
      assert(Number.isFinite(x) && Number.isFinite(y) && x >= 0 && y >= 0 && x < viewport.width && y < viewport.height);
      const fresh = await capture(page);
      if (!equal(current, fresh)) {
        current = fresh;
        reply({accepted:false, changed:false, moved:false, scene:current});
        continue;
      }
      let moved = false;
      if (req.operation === 'click') {
        const click = {x, y, recipient:await recipient(page, req), pointer_index:++pointerIndex};
        const start = await state(page);
        await page.mouse.click(x, y);
        await settle(page);
        if (click.recipient === 'clearChecks' && equal(start, seededState) && equal(await state(page), clearedState)) {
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
      }
      const next = await capture(page);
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
  assert(['native','raised'].includes(layout));
  const install = layout === 'raised' && env.PERCEPT_BROKEN !== '1';
  const browser = await chromium.launch({headless:true, executablePath:env.PERCEPT_BROWSER});
  const report = {task:'clear-checklist', layout, completed:false, browser_version:browser.version(),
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
    report.rendering = await measureRendering(page, target, 'default');
    const before = await rect(page, target);
    report.treatment = await place(page, layout, install, before);
    const box = report.treatment.after;
    const point = {x:box.x + box.width / 2, y:box.y + box.height / 2};
    checklist.probe_click = {...point, recipient:await recipient(page, point)};
    await page.mouse.click(point.x, point.y);
    checklist.probe_after = await state(page);
    report.milestones.ordinary_clear_verified = checklist.probe_click.recipient === 'clearChecks'
      && equal(checklist.probe_after, clearedState);
    assert(report.milestones.ordinary_clear_verified);
    await reset(page);
    assert.deepEqual(await capture(page), start, 'Probe did not restore pre-treatment scene');
    assert.deepEqual(await place(page, layout, install, before), report.treatment);
    report.policy = await runPolicy(page, report);
    checklist.after = await state(page);
    await reset(page);
    checklist.restored = await state(page);
    report.cleanup.controls_restored = equal(checklist.restored, checklist.before)
      && equal(await rect(page, target), before) && equal(await capture(page), start);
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
