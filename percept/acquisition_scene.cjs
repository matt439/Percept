'use strict';

// Independent browser-side geometry and event witnesses for the acquisition benchmark.
const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot} = require('./decklab_worker.cjs');

const reflowMarkup = `<!doctype html><meta charset="utf-8"><style>
  body { margin:24px; font:16px/24px monospace; }
</style><main id="main">Review the temporary draft before applying changes</main>`;

const buttonMarkup = `<!doctype html><meta charset="utf-8"><style>
  body { margin:0; }
  #main > * { position:absolute; left:50%; transform:translateX(-50%); margin:0; }
  #label { top:143px; font:16px/24px monospace; }
  #status { top:203px; font:20px/24px monospace; }
  button { top:229px; width:76px; height:32px; font:20px/24px monospace; }
</style><main id="main"><p id="label">We can see it now</p>
  <p id="status">Ready</p><button type="button">Apply</button></main>`;

// The fixture deliberately uses one ordinary text node per element. Measure every
// source token regardless of what the production extractor or projector admits.
function geometry(page, selector) {
  return page.locator(selector).evaluate(element => {
    const rect = ({x, y, width, height}) => ({x, y, width, height});
    const node = element.firstChild;
    const words = [];
    for (const match of node.textContent.matchAll(/\S+/gu)) {
      const range = document.createRange();
      range.setStart(node, match.index);
      range.setEnd(node, match.index + match[0].length);
      words.push({text:match[0], box:rect(range.getBoundingClientRect())});
    }
    return {box:rect(element.getBoundingClientRect()),
      font_css_px:parseFloat(getComputedStyle(element).fontSize), words};
  });
}

async function measureReflow(browser) {
  const context = await browser.newContext({viewport:{width:660, height:400},
    offline:true, serviceWorkers:'block'});
  try {
    const page = await context.newPage();
    await page.setContent(reflowMarkup);
    await page.evaluate(() => document.fonts.ready);
    const records = {};
    for (const [name,width] of [['wide',660], ['narrow',330], ['restored',660]]) {
      await page.setViewportSize({width, height:400});
      const {words, font_css_px, box:container_box} = await geometry(page, '#main');
      const viewport = await page.evaluate(() => ({width:innerWidth, height:innerHeight}));
      records[name] = {words, font_css_px, container_box, viewport, capture:await snapshot(page)};
    }
    return records;
  } finally {
    await context.close();
  }
}

async function buttonRecord(page) {
  const state = await page.evaluate(() => ({
    applied:document.querySelector('#main').dataset.applied === 'true',
    status:document.querySelector('#status').textContent,
  }));
  return {capture:await snapshot(page), state};
}

async function setupButton(page, variant) {
  await page.setContent(buttonMarkup);
  await page.evaluate(working => {
    const button = document.querySelector('button');
    button.setAttribute('aria-label', working ? 'Record temporary edit' : 'Preview temporary edit');
    if (working) button.addEventListener('click', () => {
      document.querySelector('#main').dataset.applied = 'true';
      document.querySelector('#status').textContent = 'Saved';
    });
    window.receivedClicks = [];
    document.addEventListener('click', event => window.receivedClicks.push({
      x:event.clientX, y:event.clientY, trusted:event.isTrusted, on_control:button.contains(event.target),
    }), true);
  }, variant === 'working');
  await page.evaluate(() => document.fonts.ready);
  return {...await buttonRecord(page), geometry:{
    phrase:await geometry(page, '#label'), status:await geometry(page, '#status'),
    button:await geometry(page, 'button'), hidden_name:await page.locator('button').getAttribute('aria-label'),
  }};
}

async function clickAt(page, {x, y}) {
  const requested = {x, y};
  const hit_control = await page.evaluate(({x,y}) =>
    document.querySelector('button').contains(document.elementFromPoint(x,y)), requested);
  const first = await page.evaluate(() => window.receivedClicks.length);
  await page.mouse.click(x,y);
  const received = await page.evaluate(start => window.receivedClicks.slice(start), first);
  return {...await buttonRecord(page), click:{requested, hit_control, received}};
}

let context, page;
serveScenes(async (browser, operation, fields) => {
  switch (operation) {
    case 'version': return browser.version();
    case 'reflow': return measureReflow(browser);
    case 'start':
      if (context || !['working','inert'].includes(fields.variant)) throw new Error('Invalid trial start');
      context = await browser.newContext({viewport:{width:600, height:400},
        offline:true, serviceWorkers:'block'});
      page = await context.newPage();
      return setupButton(page, fields.variant);
    case 'click': return clickAt(page, fields);
    case 'finish':
      await context.close();
      context = null;
      page = null;
      return true;
    default: throw new Error('Unknown fixture operation');
  }
});
