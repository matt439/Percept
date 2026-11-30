'use strict';

// Narrow the status's line measure symmetrically. The browser lays out the
// original text node, so both lines retain the same ordered word provenance.
async function applyDraftWrap(page, layout) {
  return page.locator('dialog[open] [role=status]').evaluate((node, layout) => {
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
      return {words, font:style.font, font_css_px:parseFloat(style.fontSize),
        padding_inline_css_px:parseFloat(style.paddingInlineStart)};
    };
    const original = sample();
    if (layout === 'after-open') node.style.paddingInline = '3em';
    const actual = sample();
    const index = original.words.findIndex(word => word.text === '98');
    const [count, open, slots] = actual.words.slice(index, index + 3);
    const [oldCount,,oldSlots] = original.words.slice(index, index + 3);
    const labels = sample => sample.words.map(word => word.text).join(' ');
    const sameLine = (a,b) => Math.abs(a.y - b.y) < .5;
    const baseline = sameLine(oldCount, oldSlots);
    const nextLine = slots.y > open.y && slots.x < count.x
      && actual.words.find(word => sameLine(word, slots)) === slots;
    const qualified = baseline && labels(original) === labels(actual)
      && /^98 open slots$/.test([count,open,slots].map(word => word.text).join(' '))
      && original.font === actual.font && actual.font_css_px === 20 && sameLine(count, open)
      && (layout === 'native' ? JSON.stringify(original) === JSON.stringify(actual)
        : layout === 'after-open' && nextLine && actual.padding_inline_css_px === 3 * actual.font_css_px);
    return {layout, qualified, original, actual};
  }, layout);
}

module.exports = {applyDraftWrap};
