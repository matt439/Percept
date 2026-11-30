'use strict';

const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot, editFocusedField} = require('./decklab_worker.cjs');
const {startClock} = require('./timing_clock.cjs');

const options = {entry:true, fieldSelector:'input[type=search]'};
const markup = `<!doctype html><meta charset="utf-8">
<style>
  * {box-sizing:border-box}
  body {margin:0; font:16px Arial}
  dialog {position:fixed; inset:0; width:100%; height:100%; max-width:none;
    max-height:none; margin:0; border:0; padding:0}
  input,button {position:absolute; left:130px; width:140px; font:inherit}
  input {top:206px; height:32px}
  input:focus-visible {box-shadow:0 0 0 3px blue}
  button {top:278px; height:44px}
  output, article {position:absolute; left:0; right:0; text-align:center}
  output {top:246px} article {top:348px}
</style>
<main id="main"><dialog><input id="query" type="search" aria-label="Search" value="Birch">
<output id="status"></output><section id="rows"></section><article id="detail" hidden></article>
</dialog></main>`;

let context, page, clock, scene, field;

async function capture() {
  await field?.dispose();
  const result = await snapshot(page, {...options, retainFocus:true});
  scene = result.scene;
  field = result.field;
  return scene;
}

function inspect() {
  return page.evaluate(origin => {
    const query = document.querySelector('#query');
    const rows = [...document.querySelectorAll('#rows button')];
    const box = rows[0]?.getBoundingClientRect();
    const status = document.querySelector('#status');
    const detail = document.querySelector('#detail');
    return {
      ms:Date.now() - origin, query:query.value, focus:document.activeElement.id,
      selection:[query.selectionStart, query.selectionEnd], pending:!status.hidden,
      pending_label:status.hidden ? '' : status.innerText, rows:rows.map(row => row.id),
      row_bounds:box ? {x:box.x, y:box.y, width:box.width, height:box.height} : null,
      hit_row:document.elementFromPoint(200, 300)?.closest('#rows button')?.id ?? null,
      opened:detail.hidden ? null : detail.dataset.item, detail_text:detail.innerText,
      ...window.searchEvents,
    };
  }, clock.origin);
}

async function dispose(browser) {
  await field?.dispose();
  await context?.close();
  context = page = clock = scene = field = null;
  return {contexts_remaining:browser.contexts().length};
}

async function start(browser, variant, schedule) {
  if (!['keep','clear'].includes(variant) ||
      ![schedule?.first_ms,schedule?.second_ms].every(ms => Number.isSafeInteger(ms) && ms > 0)) {
    throw Error('Invalid pending search fixture inputs');
  }
  await dispose(browser);
  context = await browser.newContext({viewport:{width:400,height:600}, offline:true, serviceWorkers:'block'});
  page = await context.newPage();
  await page.setContent(markup);
  clock = await startClock(page);
  await page.evaluate(({variant, schedule, origin}) => {
    const query = document.querySelector('#query'), rows = document.querySelector('#rows');
    const status = document.querySelector('#status'), detail = document.querySelector('#detail');
    const catalog = [{id:'birch', name:'Birch'}, {id:'cedar', name:'Cedar'}];
    const events = window.searchEvents = {requests:[], responses:[], inputs:[], clicks:[]};
    const now = () => Date.now() - origin;
    let generation = 0;

    function render(items) {
      rows.replaceChildren(...items.map(item => {
        const row = document.createElement('button');
        row.id = item.id;
        row.textContent = item.name;
        row.addEventListener('click', () => {
          detail.dataset.item = item.id;
          detail.textContent = 'Opened ' + item.name;
          detail.hidden = false;
        });
        return row;
      }));
    }

    function search(name, delay) {
      const request = ++generation;
      events.requests.push({query:name, ms:now()});
      status.textContent = 'Searching';
      status.hidden = false;
      setTimeout(() => {
        const accepted = request === generation;
        events.responses.push({query:name, ms:now(), accepted});
        if (accepted) {
          render(catalog.filter(item => item.name === name));
          status.hidden = true;
        }
      }, delay);
    }

    document.querySelector('dialog').showModal();
    render([catalog[0]]);
    query.focus();
    query.select();
    search(query.value, schedule.first_ms);
    query.addEventListener('input', event => {
      events.inputs.push({query:query.value, trusted:event.isTrusted, ms:now()});
      if (variant === 'clear') rows.replaceChildren();
      search(query.value, schedule.second_ms);
    });
    document.addEventListener('click', event => events.clicks.push({
      recipient:event.target.id, x:event.clientX, y:event.clientY, trusted:event.isTrusted, ms:now(),
    }), true);
  }, {variant, schedule, origin:clock.origin});
  await capture();
  return {browser:browser.version(), initial:await inspect()};
}

serveScenes(async (browser, operation, fields) => {
  if (operation === 'start') return start(browser, fields.variant, fields.schedule);
  if (operation === 'finish') return dispose(browser);
  if (!page) throw Error('Start the pending search scene first');
  if (operation === 'capture') return capture();
  if (operation === 'inspect') return inspect();
  if (operation === 'advance') {
    await clock.advanceTo(fields.ms);
    return {state:await inspect(), scene:await capture()};
  }
  if (operation === 'type_text') {
    const result = await editFocusedField(page, field, 'insert', fields.text, scene, options);
    return {accepted:result.accepted, changed:result.changed, scene:await capture()};
  }
  if (operation === 'click') {
    const fresh = await snapshot(page, options);
    if (JSON.stringify(fresh) !== JSON.stringify(scene)) {
      return {accepted:false, changed:false, scene:await capture()};
    }
    await page.mouse.click(fields.x, fields.y);
    const previous = scene;
    const next = await capture();
    return {accepted:true, changed:JSON.stringify(previous) !== JSON.stringify(next), scene:next};
  }
  throw Error('Unsupported pending search scene operation');
});
