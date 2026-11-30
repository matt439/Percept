'use strict';
const {snapshot} = require('./decklab_worker.cjs');
const {serveScenes} = require('./benchmark_worker.cjs');

const pageContent = `<!doctype html><meta charset="utf-8"><style>
  * { box-sizing:border-box }
  body { margin:0; font:16px monospace }
  #main { position:relative; min-height:1100px }
  #items { position:absolute; left:24px; top:60px }
  #recover { position:absolute; top:316px; left:128px; width:144px; height:48px;
    border:0; padding:0 0 0 20px; text-align:left; font:16px/1 monospace; white-space:nowrap }
  #strip { position:sticky; z-index:1; top:276px; margin-left:188px; width:100px; height:48px;
    visibility:hidden; background:#454545 }
  #strip.on { visibility:visible }
  #strip.offset { margin-left:240px }
  </style><main id="main"><ul id="items"><li>Original item</li></ul>
  <button id="recover">Undo change</button><div id="strip"></div></main>`;

async function geometry(page) {
  return page.evaluate(() => {
    const button = document.querySelector('#recover'), strip = document.querySelector('#strip');
    const rect = ({x,y,width,height}) => ({x,y,width,height});
    const wordRanges = [];
    for (const match of button.firstChild.textContent.matchAll(/\S+/gu)) {
      const range = document.createRange();
      range.setStart(button.firstChild, match.index);
      range.setEnd(button.firstChild, match.index + match[0].length);
      wordRanges.push({text:match[0], bounds:rect(range.getBoundingClientRect())});
    }
    return {scroll_y:scrollY, button:rect(button.getBoundingClientRect()),
      strip:rect(strip.getBoundingClientRect()), words:wordRanges,
      sticky_position:getComputedStyle(strip).position, strip_visible:getComputedStyle(strip).visibility === 'visible',
      strip_background:getComputedStyle(strip).backgroundColor,
      hit_at_probe:document.elementFromPoint(200,300)?.id ?? null};
  });
}

async function items(page) {
  return page.locator('#items > li').allTextContents();
}

async function clickAt(page, {x, y}) {
  const before = await items(page);
  const n = await page.evaluate(() => window.clickLog.length);
  await page.mouse.click(x, y);
  const after = await items(page);
  const events = await page.evaluate(start => window.clickLog.slice(start), n);
  return {requested:{x,y}, events, before, after, capture:await snapshot(page)};
}

let context, page, original;
async function dispose() {
  if (context) await context.close();
  context = page = original = null;
}

serveScenes(async (browser, operation, fields) => {
  if (operation === 'start') {
    const {variant} = fields;
    if (!['intact','covered','restored','offset-cover','offset-restored'].includes(variant)) throw Error('Unknown cover variant');
    await dispose();
    context = await browser.newContext({viewport:{width:400,height:600}, deviceScaleFactor:2,
      offline:true, serviceWorkers:'block'});
    page = await context.newPage();
    await page.setContent(pageContent);
    original = await items(page);
    await page.evaluate(variant => {
      const items = document.querySelector('#items'), temp = document.createElement('li');
      temp.textContent = 'Temporary edit';
      items.append(temp);
      const button = document.querySelector('#recover'), strip = document.querySelector('#strip');
      button.addEventListener('click', () => { temp.remove(); button.hidden = true; });
      window.clickLog = [];
      document.addEventListener('click', event => {
        window.clickLog.push({recipient:event.composedPath()[0].id, x:event.clientX, y:event.clientY,
          trusted:event.isTrusted});
      }, true);
      strip.classList.toggle('on', variant !== 'intact');
      strip.classList.toggle('offset', variant.startsWith('offset-'));
    }, variant);
    const beforeScroll = await geometry(page);
    await page.evaluate(() => window.scrollTo(0,40));
    const beforeRemoval = await geometry(page);
    if (variant.endsWith('restored')) await page.locator('#strip').evaluate(el => el.classList.remove('on','offset'));
    return {browser_version:browser.version(), original, current:await items(page),
      before_scroll:beforeScroll, before_removal:beforeRemoval, geometry:await geometry(page),
      capture:await snapshot(page)};
  }
  if (operation === 'click' && page) return clickAt(page, fields);
  if (operation === 'evaluate' && page) {
    return {original, current:await items(page), events:await page.evaluate(() => window.clickLog)};
  }
  if (operation === 'dispose') { await dispose(); return true; }
  throw Error('Unknown cover scene operation');
});
