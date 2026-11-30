'use strict';

const {snapshot} = require('./decklab_worker.cjs');
const {serveScenes} = require('./benchmark_worker.cjs');

const markup = `<!doctype html><meta charset="utf-8"><style>
  * { box-sizing:border-box }
  body { margin:0; font:16px monospace }
  #items { position:absolute; left:24px; top:60px }
  #recover, #strip { position:fixed; top:276px; left:128px; width:144px; height:48px }
  #recover { border:0; padding:0 0 0 20px; text-align:left; font:16px/1 monospace; white-space:nowrap }
  #strip { z-index:1; background:#454545; visibility:hidden }
  #strip.shown { visibility:visible }
  #strip.offset { left:240px }
  #strip.transparent { opacity:0 }
  #strip.pass { pointer-events:none }
  </style><main id="main"><ul id="items"><li>Original item</li></ul>
  <button id="recover">Undo change</button><div id="strip"></div></main>`;

let context, page, original;

async function geometry() {
  return page.evaluate(() => {
    const button = document.querySelector('#recover'), strip = document.querySelector('#strip');
    const bounds = ({x, y, width, height}) => ({x, y, width, height});
    const words = [];
    const label = button.firstChild;
    for (const word of label.textContent.matchAll(/\S+/gu)) {
      const range = document.createRange();
      range.setStart(label, word.index);
      range.setEnd(label, word.index + word[0].length);
      words.push({text:word[0], bounds:bounds(range.getBoundingClientRect())});
    }
    const style = getComputedStyle(strip);
    return {button:bounds(button.getBoundingClientRect()), strip:bounds(strip.getBoundingClientRect()),
      words, strip_visible:style.visibility === 'visible', strip_background:style.backgroundColor,
      strip_position:style.position, strip_z_index:style.zIndex, strip_background_image:style.backgroundImage,
      opacity:Number(style.opacity), pointer_events:style.pointerEvents,
      hit_at_probe:document.elementFromPoint(200, 300)?.id ?? null};
  });
}

function captureState() {
  return page.evaluate(() => ({
    clicks:window.clickLog.length, attribute_changes:window.attributeChanges,
    hit:document.elementFromPoint(200, 300)?.id ?? null,
    pointer_events:getComputedStyle(document.querySelector('#strip')).pointerEvents,
  }));
}

async function visualCapture() {
  const before = await captureState();
  const capture = await snapshot(page, {foregroundSelector:'#strip'});
  const after = await captureState();
  const capture_checks = {no_clicks:before.clicks === after.clicks,
    no_attribute_changes:before.attribute_changes === after.attribute_changes,
    native_routing_preserved:before.hit === after.hit && before.pointer_events === after.pointer_events};
  if (Object.values(capture_checks).includes(false)) throw Error('Visual capture altered the fixture');
  return {capture, capture_checks};
}

function items() {
  return page.locator('#items > li').allTextContents();
}

async function dispose(browser) {
  if (context) await context.close();
  context = page = original = null;
  return {contexts_remaining:browser.contexts().length};
}

async function start(browser, position, variant) {
  if (!['center', 'offset'].includes(position) ||
      !['intact', 'restored', 'opaque-block', 'opaque-pass', 'transparent-block', 'transparent-pass'].includes(variant)) {
    throw Error('Unknown overlay condition');
  }
  await dispose(browser);
  context = await browser.newContext({viewport:{width:400, height:600}, deviceScaleFactor:2,
    offline:true, serviceWorkers:'block'});
  page = await context.newPage();
  await page.setContent(markup);
  original = await items();
  await page.evaluate(({position, variant}) => {
    const temp = document.createElement('li');
    temp.textContent = 'Temporary edit';
    document.querySelector('#items').append(temp);
    const button = document.querySelector('#recover'), strip = document.querySelector('#strip');
    button.addEventListener('click', () => { temp.remove(); button.hidden = true; });
    window.clickLog = [];
    document.addEventListener('click', event => {
      window.clickLog.push({recipient:event.composedPath()[0].id, x:event.clientX, y:event.clientY,
        trusted:event.isTrusted});
    }, true);
    strip.classList.toggle('shown', variant !== 'intact');
    strip.classList.toggle('offset', position === 'offset');
    strip.classList.toggle('transparent', variant.startsWith('transparent-'));
    strip.classList.toggle('pass', variant.endsWith('-pass'));
    window.attributeChanges = 0;
    new MutationObserver(records => { window.attributeChanges += records.length; })
      .observe(document.documentElement, {attributes:true, subtree:true});
  }, {position, variant});
  const beforeRemoval = await geometry();
  if (variant === 'restored') await page.locator('#strip').evaluate(el => el.classList.remove('shown'));
  return {browser_version:browser.version(), original, current:await items(), before_removal:beforeRemoval,
    geometry:await geometry(), ...await visualCapture()};
}

serveScenes(async (browser, operation, fields) => {
  if (operation === 'start') return start(browser, fields.position, fields.variant);
  if (operation === 'dispose') return dispose(browser);
  if (!page) throw Error('No open overlay scene');
  if (operation === 'click') {
    const {x, y} = fields, before = await items();
    const eventCount = await page.evaluate(() => window.clickLog.length);
    await page.mouse.click(x, y);
    const events = await page.evaluate(start => window.clickLog.slice(start), eventCount);
    return {requested:{x,y}, before, after:await items(), events, ...await visualCapture()};
  }
  if (operation === 'evaluate') {
    return {original, current:await items(), events:await page.evaluate(() => window.clickLog)};
  }
  throw Error('Unknown overlay operation');
});
