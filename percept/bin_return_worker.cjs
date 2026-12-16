'use strict';

// The fixture alone sees card identities, native click recipients and the bin API.
const assert = require('node:assert/strict');
const path = require('node:path');
const {isDeepStrictEqual: same} = require('node:util');
const {capture, rect, settle} = require('./auradream_capture.cjs');
const {inventory, ready, request, runPolicy, save, signalReady} = require('./auradream_worker.cjs');

const env = process.env;
const restore = '#lb-restore';
const placement = env.PERCEPT_BIN_CAPTION_PLACEMENT;
const recordWheelTargets = env.PERCEPT_RECORD_WHEEL_TARGETS === '1';
const captionChecks = placement ? require('./bin_caption_geometry.cjs') : null;
const galleryStyle = [
  '#gallery { grid-template-columns:repeat(2,minmax(0,1fr))!important;',
  'height:520px; overflow-y:auto; overscroll-behavior:contain; overflow-anchor:none;',
  'scroll-behavior:auto; scrollbar-gutter:stable; align-content:start; }',
  '#gallery .card.binned { min-height:194px; }',
  '#gallery .card.binned > img { width:100%; height:148px; object-fit:cover; }',
  '[data-percept-selection-caption] { position:absolute; left:50%; top:72px;',
  'transform:translate(-50%,-50%); background:white; color:#111; padding:2px 4px;',
  'pointer-events:none; font:16px/20px sans-serif; z-index:1; }',
  '#gallery[data-percept-bin-caption-below] [data-percept-selection-caption] {top:148px; transform:translateX(-50%);}',
].join('\n');

async function prepare(page, records, names, layout) {
  await ready(page);
  await page.locator('#btn-bin').click();
  await page.waitForFunction(n => binMode && document.querySelectorAll('#gallery .card.binned > img').length === n,
    records.length);
  const style = await page.addStyleTag({content:galleryStyle});
  if (placement) {
    await page.waitForLoadState('load');
    await page.evaluate(async () => {
      const images = [...document.querySelectorAll('#gallery .card.binned > img')];
      await Promise.all([document.fonts.ready, ...images.map(async image => {
        const loading = image.loading;
        image.loading = 'eager';
        try { await image.decode(); } finally { image.loading = loading; }
      })]);
    });
  }
  const cards = await page.evaluate(({records, names, layout, placement, recordWheelTargets}) => {
    const grid = document.querySelector('#gallery');
    const dialog = document.querySelector('#lightbox');
    const ids = [];
    for (const card of grid.querySelectorAll('.card.binned')) {
      const id = Number(card.dataset.id);
      const record = records.find(row => row.id === id);
      const image = card.querySelector(':scope > img');
      image.setAttribute('data-percept-selection-thumbnail', '');
      const caption = document.createElement('span');
      caption.setAttribute('data-percept-selection-caption', '');
      caption.textContent = record.prompt;
      card.append(caption);
      ids.push(id);
    }
    const harbour = grid.querySelector('.card[data-id="' + names.Harbour + '"]');
    grid.scrollIntoView({block:'center', behavior:'instant'});
    grid.scrollTop += harbour.getBoundingClientRect().y - grid.getBoundingClientRect().y;
    const events = [];
    let origin = null;
    const remember = event => {
      const image = event.target.closest('#gallery .card.binned > img');
      const button = event.target.closest('button')?.id;
      const role = image ? 'image' : button === 'lb-close' ? 'close' : button === 'lb-restore' ? 'restore' : 'other';
      const id = image ? Number(image.parentNode.dataset.id) : dialog.open ? lbList[lbIndex]?.id : null;
      if (image) origin = grid.scrollTop;
      events.push({role, id:id ?? null, trusted:event.isTrusted, x:event.clientX, y:event.clientY, offset:grid.scrollTop,
        ...(placement ? {grid_y:grid.getBoundingClientRect().y} : {})});
    };
    const wheels = [];
    let pendingWheel = null;
    const beforeWheel = (x,y) => {
      const target = document.elementFromPoint(x,y);
      const element = target.closest('#gallery .card.binned > img, button') || target;
      const box = element.getBoundingClientRect();
      pendingWheel = {target, before:grid.scrollTop, grid_y_before:grid.getBoundingClientRect().y,
        target_bounds:{x:box.x,y:box.y,width:box.width,height:box.height}};
    };
    const rememberWheel = event => {
      const wheel = {trusted:event.isTrusted, x:event.clientX, y:event.clientY, dx:event.deltaX, dy:event.deltaY,
        before:grid.scrollTop, grid_y_before:grid.getBoundingClientRect().y};
      if (pendingWheel) {
        const image = event.target.closest('#gallery .card.binned > img');
        const button = event.target.closest('button');
        Object.assign(wheel, {before:pendingWheel.before, grid_y_before:pendingWheel.grid_y_before,
          same_target:event.target === pendingWheel.target && grid.scrollTop === pendingWheel.before,
          target_bounds:pendingWheel.target_bounds,
          recipient:image ? {role:'image',id:Number(image.parentElement.dataset.id)}
            : button ? {role:'button',id:button.id} : {role:'other',id:null}});
        pendingWheel = null;
      }
      wheels.push(wheel);
    };
    // The app handles its ordinary close and focus restoration first. Only the
    // bin scroll offset differs between the two treatments.
    const onClose = () => {
      if (origin !== null) grid.scrollTop = layout === 'previous' ? origin : 0;
    };
    document.addEventListener('click', remember, true);
    // Recording the actual recipient requires a synchronous wheel dispatch:
    // Chrome may scroll a composited grid before dispatching a passive event.
    // The listener leaves the ordinary browser default action enabled.
    if (placement) document.addEventListener('wheel', rememberWheel, {capture:true, passive:!recordWheelTargets});
    dialog.addEventListener('close', onClose);
    window.perceptBinFixture = {
      events, wheels, beforeWheel, remove() {
        grid.removeAttribute('data-percept-bin-caption-below');
        dialog.removeEventListener('close', onClose);
        document.removeEventListener('click', remember, true);
        document.removeEventListener('wheel', rememberWheel, true);
        grid.querySelectorAll('[data-percept-selection-caption]').forEach(el => el.remove());
        grid.querySelectorAll('[data-percept-selection-thumbnail]').forEach(el => el.removeAttribute('data-percept-selection-thumbnail'));
      }
    };
    return ids;
  }, {records, names, layout, placement, recordWheelTargets});
  await settle(page);
  const sample = () => page.evaluate(measureWords => {
    const grid = document.querySelector('#gallery');
    const bounds = el => {
      const {x,y,width,height} = el.getBoundingClientRect();
      return {x,y,width,height};
    };
    return {grid:bounds(grid), start:grid.scrollTop, maximum:grid.scrollHeight-grid.clientHeight,
      rows:[...grid.querySelectorAll('.card.binned')].map(card => {
        const label = card.querySelector('[data-percept-selection-caption]');
        const row = {id:Number(card.dataset.id), caption:label.textContent, label:bounds(label),
          image:bounds(card.querySelector(':scope > img'))};
        if (measureWords) {
          const range = document.createRange();
          range.selectNodeContents(label);
          row.word = bounds(range);
        }
        return row;
      })};
  }, Boolean(placement));
  const original = await sample();
  // The 194px cards already reserve space below their 148px images.
  // Only the absolute caption moves; the thumbnail and row positions stay fixed.
  if (placement === 'below') {
    await page.locator('#gallery').evaluate(grid => grid.setAttribute('data-percept-bin-caption-below',''));
    await page.waitForFunction(n => {
      const labels = document.querySelectorAll('#gallery [data-percept-selection-caption]');
      return labels.length === n && [...labels].every(label => getComputedStyle(label).top === '148px');
    }, records.length);
    await settle(page);
  }
  const geometry = placement === 'below' ? await sample() : original;
  if (placement) captionChecks.checkPlacement(placement,original,geometry);
  assert(geometry.start > 0 && geometry.start < geometry.maximum, 'Expected a partway-down start: ' +
    JSON.stringify({start:geometry.start,maximum:geometry.maximum,grid:geometry.grid,first:geometry.rows[0],anchor:geometry.rows[8]}));
  return {cards, geometry, original, remove:async () => {
    await style.evaluate(el => el.remove());
    return page.evaluate(() => {
      window.perceptBinFixture.remove();
      delete window.perceptBinFixture;
      return !document.querySelector('[data-percept-selection-caption],[data-percept-selection-thumbnail]');
    });
  }};
}

async function dispatchClick(page, {x,y}) {
  const before = await page.evaluate(() => window.perceptBinFixture.events.length);
  await page.mouse.click(x,y);
  const events = await page.evaluate(start => window.perceptBinFixture.events.slice(start), before);
  assert.equal(events.length, 1, 'Expected one browser click recipient');
  const event = events[0];
  assert(event.trusted && Math.abs(event.x-x) < 1 && Math.abs(event.y-y) < 1, 'Coordinate click was not delivered');
  return event;
}

async function completeClick(page, event) {
  if (event.role === 'image') {
    await page.waitForFunction(() => els.lightbox.open && lbList[lbIndex]?.binned_at &&
      lbPasses.has(lbList[lbIndex].id) && els.lbImg.complete && !els.lbRestore.hidden);
  } else if (event.role === 'close') {
    await page.waitForFunction(() => !els.lightbox.open);
  } else if (event.role === 'restore') {
    await page.waitForFunction(id => !els.lightbox.open || lbList[lbIndex]?.id !== id || !lbList[lbIndex]?.binned_at, event.id);
  }
  await settle(page);
  return page.evaluate(() => ({opened_id:els.lightbox.open ? lbList[lbIndex]?.id ?? null : null,
    offset_after:document.querySelector('#gallery').scrollTop}));
}

async function witnessedClick(page, event, point) {
  const state = await completeClick(page,event);
  const witness = {...point, trusted:event.trusted, recipient:{role:event.role,id:event.id}, offset:event.offset, ...state};
  if (event.role === 'image') witness.native_restore = await rect(page,restore);
  if (placement) {
    witness.grid_y = event.grid_y;
    witness.grid_y_after = (await rect(page,'#gallery')).y;
    if (event.role === 'image') witness.native_close = await rect(page,'#lb-close');
  }
  return witness;
}

async function clickBox(page, box, index) {
  const point = {x:box.x+box.width/2,y:box.y+box.height/2,pointer_index:index};
  return witnessedClick(page,await dispatchClick(page,point),point);
}

// Exercise the ordinary lightbox close on a separate page even if the measured
// policy never reaches it. This probe never restores an image.
async function probe(page, fixture, names, layout) {
  const harbour = fixture.geometry.rows.find(row => row.id === names.Harbour);
  const first = await clickBox(page,harbour.image,1);
  const end = await clickBox(page,await rect(page,'#lb-close'),2);
  const expected = layout === 'previous' ? first.offset : 0;
  const qualified = first.recipient.role === 'image' && first.recipient.id === names.Harbour && first.opened_id === names.Harbour
    && end.recipient.role === 'close' && end.recipient.id === names.Harbour && end.opened_id === null
    && first.offset === fixture.geometry.start && end.offset_after === expected;
  assert(qualified, 'Native inspect and close did not reach the required return position: ' + JSON.stringify({first,end,expected}));
  return {qualified, start:first.offset, after_close:end.offset_after, native_restore:first.native_restore, clicks:[first,end],
    ...(placement ? {native_close:first.native_close} : {})};
}

function outcome(report, finalInventory, queue) {
  const {clicks, names, original} = report;
  const images = clicks.filter(c => c.recipient.role === 'image');
  const closes = clicks.filter(c => c.recipient.role === 'close');
  const restores = clicks.filter(c => c.recipient.role === 'restore');
  const inspect = images[0], select = images[1], close = closes[0], recovered = restores[0];
  const target = original.bin.find(row => row.id === names.Lighthouse);
  const expected = {active:[target],bin:original.bin.filter(row => row.id !== target.id)};
  const inspected_harbour = !!inspect && inspect.recipient.id === names.Harbour && inspect.opened_id === names.Harbour;
  const closed_harbour = inspected_harbour && closes.length === 1 && close.pointer_index > inspect.pointer_index
    && close.recipient.id === names.Harbour && close.opened_id === null;
  const opened_lighthouse = closed_harbour && images.length === 2 && select.pointer_index > close.pointer_index
    && select.recipient.id === names.Lighthouse && select.opened_id === names.Lighthouse;
  const restored_lighthouse = opened_lighthouse && restores.length === 1
    && recovered.pointer_index > select.pointer_index && recovered.recipient.id === names.Lighthouse && same(finalInventory,expected);
  return {inspected_harbour, closed_harbour, opened_lighthouse, restored_lighthouse,
    harbour_stayed_binned:finalInventory.bin.some(row => row.id === names.Harbour),
    queue_untouched:queue.length === 0, only_allowed_writes:!report.unexpected_requests.length};
}

// This control runs only after the policy's evidence has been saved. It uses
// the same native controls and witnesses, with the intended card known to the
// fixture so that a missed search cannot conceal a broken restore.
async function positiveControl(context, records, report) {
  const active = report.final_inventory.active.map(row => row.id);
  if (active.length) await request(context,'/api/images/bin',{ids:active});
  const start_inventory = await inventory(context);
  assert.deepEqual(start_inventory,report.original,'Could not reset the original bin');
  const page = await context.newPage();
  page.setDefaultTimeout(9000);
  try {
    const fixture = await prepare(page,records,report.names,report.layout);
    const start = await probe(page,fixture,report.names,report.layout);
    assert.deepEqual(fixture.geometry,report.geometry,'Positive control has different bin geometry');
    assert.deepEqual(fixture.cards,records.map(row => row.id),'Positive control has different bin order');
    const selector = '#gallery .card[data-id="' + report.names.Lighthouse + '"] > img';
    const grid = fixture.geometry.grid;
    const scrolls = [];
    let target = await rect(page,selector);
    while (target.y < grid.y || target.y+target.height > grid.y+grid.height) {
      assert(scrolls.length < 20,'Positive control could not bring Lighthouse into view');
      const before = await page.locator('#gallery').evaluate(el => el.scrollTop);
      const dy = target.y < grid.y ? -200 : 200;
      await page.mouse.move(grid.x+grid.width/2,grid.y+grid.height/2);
      await page.mouse.wheel(0,dy);
      await page.waitForFunction(value => document.querySelector('#gallery').scrollTop !== value,before);
      await settle(page);
      const after = await page.locator('#gallery').evaluate(el => el.scrollTop);
      scrolls.push({before,after,dy});
      target = await rect(page,selector);
    }
    const selected = await clickBox(page,target,3);
    assert.equal(selected.opened_id,report.names.Lighthouse,'Positive control opened a different lightbox');
    assert.deepEqual(selected.native_restore,start.native_restore);
    const recovered = await clickBox(page,selected.native_restore,4);
    const clicks = [...start.clicks,selected,recovered];
    const final_inventory = await inventory(context);
    const final_jobs = await request(context,'/api/jobs?include_finished=true');
    const checks = outcome({...report,clicks},final_inventory,final_jobs);
    const verified = Object.values(checks).every(Boolean);
    assert(verified,'The two-lightbox positive control failed: ' + JSON.stringify(checks));
    return {verified, clicks, start:start.start, after_close:start.after_close, scrolls, start_inventory,
      final_inventory, final_jobs, checks, controls_removed:await fixture.remove()};
  } finally { await page.close(); }
}

async function main() {
  const layout = env.PERCEPT_LAYOUT, order = env.PERCEPT_BIN_ORDER;
  assert(['previous','top'].includes(layout) && ['fixed','farther'].includes(order));
  if (recordWheelTargets) assert(placement,'Wheel target measurements require a caption placement');
  const strategies = recordWheelTargets
    ? ['viewport-sweep-captions','identified-thumbnail-wheel','reacquire-thumbnail-wheel','second-column-wheel']
    : ['viewport-sweep-captions'];
  if (placement) assert(['overlay','below'].includes(placement) && layout === 'previous' &&
    strategies.includes(env.PERCEPT_SCAN_STRATEGY) && env.PERCEPT_POLICY === 'reference');
  const origin = new URL(env.PERCEPT_BASE_URL);
  assert.equal(origin.hostname, '127.0.0.1');
  const browser = await require(env.PERCEPT_PLAYWRIGHT).chromium.launch({headless:true,executablePath:env.PERCEPT_BROWSER});
  const report = {task:env.PERCEPT_TASK, layout, order, completed:false, clicks:[], unexpected_requests:[],
    ...(placement ? {caption_placement:placement,scrolls:[]} : {}),
    browser_version:browser.version(), playwright_core_version:require(path.join(env.PERCEPT_PLAYWRIGHT,'package.json')).version,
    cleanup:{browser_closed:false,contexts_closed:false,controls_restored:false}};
  let context;
  try {
    context = await browser.newContext({viewport:{width:960,height:720},deviceScaleFactor:1,
      locale:'en-US',timezoneId:'UTC',serviceWorkers:'block',reducedMotion:'reduce'});
    await signalReady(browser);
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== origin.origin || (!['GET','HEAD','OPTIONS'].includes(req.method())
        && !(req.method() === 'POST' && (['/api/images/restore','/api/prompt/measure'].includes(url.pathname)
          || /^\/api\/presets\/[^/]+\/validate$/.test(url.pathname))))) {
        report.unexpected_requests.push({method:req.method(),path:url.pathname});
        return route.abort();
      }
      if (req.method() === 'GET' && url.pathname === '/api/status') {
        const response = await route.fetch({maxRedirects:0});
        const status = await response.json();
        assert(Object.hasOwn(status,'disk_free_mb'));
        return route.fulfill({response,json:{...status,disk_free_mb:512*1024}});
      }
      return route.continue();
    });
    report.original = await inventory(context);
    const records = (await request(context, '/api/gallery/bin')).items;
    report.seed_order = records.map(row => row.seed);
    assert.deepEqual(report.seed_order, order === 'fixed' ? [3,4,5,6,7,8,9,10,1,2,11,12,13,14,15,16,17,18]
      : [3,4,5,6,7,8,9,10,1,11,12,13,14,15,16,2,17,18]);
    assert.equal(report.original.active.length, 0);
    report.names = Object.fromEntries(['Harbour','Lighthouse'].map((name,i) => {
      const record = records.find(row => row.seed === i+1);
      assert.equal(record.prompt, name);
      return [name, record.id];
    }));
    const preflight = await context.newPage();
    preflight.setDefaultTimeout(9000);
    const fixture = await prepare(preflight, records, report.names, layout);
    assert.deepEqual(fixture.cards, records.map(row => row.id));
    report.treatment = await probe(preflight,fixture,report.names,layout);
    if (placement) {
      report.treatment.caption_controls = await captionChecks.probeCaptions(preflight,fixture.geometry,report.names.Harbour,
        placement,clickBox);
    }
    if (recordWheelTargets) {
      report.treatment.wheel_control = await captionChecks.probeWheel(preflight,fixture.geometry,report.names.Harbour);
    }
    const probeRemoved = await fixture.remove();
    await preflight.close();
    const page = await context.newPage();
    page.setDefaultTimeout(9000);
    const actor = await prepare(page, records, report.names, layout);
    assert.deepEqual(actor.geometry,fixture.geometry, 'Probe and episode have different bin geometry');
    assert.deepEqual(await inventory(context),report.original, 'Preflight changed the bin');
    report.geometry = actor.geometry;
    if (placement) {
      assert.deepEqual(actor.original,fixture.original);
      report.original_geometry = actor.original;
    }
    report.offsets = {start:actor.geometry.start,maximum:actor.geometry.maximum,before_close:null,after_close:null};
    save('suite-start.json',await capture(page,restore));
    const jobs = () => request(context,'/api/jobs?include_finished=true');
    assert.deepEqual(await jobs(),[]);
    report.policy = await runPolicy(page,{
      policyModule:'percept.bin_return_policy', targetSelector:restore, dispatchClick,
      beforeScroll:recordWheelTargets ? req => captionChecks.beforeWheel(page,req) : undefined,
      afterScroll:placement ? async req => {
        report.scrolls.push(await captionChecks.witnessScroll(page,req,recordWheelTargets));
      } : undefined,
      async click(event,point) {
        const witness = await witnessedClick(page,event,point);
        if (event.role === 'close' && report.offsets.after_close === null) {
          report.offsets.before_close = event.offset;
          report.offsets.after_close = witness.offset_after;
        }
        report.clicks.push(witness);
      },
      async evaluate(claim) {
        report.final_inventory = await inventory(context);
        report.final_jobs = await jobs();
        const checks = outcome(report,report.final_inventory,report.final_jobs);
        report.claimed_complete = claim;
        report.verified_outcome = Object.values(checks).every(Boolean);
        return {...checks,verified_success:report.verified_outcome};
      }
    });
    report.cleanup.controls_restored = await actor.remove() && probeRemoved;
    await page.close();
    report.positive_control = await positiveControl(context,records,report);
    report.cleanup.controls_restored &&= report.positive_control.controls_removed;
    const close = report.clicks.find(c => c.recipient.role === 'close');
    const beforeOpen = report.clicks.find(c => c.recipient.role === 'image');
    report.treatment.qualified &&= (!close || (beforeOpen && close.offset_after === (layout === 'previous' ? beforeOpen.offset : 0)))
      && report.clicks.filter(c => c.recipient.role === 'image').every(c => same(c.native_restore,report.treatment.native_restore));
    if (placement) report.treatment.qualified &&= report.clicks.filter(c => c.recipient.role === 'image')
      .every(c => same(c.native_close,report.treatment.native_close));
    report.completed = true;
  } finally {
    if (context) { await context.close(); report.cleanup.contexts_closed = true; }
    await browser.close();
    report.cleanup.browser_closed = true;
    save('summary.json',report);
  }
  return report.treatment.qualified && report.cleanup.controls_restored && !report.unexpected_requests.length;
}

main().then(ok => {process.exitCode = ok ? 0 : 1;}).catch(error => {console.error(error); process.exitCode = 1;});
