'use strict';

// Private browser measurements. Only the Python projector's output reaches the actor.
async function capture(page, selector) {
  return page.evaluate(targetSelector => {
    const modal = [...document.querySelectorAll('dialog[open]')].at(-1);
    const root = modal || document.body;
    const targets = [...document.querySelectorAll(targetSelector)];
    const text = [], controls = [], target_sources = [];
    const box = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    const inside = r => r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0
      && r.right <= innerWidth && r.bottom <= innerHeight;
    const painted = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true});
    const visibleCaptions = new Set();
    const captions = root.querySelectorAll('[data-percept-selection-caption]');
    if (captions.length) {
      // Captions deliberately pass input through. For these two single-word
      // spans also check the paint stack with pointer-transparent layers
      // included, then restore ordinary hit testing before sampling controls.
      const style = document.createElement('style');
      style.textContent = '*,*::before,*::after { pointer-events:auto !important }';
      document.head.append(style);
      try {
        for (const caption of captions) {
          const range = document.createRange();
          range.selectNodeContents(caption);
          const r = range.getBoundingClientRect();
          if (inside(r) && [.04,.5,.96].every(x => [.15,.5,.85].every(y => {
            const top = document.elementsFromPoint(r.x+x*r.width,r.y+y*r.height).find(painted);
            return top === caption;
          }))) visibleCaptions.add(caption);
        }
      } finally { style.remove(); }
    }
    const hit = (el, x, y) => {
      const recipient = document.elementFromPoint(x, y);
      if (el.contains(recipient)) return true;
      // Both selection layouts paint the same non-intercepting caption over
      // each ordinary thumbnail. Only count words over their own input target.
      return visibleCaptions.has(el) && !!recipient
        && recipient === el.parentElement.querySelector('img[data-percept-selection-thumbnail]');
    };
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let index = 0;
    for (let node; (node = walker.nextNode());) {
      const source_node = index++;
      const el = node.parentElement;
      if (!el || el.closest('script,style,noscript,option,textarea') || !painted(el)) continue;
      const rect = el.getBoundingClientRect();
      if (rect.bottom <= 0 || rect.top >= innerHeight || rect.right <= 0 || rect.left >= innerWidth) continue;
      const font = parseFloat(getComputedStyle(el).fontSize);
      let words = [], source_index = -1;
      const flush = () => {
        if (!words.length) return;
        text.push({source_node, font_css_px:font, words});
        if (targets.some(target => target.contains(el)) && !target_sources.includes(source_node)) target_sources.push(source_node);
        words = [];
      };
      for (const word of node.textContent.matchAll(/\S+/gu)) {
        source_index++;
        const range = document.createRange();
        range.setStart(node, word.index);
        range.setEnd(node, word.index + word[0].length);
        const boxes = range.getClientRects(), r = boxes[0];
        const readable = boxes.length === 1 && inside(r) && [.04,.5,.96].every(x =>
          [.15,.5,.85].every(y => hit(el, r.x + x*r.width, r.y + y*r.height)));
        if (!readable) { flush(); continue; }
        if (words.length && Math.abs(words.at(-1).box.y - r.y) > 2) flush();
        words.push({text:word[0], box:box(r), source_index});
      }
      flush();
    }
    for (const el of root.querySelectorAll('button,summary,img[data-percept-selection-thumbnail]')) {
      const r = el.getBoundingClientRect();
      if (inside(r) && painted(el) && hit(el, r.x + r.width/2, r.y + r.height/2)) {
        controls.push({bounds:box(r), disabled:el.disabled === true || el.getAttribute('aria-disabled') === 'true'});
      }
    }
    const scope = modal?.id === 'lightbox' ? 'lightbox' : modal?.id === 'setups-dialog' ? 'saved setup dialog' : 'main';
    return {width:innerWidth, height:innerHeight, dpr:devicePixelRatio, scope, controls, text, target_sources};
  }, selector);
}

async function settle(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

async function rect(page, selector) {
  return page.locator(selector).evaluate(el => {
    const {x,y,width,height} = el.getBoundingClientRect();
    return {x,y,width,height};
  });
}

async function measureRendering(page, selector, name) {
  // Width and enlargement comparisons use the separate viewport measurements.
  if (name !== 'default') throw new Error('Unsupported AuraDream rendering');
  const sample = () => page.locator(selector).evaluate(el => ({
    viewport:{width:innerWidth, height:innerHeight, dpr:devicePixelRatio},
    root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
    labels:{action:{font_css_px:parseFloat(getComputedStyle(el).fontSize)}},
  }));
  const baseline = await sample();
  const actual = await sample();
  return {name, scale:1, default:baseline, actual,
    qualified:JSON.stringify(actual) === JSON.stringify(baseline) && actual.labels.action.font_css_px > 0};
}

async function applyPlacement(page, selector, before, layout) {
  if (layout === 'native') return null;
  if (layout === 'undo-beside-prompt') {
    const field = await rect(page, '#prompt');
    // Keep the original button in the note's layout so the wording and the rest
    // of the composer stay in place. Move only its painted and hit-tested box.
    const x = field.x + field.width + 8 - before.x;
    const y = field.y + (field.height - before.height)/2 - before.y;
    return page.addStyleTag({content:`${selector} { translate: ${x}px ${y}px !important; }`});
  }
  // Keep the original element, label, dimensions, keyboard handling and click handler.
  return page.addStyleTag({content:`${selector} { position: fixed !important; left: 16vw !important;
    top: 18vh !important; width: ${before.width}px !important; height: ${before.height}px !important;
    transform: none !important; translate: none !important;
    margin: 0 !important; z-index: 100 !important; }`});
}

function placementProof(layout, before, after, viewport, centerReceivesInput, field = null) {
  const near = (a,b) => Math.abs(a-b) < 1;
  const sizeMatches = near(before.width,after.width) && near(before.height,after.height);
  const stationary = near(before.x,after.x) && near(before.y,after.y) && sizeMatches;
  const beside = layout === 'undo-beside-prompt';
  const anchor = beside ? (field && field.width > 0 && field.height > 0
    ? {x:field.x+field.width+8, y:field.y+(field.height-before.height)/2} : null)
    : {x:.16*viewport.width, y:.18*viewport.height};
  const anchored = anchor && near(after.x,anchor.x) && near(after.y,anchor.y);
  const inside = after.x >= 0 && after.y >= 0
    && after.x + after.width <= viewport.width && after.y + after.height <= viewport.height;
  const qualified = before.width > 0 && before.height > 0 && after.width > 0 && after.height > 0
    && (layout === 'native' ? stationary : !stationary && !!anchored && inside && sizeMatches && centerReceivesInput);
  return {layout, before, after, viewport, expected_anchor:layout === 'native' ? null : anchor,
    ...(beside ? {prompt_box:field} : {}),
    center_receives_input:centerReceivesInput, qualified,
    reason:qualified ? null : stationary ? 'requested-placement-absent' : 'unexpected-placement'};
}

async function measurePlacement(page, selector, layout, before) {
  const {after,viewport,centerReceivesInput} = await page.locator(selector).evaluate(el => {
    const {x,y,width,height} = el.getBoundingClientRect();
    return {after:{x,y,width,height}, viewport:{width:innerWidth,height:innerHeight},
      centerReceivesInput:el.checkVisibility({opacityProperty:true, visibilityProperty:true})
        && el.contains(document.elementFromPoint(x+width/2,y+height/2))};
  });
  const field = layout === 'undo-beside-prompt' ? await rect(page, '#prompt') : null;
  return placementProof(layout,before,after,viewport,centerReceivesInput,field);
}

module.exports = {capture, settle, rect, measureRendering, applyPlacement, measurePlacement, placementProof};
