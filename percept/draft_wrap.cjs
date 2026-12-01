'use strict';

// Narrow the status's line measure symmetrically. The browser lays out the
// original text node, so both lines retain the same ordered word provenance.
async function applyDraftWrap(page, layout, rendering) {
  return page.locator('dialog[open] [role=status]').evaluate((node, {layout, enlarged}) => {
    const text = node.firstChild;
    if (node.childNodes.length !== 1 || text.nodeType !== Node.TEXT_NODE) {
      throw new Error('Expected one text node for the draft status');
    }
    const sample = () => {
      const style = getComputedStyle(node);
      const words = [...text.data.matchAll(/\S+/g)].map(match => {
        const range = document.createRange();
        range.setStart(text, match.index);
        range.setEnd(text, match.index + match[0].length);
        const {x, y, width, height} = range.getBoundingClientRect();
        return {text:match[0], x, y, width, height};
      });
      const start = parseFloat(style.paddingInlineStart);
      const end = parseFloat(style.paddingInlineEnd);
      return {words, font:style.font, font_css_px:parseFloat(style.fontSize),
        padding_inline_css_px:start, padding_inline_end_css_px:end,
        content_width_css_px:node.clientWidth - start - end};
    };
    const original = sample();
    if (layout === 'after-open' || layout === 'after-open-high') node.style.paddingInline = '3em';
    let placement;
    if (layout === 'after-open-high') {
      const buttons = () => [...node.closest('dialog').querySelectorAll('button')].map(button => {
        const {x, y, width, height} = button.getBoundingClientRect();
        return {text:button.textContent.trim(), x, y, width, height};
      });
      const heading = node.parentElement.querySelector(':scope > h3');
      if (heading?.textContent !== 'Marwyn, the Nurturer') throw new Error('Draft preview heading changed');
      const wrapped = sample();
      const buttons_before = buttons();
      heading.after(node);
      placement = {wrapped, buttons_before, buttons_after:buttons()};
    }
    const actual = sample();
    const index = original.words.findIndex(word => word.text === '98');
    const [count, open, slots] = actual.words.slice(index, index + 3);
    const [oldCount,,oldSlots] = original.words.slice(index, index + 3);
    const labels = sample => sample.words.map(word => word.text).join(' ');
    const sameLine = (a,b) => Math.abs(a.y - b.y) < .5;
    const baseline = sameLine(oldCount, oldSlots);
    const nextLine = slots.y > open.y && slots.x < count.x
      && actual.words.find(word => sameLine(word, slots)) === slots;
    const originalArrangement = baseline && sameLine(count, open) && (layout === 'native' || nextLine);
    const expectedPadding = 3 * actual.font_css_px;
    // At the original width qualify the exact historical line break. At the
    // held-back width the line breaks are an outcome of the frozen CSS.
    const qualified = (!enlarged || innerWidth !== 393 || originalArrangement) && labels(original) === labels(actual)
      && /^98 open slots$/.test([count,open,slots].map(word => word.text).join(' '))
      && original.font === actual.font && actual.font_css_px === (enlarged ? 20 : 16) && actual.content_width_css_px > 0
      && (layout === 'native' ? JSON.stringify(original) === JSON.stringify(actual)
        : ['after-open', 'after-open-high'].includes(layout) && actual.padding_inline_css_px === expectedPadding
          && actual.padding_inline_end_css_px === expectedPadding
          && actual.content_width_css_px < original.content_width_css_px);
    if (placement) {
      const {wrapped, buttons_before, buttons_after} = placement;
      const shift = wrapped.words[0].y - actual.words[0].y;
      const translated = shift > 0 && wrapped.words.every((word, i) => {
        const moved = actual.words[i];
        return word.text === moved.text && word.x === moved.x && word.y - moved.y === shift
          && word.width === moved.width && word.height === moved.height;
      });
      return {layout, qualified:qualified && translated && sameLine(count, open) && nextLine
        && JSON.stringify(buttons_before) === JSON.stringify(buttons_after), original, actual, ...placement};
    }
    return {layout, qualified, original, actual};
  }, {layout, enlarged:rendering === 'enlarged'});
}

module.exports = {applyDraftWrap};
