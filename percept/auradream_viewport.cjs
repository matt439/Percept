'use strict';

const {settle} = require('./auradream_capture.cjs');

// These measurements stay on the trusted side of the gallery experiment.
async function sampleGallery(page, selector = '#lb-restore') {
  return page.evaluate(selector => {
    const box = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    const restore = document.querySelector(selector);
    const label = el => {
      const fragments = [];
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let node; (node = walker.nextNode());) {
        if (!node.textContent.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        for (const r of range.getClientRects()) {
          if (r.width > 0 && r.height > 0) fragments.push(box(r));
        }
      }
      const clip = {left:0, top:0, right:innerWidth, bottom:innerHeight};
      for (let ancestor = el; ancestor; ancestor = ancestor.parentElement) {
        const style = getComputedStyle(ancestor), bounds = ancestor.getBoundingClientRect();
        if (style.overflowX !== 'visible') {
          const left = bounds.left + ancestor.clientLeft;
          clip.left = Math.max(clip.left, left);
          clip.right = Math.min(clip.right, left + ancestor.clientWidth);
        }
        if (style.overflowY !== 'visible') {
          const top = bounds.top + ancestor.clientTop;
          clip.top = Math.max(clip.top, top);
          clip.bottom = Math.min(clip.bottom, top + ancestor.clientHeight);
        }
        // The experimental placement is fixed to the viewport outside the
        // native action row's scrolling and clipping context.
        if (style.position === 'fixed' && ancestor === restore) break;
      }
      return {text:el.textContent.trim(), font_css_px:parseFloat(getComputedStyle(el).fontSize),
        bounds:box(el.getBoundingClientRect()), lines:new Set(fragments.map(r => r.y)).size,
        fragments, clip, clipped:!fragments.length || fragments.some(r => r.x < clip.left - .5 || r.y < clip.top - .5
          || r.x+r.width > clip.right + .5 || r.y+r.height > clip.bottom + .5)};
    };
    const bounds = restore.getBoundingClientRect();
    const point = {x:bounds.x + bounds.width/2, y:bounds.y + bounds.height/2};
    const hit = document.elementFromPoint(point.x, point.y);
    return {viewport:{width:innerWidth,height:innerHeight,dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
      lightbox_direction:getComputedStyle(document.querySelector('#lightbox')).flexDirection,
      labels:{action:label(restore), prompt:label(document.querySelector('#lb-prompt'))},
      control_hit:{point, recipient:hit?.closest('button')?.id || hit?.id || hit?.localName || null,
        receives_input:!!hit && restore.contains(hit)}};
  }, selector);
}

async function renderGallery(page, name, width) {
  if (!['default', 'enlarged'].includes(name) || ![640, 960].includes(width)) {
    throw new Error('Unsupported gallery width or text size');
  }
  const scale = name === 'enlarged' ? 1.25 : 1;
  const baseline = await sampleGallery(page);
  let style = null;
  if (scale !== 1) {
    // The pinned app defines its text sizes in px, so changing the root size
    // alone would leave the control and prompt at their original size.
    const css = await page.evaluate(scale => {
      const root = getComputedStyle(document.documentElement);
      const tokens = ['xs', 'sm', 'label', 'body-sm', 'md', 'lg', 'xl'];
      const rules = tokens.map(token => {
        const length = root.getPropertyValue('--fs-' + token).trim();
        if (!/^\d+(\.\d+)?px$/.test(length)) throw new Error('Unresolved gallery font token ' + token);
        return '--fs-' + token + ': ' + parseFloat(length) * scale + 'px !important';
      });
      rules.push('font-size: ' + parseFloat(root.fontSize) * scale + 'px !important');
      return ':root {' + rules.join(';') + '}';
    }, scale);
    style = await page.addStyleTag({content:css});
    await settle(page);
  }
  const actual = await sampleGallery(page);
  const scaled = (a,b) => a > 0 && Math.abs(a * scale - b) < .05;
  const correctView = sample => sample.viewport.width === width && sample.viewport.height === 720
    && sample.viewport.dpr === 1 && sample.lightbox_direction === (width < 900 ? 'column' : 'row');
  const qualified = correctView(baseline) && correctView(actual)
    && scaled(baseline.root_font_css_px, actual.root_font_css_px)
    && Object.entries(baseline.labels).every(([key, original]) => {
      const current = actual.labels[key];
      return !!original.text && original.text === current.text && original.lines > 0 && current.lines > 0
        && scaled(original.font_css_px, current.font_css_px);
    });
  return {style, proof:{name, scale, default:baseline, actual, qualified}};
}

module.exports = {sampleGallery, renderGallery};
