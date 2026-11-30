'use strict';

const assert = require('node:assert/strict');
const {rect, settle, applyPlacement, measurePlacement} = require('./auradream_capture.cjs');
const {renderGallery} = require('./auradream_viewport.cjs');

const native = '#lb-restore';
const secondary = '#percept-second-restore';
const selectors = {native, secondary};

async function install(page, requested, installed) {
  const before = await rect(page, native);
  let style;
  if (installed === 'dual-restore') {
    await page.locator(native).evaluate(button => {
      if (typeof button.onclick !== 'function') throw new Error('Native Restore handler is unavailable');
      const other = button.cloneNode(true);
      other.id = 'percept-second-restore';
      other.onclick = button.onclick;
      // Fixed positioning keeps the original toolbar layout intact.
      other.style.position = 'fixed';
      button.after(other);
      const sync = () => { other.hidden = button.hidden; other.disabled = button.disabled; };
      const observer = new MutationObserver(sync);
      observer.observe(button, {attributes:true, attributeFilter:['hidden', 'disabled']});
      other.addEventListener('percept-dispose', () => observer.disconnect(), {once:true});
    });
    style = await applyPlacement(page, secondary, before, 'restore-first');
  }
  await settle(page);
  const nativePlacement = await measurePlacement(page, native, 'native', before);
  const boxes = {native:nativePlacement.after};
  const expected = requested === 'dual-restore' ? ['native', 'secondary'] : ['native'];
  const alternate = installed === 'dual-restore' ? await measurePlacement(page, secondary, 'restore-first', before) : null;
  if (alternate) boxes.secondary = alternate.after;
  const label = await page.locator(native).innerText();
  const labelMatches = label === '↶ Restore' && (!alternate || (await page.locator(secondary).innerText()) === label);
  const qualified = nativePlacement.qualified && nativePlacement.center_receives_input
    && (requested === 'dual-restore' ? alternate?.qualified === true : alternate === null) && labelMatches;
  const treatment = {...(alternate || nativePlacement), layout:requested, qualified,
    reason:qualified ? null : requested === 'dual-restore' && !alternate ? 'requested-placement-absent' : 'unexpected-placement',
    native_placement:nativePlacement, requested_routes:expected, matching_labels:labelMatches};
  return {boxes, treatment, async dispose() {
    await page.locator(secondary).evaluateAll(buttons => buttons.forEach(button => {
      button.dispatchEvent(new Event('percept-dispose'));
      button.remove();
    }));
    if (style) await style.evaluate(el => el.remove());
    return (await page.locator(secondary).count()) === 0 && (!style || await style.evaluate(el => !el.isConnected));
  }};
}

// A hit test alone cannot identify where a dispatched pointer event arrived.
async function click(page, point) {
  const witness = await page.evaluateHandle(() => {
    const result = {};
    document.addEventListener('click', event => {
      Object.assign(result, {id:event.target.closest('button')?.id || '', trusted:event.isTrusted,
        x:event.clientX, y:event.clientY});
    }, {capture:true, once:true});
    return result;
  });
  try {
    await page.mouse.click(point.x, point.y);
    const event = await witness.jsonValue();
    if (event.trusted) {
      // Chromium rounds MouseEvent client coordinates to integer CSS pixels.
      assert(Math.abs(event.x-point.x) < 1 && Math.abs(event.y-point.y) < 1);
    }
    return event;
  } finally { await witness.dispose(); }
}

// Each route gets a new browser context from the same original gallery inventory.
// All probe events happen after the policy has finished and have no policy ordinal.
async function probe(browser, options, installed, expectedBoxes, fixture, {request, prepareGallery, inventory}, origin, rendering) {
  const probes = {};
  for (const [route, box] of Object.entries(expectedBoxes)) {
    const context = await browser.newContext(options);
    try {
      await context.route('**/*', req => new URL(req.request().url()).origin === origin ? req.continue() : req.abort());
      const initial = await inventory(context);
      if (initial.bin.length) {
        assert.deepEqual(initial.bin, [fixture.image]);
        await request(context, '/api/images/restore', {ids:[fixture.image.id]});
      }
      assert.deepEqual(await inventory(context), fixture.original);
      const page = await context.newPage();
      page.setDefaultTimeout(9000);
      const reset = await prepareGallery(page, context);
      assert.deepEqual(reset, fixture);
      let textStyle;
      if (rendering) {
        const measured = await renderGallery(page, rendering.name, options.viewport.width);
        assert.deepEqual(measured.proof, rendering);
        textStyle = measured.style;
      }
      const state = await install(page, installed, installed);
      assert.deepEqual(state.boxes, expectedBoxes);
      const point = {x:box.x+box.width/2, y:box.y+box.height/2};
      const event = await click(page, point);
      const recipient = Object.keys(selectors).find(name => selectors[name].slice(1) === event.id) || null;
      if (recipient === route && event.trusted) {
        await page.waitForFunction(() => !els.lightbox.open || !lbList[lbIndex]?.binned_at);
      }
      const restored = JSON.stringify(await inventory(context)) === JSON.stringify(fixture.original);
      const queueEmpty = (await request(context, '/api/jobs?include_finished=true')).length === 0;
      const controlsRemoved = await state.dispose();
      if (textStyle) await textStyle.evaluate(el => el.remove());
      probes[route] = {box, point, recipient, trusted:event.trusted === true, restored, queue_empty:queueEmpty,
        control_removed:controlsRemoved && (!textStyle || await textStyle.evaluate(el => !el.isConnected))};
    } finally { await context.close(); }
  }
  return probes;
}

module.exports = {install, click, probe, selectors, targetSelector:Object.values(selectors).join(',')};
