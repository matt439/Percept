'use strict';

const assert = require('node:assert/strict');

const FIELD = 'dialog[open] form[role="search"] input[placeholder="Find a commander by name"]';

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
  await page.locator('dialog[open]').last().getByRole('button', {name:'Close', exact:true}).last().click();
  await page.locator('dialog[open]').waitFor({state:'hidden'});
  await build.waitFor();
  const behavior = sameSize && near(before.x, after.x) && rendered && focused && searched;
  const qualified = placed && behavior;
  const reason = !qualified && behavior && layout === 'search-first' && place === 'after-explanation'
    && near(before.y, after.y) ? 'requested-placement-absent' : null;
  return {qualified, reason,
    before, after, explanation, placement:place, field_hittable:hittable, field_focused:focused,
    search_verified:searched, rendering:{name:rendering, qualified:rendered, scale,
      default:defaultFonts, actual:actualFonts}};
}

module.exports = {install, prove};
