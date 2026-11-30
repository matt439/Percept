'use strict';

const assert = require('node:assert/strict');

const itemText = id => `.checks label:has(input[data-id="${id}"]) .what`;
const target = itemText('radio');

// Measure the native, clickable text. A partially clipped/covered label is
// not a control that the checklist actor can use at this scroll position.
async function position(page, scrollIndex) {
  return page.locator(target).evaluate((text, scroll_index) => {
    const {x, y, width, height} = text.getBoundingClientRect();
    const visible = width > 0 && height > 0 && x >= 0 && y >= 0
      && x + width <= innerWidth && y + height <= innerHeight
      && text.checkVisibility({opacityProperty:true, visibilityProperty:true})
      && text.contains(document.elementFromPoint(x + width / 2, y + height / 2));
    return {scroll_index, scroll_y:scrollY, bounds:visible ? {x,y,width,height} : null};
  }, scrollIndex);
}

async function hit(page, {x, y}) {
  return page.evaluate(({x, y}) => {
    const text = document.elementFromPoint(x, y)?.closest('.checks label .what');
    if (!text) return {x, y, recipient:null, bounds:null};
    const bounds = text.getBoundingClientRect();
    return {x, y, recipient:text.closest('label').control.dataset.id,
      bounds:{x:bounds.x, y:bounds.y, width:bounds.width, height:bounds.height}};
  }, {x, y});
}

function onlyShoes(ids) {
  return Array.isArray(ids) && ids.length === 1 && ids[0] === 'shoes';
}

function edited(before, click, after) {
  return before.checked.join(',') === 'shoes,radio' && click?.recipient === 'radio'
    && after.total === 13 && onlyShoes(after.checked);
}

async function evaluate(page, state, witness, claimedComplete) {
  const after = await state(page);
  // Reopen the course with the same origin and its ordinary hydration code.
  await page.reload({waitUntil:'load'});
  const reloaded = await state(page);
  const checks = {item_unticked:!!witness && after.total === 13 && onlyShoes(after.checked),
    storage_preserved:onlyShoes(after.stored), count_one:after.total === 13 && after.count === '1 OF 13 TICKED',
    reload_preserved:reloaded.total === 13 && onlyShoes(reloaded.checked)
      && onlyShoes(reloaded.stored) && reloaded.count === '1 OF 13 TICKED'};
  return {after, reloaded, evaluation:{...checks, verified_success:claimedComplete && Object.values(checks).every(Boolean)}};
}

async function probe(page, id, state, settle) {
  const before = await state(page);
  const text = page.locator(itemText(id));
  await text.scrollIntoViewIfNeeded();
  await settle(page);
  const bounds = await text.boundingBox();
  const click = await hit(page, {x:bounds.x + bounds.width / 2, y:bounds.y + bounds.height / 2});
  assert.equal(click.recipient, id);
  await page.mouse.click(click.x, click.y);
  await settle(page);
  const witness = edited(before, click, await state(page));
  return {before, click, ...await evaluate(page, state, witness, true)};
}

module.exports = {target, position, hit, edited, evaluate, probe};
