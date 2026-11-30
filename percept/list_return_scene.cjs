'use strict';
const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot} = require('./decklab_worker.cjs');

const neighbours = ['Harbours', 'Harbour', 'Lighthouse', 'Lighthouses'];
const longList = ['Inlet', 'South Inlet', 'Jetty', 'West Jetty', 'Pier', 'Stone Pier',
  ...neighbours, 'Beacon', 'Beacon Hill', 'Headland', 'East Headland'];

const markup = `<!doctype html><html lang="en"><meta charset="utf-8"><title>Coastal places</title>
<style>
  * { box-sizing:border-box }
  body { margin:0; font:16px/1.25 Arial,sans-serif }
  #list { position:absolute; left:100px; top:240px; width:200px; height:160px;
    overflow-y:auto; overscroll-behavior:contain; scrollbar-width:none;
    outline:1px solid #666; }
  #list > div { height:40px; display:grid; place-items:center }
  button { width:144px; height:32px; font:inherit }
  dialog { width:200px; padding:12px; text-align:center }
  dialog::backdrop { background:#ddd }
  h1 { font:inherit; margin:0 0 8px }
</style>
<main id="main">
  <div id="list"></div>
  <dialog><h1></h1><button type="button" id="close">Close</button></dialog>
</main></html>`;

let context, page;

async function setup(layout, size) {
  await page.setContent(markup);
  await page.evaluate(({layout, order, firstVisible}) => {
    const list = document.querySelector('#list');
    const detail = document.querySelector('dialog');
    const heading = detail.querySelector('h1');
    const opened = [], events = [];
    let returnOffset = 0, closeCount = 0;
    for (const name of order) {
      const row = document.createElement('div');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = name;
      button.addEventListener('click', () => {
        returnOffset = list.scrollTop;
        heading.textContent = name;
        detail.showModal();
        opened.push(heading.textContent);
      });
      row.append(button);
      list.append(row);
    }
    detail.querySelector('button').addEventListener('click', () => {
      detail.close();
      list.scrollTop = layout === 'previous' ? returnOffset : 0;
      closeCount++;
    });
    list.scrollTop = list.children[firstVisible].offsetTop;

    for (const type of ['click', 'wheel']) {
      document.addEventListener(type, event => {
        events.push({type, trusted:event.isTrusted, x:event.clientX, y:event.clientY,
          target:event.target.closest('button')?.textContent ?? null,
          ...(type === 'wheel' ? {dy:event.deltaY} : {})});
      }, {capture:true, passive:true});
    }
    window.listWheelDelivered = () => events.some(event => event.type === 'wheel');
    window.readListReturn = () => {
      const rect = ({x, y, width, height}) => ({x, y, width, height});
      const viewport = list.getBoundingClientRect();
      const row_boxes = {}, visible = [], order = [];
      for (const button of list.querySelectorAll('button')) {
        const b = button.getBoundingClientRect(), name = button.innerText;
        row_boxes[name] = rect(b);
        order.push(name);
        if (b.top >= viewport.top && b.bottom <= viewport.bottom && b.left >= viewport.left
            && b.right <= viewport.right && button.contains(document.elementFromPoint(b.x+b.width/2, b.y+b.height/2))) {
          visible.push(name);
        }
      }
      return {state:{scroll_top:list.scrollTop, scroll_max:list.scrollHeight-list.clientHeight,
        detail:detail.open ? heading.innerText : null, open_history:[...opened], close_count:closeCount,
        order, visible, row_boxes, scroller_box:rect(viewport),
        close_box:detail.open ? rect(detail.querySelector('button').getBoundingClientRect()) : null},
        events:events.splice(0)};
    };
  }, {layout, order:size === 'long' ? longList : neighbours, firstVisible:size === 'long' ? 6 : 0});
}

async function handle(browser, operation, fields) {
  if (operation === 'start') {
    if (context || !['previous', 'top'].includes(fields.layout) || !['long', 'fits'].includes(fields.size)) {
      throw Error('Expected a fresh list context and supported return and size conditions');
    }
    context = await browser.newContext({viewport:{width:400,height:640}, deviceScaleFactor:1,
      offline:true, serviceWorkers:'block'});
    page = await context.newPage();
    await setup(fields.layout, fields.size);
  } else if (!page) {
    throw Error('Start a list context first');
  } else if (operation === 'finish') {
    const finished = context;
    await finished.close();
    context = page = null;
    return {closed:!browser.contexts().includes(finished)};
  } else if (operation === 'click') {
    await page.mouse.click(fields.x, fields.y);
  } else if (operation === 'wheel') {
    await page.mouse.move(fields.x, fields.y);
    await page.mouse.wheel(0, fields.dy);
    await page.waitForFunction(() => window.listWheelDelivered());
    // Chromium can deliver wheel before the compositor commits the scroll.
    await page.evaluate(async () => {
      const list = document.querySelector('#list');
      let previous = list.scrollTop, steady = 0;
      while (steady < 3) {
        await new Promise(resolve => requestAnimationFrame(resolve));
        steady = list.scrollTop === previous ? steady + 1 : 0;
        previous = list.scrollTop;
      }
    });
  } else {
    throw Error('Unknown list operation');
  }
  const scene = await snapshot(page);
  const measurement = await page.evaluate(() => window.readListReturn());
  return {browser_version:browser.version(), scene, ...measurement, dispatched:operation !== 'start'};
}

serveScenes(handle);
