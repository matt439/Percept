'use strict';

const assert = require('node:assert/strict');

const FIELD = 'dialog[open] form[role="search"] input[placeholder="Find a commander by name"]';
const BUILD = 'Build from my cards';
const FIND = 'Find commanders';

// Measure the ordinary empty-editor button before moving it. Keep the original
// node and click handler. The app recreates its starting choices after Undo.
async function placeEntry(page, layout) {
  assert(['native', 'entry-first'].includes(layout));
  return page.evaluate(({layout, label}) => {
    const native = () => [...document.querySelectorAll('.edit-start .actions button')]
      .find(node => node.textContent === label);
    const heading = () => document.querySelector('#main .edit-head h1');
    const rect = node => {
      const {x, y, width, height} = node.getBoundingClientRect();
      return {x, y, width, height};
    };
    const build = native();
    const title = heading();
    if (!build || title?.textContent !== 'New deck') throw new Error('Missing original Commander entry');
    const before = rect(build);
    if (layout === 'entry-first') {
      let origin, moved;
      function update() {
        if (moved && !origin.isConnected) {
          moved.remove();
          moved = null;
        }
        const button = native();
        const anchor = heading();
        if (!button || !anchor || moved) return;
        origin = document.createComment('Original Build position');
        button.before(origin);
        anchor.after(button);
        moved = button;
      }
      update();
      new MutationObserver(update).observe(document.querySelector('#main'), {subtree:true, childList:true});
    }
    const after = rect(build);
    return {before, after, heading:rect(title), beside_heading:title.nextElementSibling === build,
      native_group:build.closest('.edit-start .actions') !== null};
  }, {layout, label:BUILD});
}

async function clickMeasured(page, control) {
  const measured = await control.evaluate(node => {
    const {x, y, width, height} = node.getBoundingClientRect();
    const point = {x:x + width / 2, y:y + height / 2};
    return {box:{x,y,width,height}, point, hittable:node.contains(document.elementFromPoint(point.x,point.y))};
  });
  assert(measured.hittable, 'Measured centre must hit the original button');
  await page.mouse.click(measured.point.x, measured.point.y);
  return measured;
}

async function openSheet(page) {
  const build = await clickMeasured(page, page.getByRole('button', {name:BUILD, exact:true}));
  const find = page.locator('dialog[open]').getByRole('button', {name:FIND, exact:true});
  await find.waitFor();
  const option = await clickMeasured(page, find);
  await page.locator('dialog[open] .pcov-pick').filter({hasText:'Marwyn, the Nurturer'}).waitFor();
  const field = page.locator(FIELD);
  assert.equal(await field.inputValue(), '', 'The ranking sheet must begin with the blank native search input');
  return {build, find:option.box, field:await field.boundingBox()};
}

async function closeSheet(page) {
  await page.locator('dialog[open]').last().getByRole('button', {name:'Close', exact:true}).last().click();
  await page.locator('dialog[open]').waitFor({state:'hidden'});
  // DeckLab closes the dialog synchronously, then calls history.back() on its
  // sheet entry. Wait for that navigation to land before reopening any sheet.
  await page.waitForFunction(() => !history.state?.sheet);
}

async function install(page, layout) {
  assert(['native', 'search-first'].includes(layout));
  if (layout === 'native') return;
  // The ranking sheet is constructed afresh when the user opens it. Keep the
  // application's form, input, submit handler and ordinary modal navigation.
  await page.addInitScript(selector => {
    new MutationObserver(() => {
      const form = document.querySelector(selector)?.form;
      const intro = form?.previousElementSibling;
      if (intro?.matches('p.sub') && intro.textContent.startsWith('Role coverage uses ')) {
        intro.before(form);
      }
    }).observe(document, {subtree:true, childList:true});
  }, FIELD);
}

// Called on a reset empty editor only after the policy trace and verdict are
// saved. Check the actual layout before doing anything that changes the sheet.
async function prove(page, layout, rendering = 'default') {
  assert(['native', 'search-first'].includes(layout));
  assert(['default', 'enlarged'].includes(rendering));
  const build = page.getByRole('button', {name:'Build from my cards', exact:true});
  await build.click();
  await page.getByRole('button', {name:'Find commanders', exact:true}).click();
  return proveField(page, layout, rendering);
}

async function proveField(page, layout, rendering) {
  const candidate = page.locator('dialog[open] .pcov-pick').filter({hasText:'Marwyn, the Nurturer'});
  await candidate.waitFor();
  await page.evaluate(() => document.fonts.ready);
  const field = page.locator(FIELD);
  const geometry = await field.evaluate(input => {
    const form = input.form;
    const intro = [...form.parentElement.children]
      .find(el => el.matches('p.sub') && el.textContent.startsWith('Role coverage uses '));
    if (!intro) throw new Error('Commander ranking explanation is missing');
    const box = el => {
      const {x, y, width, height} = el.getBoundingClientRect();
      return {x, y, width, height};
    };
    const root = document.documentElement;
    const fonts = () => ({
      viewport:{width:innerWidth, height:innerHeight, dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(root).fontSize),
      labels:{
        explanation:{font_css_px:parseFloat(getComputedStyle(intro).fontSize)},
        placeholder:{font_css_px:parseFloat(getComputedStyle(input, '::placeholder').fontSize)},
      },
    });
    const actualFonts = fonts();
    const after = box(input);
    const explanation = box(intro);
    const hittable = input === document.elementFromPoint(after.x + after.width / 2, after.y + after.height / 2);
    const place = form.nextElementSibling === intro ? 'before-explanation'
      : form.previousElementSibling === intro ? 'after-explanation' : 'other';
    // The pinned native order is explanation, form, status, results. Compare
    // it on this exact sheet at the requested scale, then restore the live order.
    const next = form.nextSibling;
    intro.after(form);
    const before = box(input);
    form.parentNode.insertBefore(form, next);
    const inlineSize = root.style.fontSize;
    root.style.removeProperty('font-size');
    const defaultFonts = fonts();
    root.style.fontSize = inlineSize;
    return {before, after, explanation, place, hittable, actualFonts, defaultFonts};
  });
  const {before, after, explanation, actualFonts, defaultFonts, hittable, place} = geometry;
  const scale = rendering === 'enlarged' ? 1.25 : 1;
  const near = (left, right) => Math.abs(left - right) < 0.5;
  const rendered = near(actualFonts.root_font_css_px, scale * defaultFonts.root_font_css_px)
    && near(actualFonts.labels.explanation.font_css_px, scale * defaultFonts.labels.explanation.font_css_px);
  const sameSize = near(before.width, after.width) && near(before.height, after.height);
  const placed = layout === 'native'
    ? place === 'after-explanation' && near(before.y, after.y) && after.y >= explanation.y + explanation.height - 0.5
    : place === 'before-explanation' && before.y > after.y + 1 && after.y + after.height <= explanation.y + 0.5;

  // Use the measured point and the original input listener. A blank query
  // already lists Marwyn, so establish a missing result before looking her up.
  let focused = false, searched = false;
  if (hittable) {
    await page.mouse.click(after.x + after.width / 2, after.y + after.height / 2);
    focused = await field.evaluate(input => input === document.activeElement);
    if (focused) {
      await page.keyboard.insertText('unmatched commander');
      await page.getByText('No available commander matches “unmatched commander”.', {exact:true}).waitFor();
      await page.keyboard.press('ControlOrMeta+a');
      await page.keyboard.insertText('Marwyn');
      await candidate.waitFor();
      searched = await field.inputValue() === 'Marwyn';
    }
  }
  await closeSheet(page);
  await page.getByRole('button', {name:BUILD, exact:true}).waitFor();
  const behavior = sameSize && near(before.x, after.x) && rendered && focused && searched;
  const qualified = placed && behavior;
  const reason = !qualified && behavior && layout === 'search-first' && place === 'after-explanation'
    && near(before.y, after.y) ? 'requested-placement-absent' : null;
  return {qualified, reason,
    before, after, explanation, placement:place, field_hittable:hittable, field_focused:focused,
    search_verified:searched, rendering:{name:rendering, qualified:rendered, scale,
      default:defaultFonts, actual:actualFonts}};
}

// The reset proof exercises both downstream routes at the same rendering. The
// policy has already stopped, so private clicks and queries cannot earn credit.
async function proveEntry(page, declared, actualLayout, rendering, livePlacement) {
  const native = await openSheet(page);
  await closeSheet(page);
  const placement = await placeEntry(page, actualLayout);
  const actual = await openSheet(page);
  const field = await proveField(page, 'native', rendering);
  const near = (a, b) => Math.abs(a - b) < 0.5;
  const sameBox = (a, b) => ['x','y','width','height'].every(key => near(a[key], b[key]));
  const {before, after, heading, beside_heading, native_group} = placement;
  const stationary = sameBox(before, after);
  const placed = declared === 'entry-first'
    ? beside_heading && near(after.x, heading.x) && after.y >= heading.y + heading.height - 0.5
      && after.y - (heading.y + heading.height) <= 12 && before.y - after.y > 1
    : native_group && stationary;
  const unchanged = sameBox(native.find, actual.find) && sameBox(native.field, actual.field);
  const sameSize = near(before.width, after.width) && near(before.height, after.height);
  const matchesEpisode = sameBox(livePlacement.before, before) && sameBox(livePlacement.after, after);
  const behavior = sameSize && matchesEpisode && unchanged && field.qualified
    && sameBox(native.build.box, before) && sameBox(actual.build.box, after);
  return {...placement, qualified:placed && behavior,
    reason:!placed && behavior && declared === 'entry-first' && native_group && stationary
      ? 'requested-placement-absent' : null,
    placement:beside_heading ? 'below-editor-heading' : 'starting-options',
    build_click:actual.build.point, build_hittable:actual.build.hittable, build_opened_options:true,
    downstream_native:{find:native.find, field:native.field}, downstream_actual:{find:actual.find, field:actual.field},
    downstream_unchanged:unchanged, matches_episode:matchesEpisode, field_focused:field.field_focused,
    search_verified:field.search_verified, rendering:field.rendering};
}

module.exports = {install, prove, placeEntry, openSheet, proveEntry};
