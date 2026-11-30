'use strict';

const assert = require('node:assert/strict');
const path = require('node:path');
const root = process.argv[4] || process.env.PERCEPT_ROOT || path.resolve(__dirname, '../..');
const {serveScenes} = require(path.join(root, 'percept/benchmark_worker.cjs'));
const {snapshot, editFocusedField} = require(path.join(root, 'percept/decklab_worker.cjs'));
const origin = 'http://stock-location.test';
const viewport = {width:480, height:500};
const captureOptions = {entry:true, keyboard:true, fieldSelector:'input[type="search"]'};

// Runs in the trusted fixture. The app has its own submit handler and storage.
// Geometry, recipients and saved data are available only to the evaluator.
function witness() {
  const events = [], submits = [];
  const by = selector => document.querySelector(selector);
  const box = element => {
    const {x, y, width, height} = element.getBoundingClientRect();
    return {x, y, width, height};
  };
  const words = element => {
    const range = document.createRange();
    range.selectNodeContents(element);
    return box(range);
  };
  function read() {
    const message = by('output');
    return {
      values:{bay:by('#bay').value, zone:by('#zone').value},
      stored:JSON.parse(localStorage.getItem('stock-location')),
      focus:document.activeElement.id, message:message.textContent,
      geometry:{
        form:box(by('form')), bay:box(by('#bay')), zone:box(by('#zone')), save:box(by('#save')),
        labels:{bay:words(by('[for=bay]')), zone:words(by('[for=zone]'))},
        message:message.textContent ? box(message) : null,
      },
    };
  }
  for (const type of ['click', 'keydown', 'beforeinput', 'input']) {
    document.addEventListener(type, event => {
      if (!event.target.matches('input,button')) return;
      const record = {type, target:event.target.id, trusted:event.isTrusted};
      if (type === 'keydown') {
        if (event.code !== 'KeyA' || !event.ctrlKey) return;
        record.type = 'select-all';
      } else if (type === 'click') {
        record.x = event.clientX;
        record.y = event.clientY;
      } else {
        record.data = event.data;
      }
      events.push(record);
    }, true);
  }
  document.addEventListener('submit', event => {
    const state = read();
    submits.push({...state, trusted:event.isTrusted, accepted:state.message === 'Saved',
      event_index:events.length - 1});
  });
  window.readFixtureState = () => ({...read(), events, submits});
}

const state = page => page.evaluate(() => window.readFixtureState());

async function open(browser, layout, invalid) {
  const context = await browser.newContext({viewport, deviceScaleFactor:1, locale:'en-US',
    timezoneId:'UTC', reducedMotion:'reduce', offline:true, serviceWorkers:'block'});
  try {
    const url = origin + '/form.html?layout=' + layout;
    await context.route('**/*', route => route.request().url() === url && route.request().method() === 'GET'
      ? route.fulfill({contentType:'text/html; charset=utf-8', path:path.join(__dirname, 'form.html')})
      : route.abort());
    await context.addInitScript(witness);
    const page = await context.newPage();
    await page.goto(url);
    await page.evaluate(bad => {
      localStorage.setItem('stock-location', JSON.stringify({bay:'B1', zone:'Z1'}));
      document.getElementById('bay').value = bad === 'bay' ? 'B' : 'B3';
      document.getElementById('zone').value = bad === 'zone' ? 'Z' : 'Z9';
    }, invalid);
    return {context, page};
  } catch (error) {
    await context.close();
    throw error;
  }
}

async function close(browser, fixture) {
  await fixture.context.close();
  return fixture.page.isClosed() && !browser.contexts().includes(fixture.context);
}

async function probe(browser, layout, invalid) {
  const fixture = await open(browser, layout, invalid);
  const {page} = fixture;
  const measures = {};
  try {
    await page.locator('#save').click();
    measures.rejected = await state(page);
    await page.locator('#' + invalid).click();
    await page.keyboard.press('Control+a');
    await page.keyboard.insertText(invalid === 'bay' ? 'B2' : 'Z4');
    await page.locator('#save').click();
    measures.corrected = await state(page);
    await page.reload();
    measures.reloaded = await state(page);
  } finally {
    measures.disposed = await close(browser, fixture);
  }
  return measures;
}

let fixture, scene, field;

async function capture() {
  await field?.dispose();
  const observed = await snapshot(fixture.page, {...captureOptions, retainFocus:true});
  scene = observed.scene;
  field = observed.field;
  return scene;
}

async function run(browser, operation, req) {
  if (operation === 'start') {
    assert(!fixture && ['above','beside'].includes(req.layout) && ['bay','zone'].includes(req.invalid));
    const measures = await probe(browser, req.layout, req.invalid);
    fixture = await open(browser, req.layout, req.invalid);
    return {browser:browser.version(), initial:await state(fixture.page), probe:measures};
  }
  assert(fixture, 'Start an episode first');
  const {page} = fixture;
  if (operation === 'capture') return capture();
  if (operation === 'click' || operation === 'scroll') {
    assert(Number.isFinite(req.x) && req.x >= 0 && req.x < viewport.width);
    assert(Number.isFinite(req.y) && req.y >= 0 && req.y < viewport.height);
    const before = scene;
    if (JSON.stringify(await snapshot(page, captureOptions)) !== JSON.stringify(before)) {
      return {accepted:false, changed:false, moved:false, scene:await capture()};
    }
    let moved = false;
    if (operation === 'scroll') {
      assert([req.dx, req.dy].every(n => Number.isFinite(n) && Math.abs(n) <= 1500) && (req.dx || req.dy));
      const offset = () => page.evaluate(() => [scrollX, scrollY, document.querySelector('dialog').scrollTop]);
      const initial = await offset();
      await page.mouse.move(req.x, req.y);
      await page.mouse.wheel(req.dx, req.dy);
      await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
      moved = JSON.stringify(initial) !== JSON.stringify(await offset());
    } else {
      await page.mouse.click(req.x, req.y);
    }
    const next = await capture();
    return {accepted:true, changed:JSON.stringify(before) !== JSON.stringify(next), moved, scene:next};
  }
  if (operation === 'key' || operation === 'type_text') {
    if (operation === 'key') assert.equal(req.chord, 'Control+A');
    const edit = await editFocusedField(page, field, operation === 'key' ? 'select' : 'insert',
      req.text, scene, captureOptions);
    return {accepted:edit.accepted, changed:edit.changed, scene:await capture()};
  }
  if (operation === 'inspect') return state(page);
  if (operation === 'reload') {
    await field?.dispose();
    field = null;
    scene = null;
    await page.reload();
    return state(page);
  }
  if (operation === 'finish') {
    await field?.dispose();
    const disposed = await close(browser, fixture);
    field = null;
    fixture = null;
    scene = null;
    return {disposed};
  }
  throw Error('Unsupported form operation');
}

serveScenes(run);
