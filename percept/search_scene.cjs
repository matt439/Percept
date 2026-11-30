'use strict';
const {snapshot} = require('./decklab_worker.cjs');
const {serveScenes} = require('./benchmark_worker.cjs');

const viewport = {width: 400, height: 640};
let context, page;

async function open(browser, layout) {
  if (!['beside', 'upper'].includes(layout)) throw new Error('Unknown placement');
  if (context) throw new Error('Previous episode is still open');
  context = await browser.newContext({viewport, deviceScaleFactor:1, offline:true, serviceWorkers:'block'});
  page = await context.newPage();
  await page.setContent(`<!doctype html><meta charset="utf-8"><title>Temporary preferences</title>
    <style>
      body {margin:0; font:16px Arial,sans-serif}
      button {font:inherit; width:84px; height:36px}
      #main > button, output {position:absolute}
      #edit {left:158px; top:302px} #undo {left:260px; top:342px}
      .upper #undo {left:34px; top:90px}
      #help {left:105px; top:411px} #details {left:48px; top:204px}
      output {left:185px; top:256px}
      dialog {font:inherit; text-align:center} dialog::backdrop {background:#ccc}
    </style><main id="main" class="${layout}">
      <output>Original</output><button id="edit">Apply</button><button id="undo" hidden>Undo</button>
      <button id="help">Help</button><button id="details">Details</button>
      <dialog><p>Session paused</p><button id="resume">Resume</button></dialog>
    </main>`);
  await page.evaluate(() => {
    const root = document.querySelector('main');
    const edit = root.querySelector('#edit'), undo = root.querySelector('#undo');
    const status = root.querySelector('output'), dialog = root.querySelector('dialog');
    window.events = [];
    edit.onclick = () => {
      window.events.push('apply');
      status.textContent = 'Preview'; edit.hidden = true; undo.hidden = false;
    };
    undo.onclick = () => {
      window.events.push('undo');
      status.textContent = 'Original'; undo.hidden = true; edit.hidden = false;
    };
    root.querySelector('#resume').onclick = () => { window.events.push('resume'); dialog.close(); };
  });
}

async function inventory() {
  return page.evaluate(() => {
    const rect = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    return Object.fromEntries([...document.querySelectorAll('button, output')].filter(el => el.getClientRects().length)
      .map(el => {
        const box = el.getBoundingClientRect();
        const hit = el.contains(document.elementFromPoint(box.x + box.width/2, box.y + box.height/2));
        return [el.textContent, {box:rect(box), centre_hits:hit}];
      }));
  });
}

async function state() {
  return page.evaluate(() => ({
    status:document.querySelector('output').textContent,
    dialog_open:document.querySelector('dialog').open,
    apply_visible:!!document.querySelector('#edit').getClientRects().length,
    undo_visible:!!document.querySelector('#undo').getClientRects().length,
    events:[...window.events]
  }));
}

async function dispose() {
  await context.close();
  context = page = null;
}

async function handle(browser, operation, fields) {
  if (operation === 'qualify') {
    await open(browser, fields.layout);
    try {
      const before = await inventory();
      const click = async box => page.mouse.click(box.x + box.width/2, box.y + box.height/2);
      await click(before.Apply.box);
      const after = await inventory(), active = await state();
      await click(after.Undo.box);
      return {before, after, active, end:await state(), browser_version:browser.version()};
    } finally { await dispose(); }
  }
  if (operation === 'start') {
    await open(browser, fields.layout);
    return {scene:await snapshot(page), start:await state()};
  }
  if (operation === 'interrupt') {
    await page.locator('dialog').evaluate(d => { d.showModal(); window.events.push('interrupt'); });
    return {scene:await snapshot(page), state:await state()};
  }
  if (operation === 'click') {
    const prior = await state();
    await page.mouse.click(fields.x, fields.y);
    const after = await state();
    return {changed:JSON.stringify(after) !== JSON.stringify(prior), scene:await snapshot(page)};
  }
  if (operation === 'finish') {
    try { return await state(); } finally { await dispose(); }
  }
  throw new Error('Unknown operation');
}

serveScenes(handle);
