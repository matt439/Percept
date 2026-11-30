'use strict';

const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot} = require('./decklab_worker.cjs');
const {startClock} = require('./timing_clock.cjs');

const markup = `<!doctype html><meta charset="utf-8"><style>
  * { box-sizing:border-box }
  body { margin:0; font:16px monospace }
  main { min-height:100vh }
  ul { position:absolute; top:32px; left:20px }
  #recover { position:fixed; left:140px; top:276px; width:120px; height:48px; font:16px monospace }
  </style><main id="main"><ul><li>Original item</li></ul>
  <button id="recover" hidden>Undo</button></main>`;

let context, page, clock;

function state() {
  return page.evaluate(origin => {
    const button = document.querySelector('#recover');
    return {ms:Date.now() - origin, visible:button.checkVisibility(), label:button.textContent,
      recipient:document.elementFromPoint(200, 300)?.id, items:[...document.querySelectorAll('li')].map(el => el.textContent),
      events:window.timing.events, clicks:window.timing.clicks};
  }, clock.origin);
}

async function dispose(browser) {
  if (context) await context.close();
  context = page = clock = null;
  return {contexts_remaining:browser.contexts().length};
}

async function start(browser, variant, expiryMs) {
  if (!['persistent', 'timed'].includes(variant) || !Number.isSafeInteger(expiryMs) || expiryMs < 1) {
    throw Error('Invalid timing scene');
  }
  await dispose(browser);
  context = await browser.newContext({viewport:{width:400, height:600}, deviceScaleFactor:2,
    offline:true, serviceWorkers:'block'});
  page = await context.newPage();
  await page.setContent(markup);
  const original = await page.locator('li').allTextContents();
  clock = await startClock(page);
  await page.evaluate(({variant, expiryMs, origin}) => {
    const button = document.querySelector('#recover'), item = document.createElement('li');
    item.textContent = 'Temporary edit';
    document.querySelector('ul').append(item);
    const events = [], clicks = [];
    window.timing = {events, clicks};
    const now = () => Date.now() - origin;
    const mark = name => events.push({name, ms:now()});
    button.hidden = false;
    mark('appeared');
    const timer = variant === 'timed' ? setTimeout(() => {
      button.hidden = true;
      mark('expired');
    }, expiryMs) : null;
    button.addEventListener('click', () => {
      clearTimeout(timer);
      item.remove();
      button.hidden = true;
      mark('used');
    }, {once:true});
    document.addEventListener('click', event => {
      clicks.push({recipient:event.target.id, x:event.clientX, y:event.clientY,
        trusted:event.isTrusted, ms:now()});
    }, true);
  }, {variant, expiryMs, origin:clock.origin});
  return {browser_version:browser.version(), original, state:await state(), capture:await snapshot(page)};
}

serveScenes(async (browser, operation, fields) => {
  if (operation === 'start') return start(browser, fields.variant, fields.expiry_ms);
  if (operation === 'dispose') return dispose(browser);
  if (!page) throw Error('Start the timing scene first');
  if (operation === 'evaluate') return state();
  if (operation === 'observe') {
    await clock.advanceTo(fields.ms);
    return {state:await state(), capture:await snapshot(page)};
  }
  if (operation === 'click') {
    await clock.advanceTo(fields.ms);
    const {x, y} = fields;
    const before = await state();
    await page.mouse.click(x, y);
    return {requested:{x,y}, before, after:await state(), capture:await snapshot(page)};
  }
  throw Error('Unknown timing scene operation');
});
