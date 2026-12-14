'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { snapshot, wheel, PAGE_CONTROLS } = require('./decklab_worker.cjs');
const { run } = require('./common.js');

const SUITE = 'percept-ui-review';
const TEXT_FIELDS = 'input:not([type]), input[type=text], input[type=search], textarea';
const CAPTURE_OPTIONS = { wholePage: true, entry: true, fieldSelector: TEXT_FIELDS };
const CONDITION_NAMES = new Set(['full', 'reference', 'narrow']);
const EFFECT_TIMEOUT = 3500;
const READ_ONLY_POSTS = {
  buying: new Set(['/api/shopping/queue/combined', '/api/shopping/order/preview', '/api/receipt/preview', '/api/assembly/preview']),
  packing: new Set(['/api/assembly/preview']),
  'first-use': new Set(['/api/collection/import/preview']),
};

const normalize = value => String(value ?? '').normalize('NFKC').toLocaleLowerCase('en-AU')
  .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

function hasPhrase(text, target) {
  const phrase = normalize(target);
  return Boolean(phrase) && ` ${normalize(text)} `.includes(` ${phrase} `);
}

function checkSpec(check) {
  return typeof check === 'string' ? { selector: check } : check;
}

async function conditionEvidence(page, declaration, timeout = 0) {
  const spec = checkSpec(declaration);
  if (!spec) return null;
  const expires = Date.now() + timeout;
  let evidence;
  do {
    const current = new URL(page.url()).hash;
    const route = spec.route && (current === spec.route || current.startsWith(`${spec.route}?`));
    const locator = spec.selector && page.locator(spec.selector).first();
    const visible = locator ? await locator.isVisible() : undefined;
    // Read a locator's actual rendered text only if its element exists and is visible.
    const text = visible && spec.text ? await locator.innerText({ timeout: 300 }) : undefined;
    const state = !locator || (spec.state === 'hidden' ? !visible : visible);
    evidence = {
      met: Boolean((!spec.route || route) && state && (!spec.text || hasPhrase(text, spec.text))),
      route: current,
      visible: visible ?? null,
      ...(spec.text ? { text: text ? text.trim().slice(0, 280) : null } : {}),
    };
    if (evidence.met || Date.now() >= expires) break;
    await new Promise(resolve => setTimeout(resolve, 75));
  } while (true);
  return evidence;
}

function resolveRoute(review, route, theme) {
  if (route.startsWith('@')) route = review.config.ready.routes[route.slice(1)];
  return review.pageUrl(route, theme);
}

async function setupPage(page, review, scenario, width, theme, textScale) {
  page.setDefaultTimeout(5000);
  if (textScale !== 100) {
    await page.addInitScript(scale => {
      const apply = () => document.documentElement.style.setProperty('font-size', `${scale}%`, 'important');
      if (document.documentElement) apply();
      else document.addEventListener('DOMContentLoaded', apply, { once: true });
    }, textScale);
  }
  await page.goto(resolveRoute(review, scenario.route, theme), { waitUntil: 'domcontentloaded' });
  for (const step of scenario.setup || []) {
    if (step.widths && !step.widths.includes(width)) continue;
    if (step.op === 'goto') {
      await page.goto(resolveRoute(review, step.value || step.route, theme), { waitUntil: 'domcontentloaded' });
      continue;
    }
    const element = page.locator(step.selector).first();
    if (step.optional && !await element.isVisible()) continue;
    if (step.op === 'click') await element.click();
    else if (step.op === 'fill') await element.fill(step.value);
    else if (step.op === 'press') await element.press(step.value);
    else if (step.op === 'select') await element.selectOption(step.value);
    else if (step.op === 'wait') await element.waitFor({ state: step.state || 'visible' });
    else throw Error(`Unknown setup action ${step.op}`);
  }
  if (scenario.ready) {
    const ready = await conditionEvidence(page, scenario.ready, 6000);
    assert(ready.met, 'Declared start state did not become ready');
  }
  await page.evaluate(() => document.fonts.ready);
  await settlePaint(page);
}

async function settlePaint(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

async function contextFor(review, scenario, width, height, theme) {
  const context = await review.context({ width, height, coarse: width <= 600, theme });
  const previews = READ_ONLY_POSTS[scenario.fixture];
  if (previews) await context.route('**/api/**', route => {
    const request = route.request();
    const url = new URL(request.url());
    // Match the pinned source's read-only preview endpoints. Everything else
    // falls through to DeckLab's unchanged origin and write boundary.
    if (url.origin === review.origin && request.method() === 'POST' && previews.has(url.pathname)) {
      (review.report.network.read_only_previews ??= []).push(url.pathname);
      return route.continue();
    }
    return route.fallback();
  });
  return context;
}

async function installScenarioAdapter(review, page, context, scenario) {
  if (!scenario.adapter) return null;
  assert.equal(scenario.adapter, 'outside-test-history');
  const deck = 'commander/woodland-council';
  const profile = scenario.profile || 'matt';
  const data = await review.readFixture(context, `/api/deck/edit?id=${encodeURIComponent(deck)}`);
  const cardSha = data.forge_lists?.target;
  assert.match(cardSha, /^[a-f0-9]{64}$/, 'The saved history fixture needs the current deck list hash');
  const receipt = { name: scenario.adapter, source: 'decklab/ui_review/deck-benchmark.js',
    endpoint: '/api/gauntlet/history', method: 'GET', sample_rows: 1, responses: 0 };
  await page.route('**/api/gauntlet/history?*', route => {
    const request = route.request();
    const url = new URL(request.url());
    const params = Object.fromEntries(url.searchParams);
    if (url.origin !== review.origin || url.pathname !== receipt.endpoint || request.method() !== receipt.method
      || url.searchParams.size !== 4 || params.id !== deck || params.version !== 'target'
      || params.archive !== 'samples' || params.profile !== profile) return route.fallback();
    receipt.responses++;
    return route.fulfill({ json: { samples: [{ sample: 'sample:0123456789ab', list_sha: cardSha,
      versions: ['target'], standard: true, current: true, when: '2000-01-01T00:00:00Z',
      games_added: 24, matchups: 2 }] } });
  });
  return receipt;
}

async function checkAdapterRendered(page, receipt, expectingHistory) {
  if (!receipt || !expectingHistory) return;
  const rendered = page.locator('#sec-gauntlet details[open] > div details > summary')
    .filter({ hasText: 'Standard sample' }).first();
  await rendered.waitFor({ state: 'visible', timeout: EFFECT_TIMEOUT }).catch(() => {});
  receipt.history_row_rendered = await rendered.isVisible();
  if (receipt.history_row_rendered) receipt.history_row = (await rendered.innerText()).trim();
}

async function controlTargets(page, scenario, mode) {
  const selector = checkSpec(scenario.proof)?.selector;
  const labels = Array.isArray(scenario.target) ? scenario.target : [scenario.target];
  const visible = { visible: true };
  const matches = selector ? await page.locator(selector).filter(visible).all()
    : (await Promise.all(labels.map(label => page.getByText(label, { exact: true }).filter(visible).all()))).flat();
  const targets = new Map();
  for (const locator of matches) {
    const key = await locator.evaluate((node, { selectors, click }) => {
      const resolved = click ? node.closest(selectors) : node;
      if (!resolved || resolved.matches(':disabled, [aria-disabled=true]')) return null;
      const identities = (window[Symbol.for('perceptControlCandidateIds')] ??= new Map());
      if (!identities.has(resolved)) identities.set(resolved, identities.size + 1);
      return identities.get(resolved);
    }, { selectors: PAGE_CONTROLS, click: mode === 'click' });
    if (key) targets.set(key, locator);
  }
  return [...targets.values()];
}

async function measureTarget(locator, mode) {
  return locator.evaluate((node, { selectors, click }) => {
    const control = click ? node.closest(selectors) : node;
    const r = control.getBoundingClientRect();
    const visibleWidth = Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0));
    const visibleHeight = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
    const centreHit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    const range = document.createRange();
    range.selectNodeContents(node);
    const observe = ({ x, y, width, height }) => ({ x, y, width, height });
    return { label: node.innerText?.trim().slice(0, 280), href: control.getAttribute('href'),
      bounds: observe(r), label_bounds: [...range.getClientRects()].filter(box => box.width && box.height)
        .slice(0, 12).map(observe), font_css_px: parseFloat(getComputedStyle(node).fontSize),
      viewport_fraction: r.width && r.height ? (visibleWidth * visibleHeight) / (r.width * r.height) : 0,
      centre_hit: Boolean(centreHit && control.contains(centreHit)) };
  }, { selectors: PAGE_CONTROLS, click: mode === 'click' });
}

async function trustedControl(review, scenario, width, height, textScale) {
  const theme = scenario.theme || 'light';
  const mode = scenario.mode || (scenario.effect ? 'click' : 'read');
  const info = { mode, state: 'setup_failed', page_errors: [], http_errors: [] };
  const networkStart = review.report.network.blocked.length;
  const context = await contextFor(review, scenario, width, height, theme);
  try {
    review.select(scenario.profile || 'matt', scenario.fixture_case || 'complete');
    const page = await context.newPage();
    review.observe(page, info.page_errors, info.http_errors);
    if (scenario.adapter) info.adapter = await installScenarioAdapter(review, page, context, scenario);
    await setupPage(page, review, scenario, width, theme, textScale);
    const library = scenario.library_preview && require('./library_preview.cjs');
    if (library) info.library_start = await library.start(page, scenario.library_preview);
    info.state = 'target_missing';
    const choices = await controlTargets(page, scenario, mode);
    info.matches = choices.length;
    if (choices.length !== 1) {
      if (choices.length > 1) info.state = 'target_ambiguous';
      return info;
    }
    const locator = choices[0];
    info.target = await measureTarget(locator, mode);
    if (mode === 'read') {
      info.before = await conditionEvidence(page, scenario.proof);
      info.state = !scenario.proof || info.before?.met ? 'confirmed' : 'proof_missing';
      return info;
    }
    if (info.target.href && new URL(info.target.href, page.url()).origin !== review.origin) {
      info.state = 'external_target';
      return info;
    }
    info.before = await conditionEvidence(page, scenario.effect);
    if (!info.before || info.before.met) {
      info.state = 'effect_already_present';
      return info;
    }
    info.state = 'click_failed';
    await locator.click();
    info.after = await conditionEvidence(page, scenario.effect, EFFECT_TIMEOUT);
    if (library) {
      info.library_event = await library.clickEvent(page, 1);
      info.library_after = await library.selection(page);
      const id = info.library_start.target_id;
      assert(info.library_event.preview_id === id && library.selected(info.library_after, id)
        && info.library_after.pane_title === info.library_start.target_title,
        'The scripted control must activate the requested deck and select its detail pane');
    }
    await checkAdapterRendered(page, info.adapter, info.after?.met);
    info.state = info.after?.met && (!info.adapter || info.adapter.history_row_rendered) ? 'confirmed' : 'effect_missing';
  } catch (error) {
    info.error = review.safeText(error.message).slice(0, 1800);
  } finally {
    await context.close();
    info.unexpected_network = review.report.network.blocked.slice(networkStart)
      .filter(row => row.category === 'unexpected_blocked_request');
    if (info.page_errors.length || info.unexpected_network.length
      || info.http_errors.some(row => row.category === 'unexpected_http_error')) info.state = 'browser_error';
  }
  return info;
}

function observedTarget(current, target, x, y) {
  return current.controls.some(({ identity, bounds, disabled }) => identity === target.identity && !disabled
    && x >= bounds.x && x < bounds.x + bounds.width && y >= bounds.y && y < bounds.y + bounds.height
    && Object.keys(bounds).every(key => Math.abs(bounds[key] - target.bounds[key]) < 1));
}

async function pointTarget(page, x, y) {
  return page.evaluate(({ x, y, selectors }) => {
    const hit = document.elementFromPoint(x, y);
    const element = hit?.closest(selectors);
    const id = element && window[Symbol.for('perceptControlIdentities')]?.get(element);
    if (!id || element.matches(':disabled, [aria-disabled=true]')) return null;
    const { x: left, y: top, width, height } = element.getBoundingClientRect();
    const details = element.matches('summary') && element.parentElement.closest('details');
    const expanded = element.getAttribute('aria-expanded');
    return { identity: id, label: element.innerText?.trim() || element.placeholder || '',
      href: element.getAttribute('href'), bounds: { x: left, y: top, width, height },
      disclosure: details ? { kind: 'native', open: details.open }
        : ['true', 'false'].includes(expanded) ? { kind: 'aria', open: expanded === 'true' } : null };
  }, { x, y, selectors: `${PAGE_CONTROLS}, ${TEXT_FIELDS}` });
}

async function disclosureChanged(page, target) {
  if (!target.disclosure) return false;
  return page.evaluate(({ identity, disclosure }) => {
    const ids = window[Symbol.for('perceptControlIdentities')];
    const selector = disclosure.kind === 'native' ? 'summary' : '[aria-expanded]';
    const element = [...document.querySelectorAll(selector)].find(node => ids?.get(node) === identity);
    if (!element) return false;
    if (disclosure.kind === 'native') {
      const details = element.parentElement.closest('details');
      return Boolean(details && details.open !== disclosure.open);
    }
    return element.getAttribute('aria-expanded') === String(!disclosure.open);
  }, target);
}

async function reviewEpisode(review, page, publicTask, hitProof, library = null, libraryStart = null) {
  const env = { ...process.env, PYTHONUTF8: '1' };
  for (const key of ['PERCEPT_REVIEW_PLAN', 'PERCEPT_REVIEW_ROOT', 'PERCEPT_REVIEW_PYTHON', 'PYTHONPATH', 'PYTHONHOME']) {
    delete env[key];
  }
  const child = spawn(process.env.PERCEPT_REVIEW_PYTHON,
    ['-m', 'percept.decklab_review', 'episode', JSON.stringify(publicTask)], {
      cwd: process.env.PERCEPT_REVIEW_ROOT, env, stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true,
    });
  const exited = new Promise(resolve => {
    child.once('error', () => resolve(-1));
    child.once('close', code => resolve(code));
  });
  const lines = createInterface(child.stdout);
  const timer = setTimeout(() => child.kill(), 65000);
  let current;
  let result;
  let requests = 0;
  const clicks = [];
  const scrolls = [];
  let stderr = '';
  child.stderr.setEncoding('utf8').on('data', data => { stderr = (stderr + data).slice(-1800); });
  child.stdin.on('error', () => {});
  const reply = value => child.stdin.write(JSON.stringify({ ok: true, value }) + '\n');
  try {
    for await (const line of lines) {
      review.checkCancelled();
      assert(++requests <= 140 && line.length < 8_000_000, 'Review episode protocol limit');
      const { operation, x, y, dx, dy, result: completed } = JSON.parse(line);
      if (operation === 'capture') {
        current = await snapshot(page, CAPTURE_OPTIONS);
        reply(current);
      } else if (operation === 'finish') {
        result = completed;
        child.stdin.end();
        break;
      } else {
        assert(current && Number.isFinite(x) && Number.isFinite(y) && x >= 0 && y >= 0
          && x < current.width && y < current.height, 'Invalid browser input point');
        if (operation === 'click') {
          const target = await pointTarget(page, x, y);
          if (!target || !observedTarget(current, target, x, y)) {
            current = await snapshot(page, CAPTURE_OPTIONS);
            reply({ accepted: false, changed: false, scene: current });
            continue;
          }
          if (target.href && !target.href.startsWith('#') && new URL(target.href, page.url()).origin !== review.origin) {
            // External destination visits are outside the local UI review.
            reply({ accepted: true, changed: false, scene: current });
            continue;
          }
          const expectedHit = hitProof?.selector ? await page.locator(hitProof.selector).evaluateAll((elements, point) => {
            const hit = document.elementFromPoint(point.x, point.y);
            return elements.some(element => element.contains(hit));
          }, { x, y }) : null;
          const beforeUrl = new URL(page.url());
          await page.mouse.click(x, y);
          await page.waitForLoadState('networkidle', { timeout: 1200 }).catch(() => {});
          await settlePaint(page);
          const afterUrl = new URL(page.url());
          const routeChanged = beforeUrl.origin === review.origin && afterUrl.origin === review.origin
            && beforeUrl.hash !== afterUrl.hash;
          const toggled = await disclosureChanged(page, target);
          const scene = await snapshot(page, CAPTURE_OPTIONS);
          const visibleChanged = JSON.stringify(scene) !== JSON.stringify(current);
          // The clicked disclosure can open below the viewport. Recognize its
          // actual state change without acquiring any new projected text.
          const changed = visibleChanged || toggled || routeChanged;
          const click = { x, y, label: target.label, href: target.href, expected_target: expectedHit,
            viewport_capture_changed: visibleChanged, disclosure_changed: toggled, route_changed: routeChanged };
          if (library) {
            click.library_event = await library.clickEvent(page, clicks.length + 1);
            const event = click.library_event;
            assert(event.control_identity === target.identity && Math.abs(event.client_x - x) < 1
              && Math.abs(event.client_y - y) < 1, 'The native click did not land on the admitted control');
            assert.equal(event.preview_id === libraryStart.target_id, expectedHit);
            click.library_after = await library.selection(page);
          }
          clicks.push(click);
          current = scene;
          reply({ accepted: true, changed, scene });
        } else if (operation === 'scroll') {
          assert([dx, dy].every(delta => Number.isFinite(delta) && Math.abs(delta) <= 1500) && (dx || dy),
            'Invalid wheel distance');
          const moved = await wheel(page, { x, y, dx, dy });
          current = await snapshot(page, CAPTURE_OPTIONS);
          if (library) scrolls.push({ x, y, dx, dy, moved, rows: await library.measureRows(page) });
          reply({ accepted: true, moved, scene: current });
        } else throw Error(`Unsupported review browser operation ${operation}`);
      }
    }
    assert.equal(await exited, 0, `Review episode broker failed\n${stderr}`);
    assert(result && Array.isArray(result.trace), 'Review episode did not return a projected trace');
    return { result, clicks, scrolls };
  } finally {
    clearTimeout(timer);
    lines.close();
    if (child.exitCode === null) child.kill();
    await exited;
  }
}

async function assess(review, scenario, condition, width, height, textScale) {
  const theme = scenario.theme || 'light';
  const trial = { rank: scenario.rank, scenario_id: scenario.id, title: scenario.title || scenario.task,
    condition, viewport_width: width, viewport_height: height, text_scale: textScale, theme,
    state: 'setup_failed', policy_outcome: null, proof: null, trace: null, page_errors: [], http_errors: [] };
  const networkStart = review.report.network.blocked.length;
  const context = await contextFor(review, scenario, width, height, theme);
  try {
    review.select(scenario.profile || 'matt', scenario.fixture_case || 'complete');
    const page = await context.newPage();
    review.observe(page, trial.page_errors, trial.http_errors);
    if (scenario.adapter) trial.adapter = await installScenarioAdapter(review, page, context, scenario);
    await setupPage(page, review, scenario, width, theme, textScale);
    trial.rendering = await page.evaluate(() => ({ width: innerWidth, height: innerHeight, dpr: devicePixelRatio,
      root_font_px: parseFloat(getComputedStyle(document.documentElement).fontSize),
      horizontal_overflow_px: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth),
    }));
    trial.start_route = new URL(page.url()).hash;
    const target = Array.isArray(scenario.target) ? scenario.target : [scenario.target];
    const mode = scenario.mode || (scenario.effect ? 'click' : 'read');
    const before = await conditionEvidence(page, scenario.effect || scenario.proof);
    trial.state = 'episode_failed';
    const spec = scenario.library_preview;
    const library = spec && require('./library_preview.cjs');
    const publicTask = { condition, task: scenario.task, target: target.length === 1 ? target[0] : target, mode };
    if (library) {
      trial.library_start = await library.start(page, spec);
      trial.library_layout = spec.layout;
      trial.library_policy = spec.policy;
      Object.assign(publicTask, { library_title: spec.title, policy: spec.policy });
    }
    const { result, clicks, scrolls } = await reviewEpisode(review, page, publicTask,
      mode === 'click' && checkSpec(scenario.proof), library, trial.library_start);
    if (library) {
      trial.library_final = await library.selection(page);
      trial.library_scrolls = scrolls;
    }
    const flag = `${scenario.id}-${condition}-${width}-${textScale}`;
    const trace = `traces/${flag}.json`;
    fs.writeFileSync(path.join(review.out, trace), JSON.stringify(review.safe(result), null, 2) + '\n', { flag: 'wx' });
    trial.trace = trace;
    const readings = mode === 'click' ? result.policy?.sightings : result.policy?.milestones;
    const observed = (readings || []).find(step => target.some(label => hasPhrase(step.observed_text, label)));
    const observedStep = observed && result.trace.findIndex(step => step.view?.view_id === observed.view_id);
    const observation = observed && observedStep >= 0 ? { step: observedStep + 1, view_id: observed.view_id,
      label: observed.label, look: observed.look, ref: observed.ref } : null;
    const matchingHit = clicks.find(click => click.expected_target !== false
      && target.some(label => hasPhrase(click.label, label)));
    const after = await conditionEvidence(page, scenario.effect || scenario.proof, clicks.length ? EFFECT_TIMEOUT : 0);
    await checkAdapterRendered(page, trial.adapter, after?.met);
    trial.proof = { mode, before, after, actual_clicks: clicks, observation,
      passed: mode === 'click' ? Boolean(matchingHit && before && !before.met && after?.met
        && (!trial.adapter || trial.adapter.history_row_rendered))
        : Boolean(observation && before?.met && after?.met) };
    if (library) {
      const first = clicks[0], id = trial.library_start.target_id;
      trial.proof.passed = Boolean(before && !before.met && after?.met && first?.library_event.preview_id === id
        && library.selected(first.library_after, id) && first.library_after.pane_title === spec.title
        && library.selected(trial.library_final, id) && trial.library_final.pane_title === spec.title);
    }
    trial.policy_outcome = { ...result.policy, metrics: result.metrics,
      stopped: result.trace.at(-1)?.action?.type === 'stop' };
    trial.state = 'qualified';
  } catch (error) {
    trial.error = review.safeText(error.message).slice(0, 1800);
  } finally {
    await context.close();
    trial.unexpected_network = review.report.network.blocked.slice(networkStart)
      .filter(row => row.category === 'unexpected_blocked_request');
    if (trial.state === 'qualified' && (trial.page_errors.length || trial.unexpected_network.length
      || trial.http_errors.some(row => row.category === 'unexpected_http_error'))) trial.state = 'browser_error';
  }
  return trial;
}

run(SUITE, async review => {
  const { scenarios, conditions, text_scale: textScale = 100 } = JSON.parse(
    fs.readFileSync(process.env.PERCEPT_REVIEW_PLAN, 'utf8'));
  assert(Array.isArray(scenarios) && scenarios.length > 0 && conditions.every(mode => CONDITION_NAMES.has(mode)));
  fs.mkdirSync(path.join(review.out, 'traces'));
  review.report.trials = [];
  review.report.screenshots = 0;
  review.report.limits = ['Policy discovery starts at the declared synthetic screen; trusted setup is outside the episode.',
    'Native input uses requested CSS points, and clicking does not give the policy a locator or page handle.',
    'The independent effect proof refers to the visible screen. Persistent writes are blocked.'];
  for (const scenario of scenarios) {
    assert(/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(scenario.id));
    for (const width of scenario.widths || [393]) {
      const height = scenario.height || 852;
      const control = await trustedControl(review, scenario, width, height, textScale);
      for (const condition of conditions) {
        review.checkCancelled();
        const trial = await assess(review, scenario, condition, width, height, textScale);
        review.report.trials.push({ ...trial, control });
        review.save();
      }
    }
  }
  review.report.no_persistent_write_requested = !review.report.network.blocked.some(row =>
    row.category === 'unexpected_blocked_request' && !['GET', 'HEAD'].includes(row.method));
});
