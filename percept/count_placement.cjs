'use strict';

// Reparent the ordinary live status and let the existing footer arrange it.
// The policy only receives the projector's usual words and control shapes.
async function placeCount(page, arm, applyText, rendering) {
  return page.locator('dialog[open] [role=status]').evaluate((node, {arm, applyText, fontSize}) => {
    const dialog = node.closest('dialog');
    const footer = dialog.querySelector('.sheet-foot');
    const apply = [...footer.querySelectorAll('button')].find(button => button.textContent === applyText);
    const text = node.firstChild;
    if (!apply || apply.disabled || apply.parentElement !== footer || !node.parentElement.matches('.sheet-body')
        || node.childNodes.length !== 1 || text.nodeType !== Node.TEXT_NODE
        || text.data !== '1 of 99 cards outside the command zone. 98 open slots (38 lands, 60 spells).') {
      throw Error('Expected the ordinary Marwyn status and enabled native draft button');
    }
    const rect = ({x, y, width, height}) => ({x, y, width, height});
    const buttons = [...dialog.querySelectorAll('button')];
    function countClipBounds() {
      const status = node.getBoundingClientRect();
      let left = Math.max(0, status.left), top = Math.max(0, status.top);
      let right = Math.min(innerWidth, status.right), bottom = Math.min(innerHeight, status.bottom);
      for (let el = node; el; el = el.parentElement) {
        const style = getComputedStyle(el);
        const box = el.getBoundingClientRect();
        if (style.overflowX !== 'visible') {
          const x = box.left + el.clientLeft;
          left = Math.max(left, x);
          right = Math.min(right, x + el.clientWidth);
        }
        if (style.overflowY !== 'visible') {
          const y = box.top + el.clientTop;
          top = Math.max(top, y);
          bottom = Math.min(bottom, y + el.clientHeight);
        }
        // The modal dialog is in the top layer, outside its ancestors' overflow clips.
        if (el.matches(':modal')) break;
      }
      return {x:left, y:top, width:Math.max(0, right - left), height:Math.max(0, bottom - top)};
    }
    const sample = () => {
      const style = getComputedStyle(node);
      const words = [...text.data.matchAll(/\S+/g)].map(match => {
        const range = document.createRange();
        range.setStart(text, match.index);
        range.setEnd(text, match.index + match[0].length);
        return {text:match[0], ...rect(range.getBoundingClientRect())};
      });
      return {status:rect(node.getBoundingClientRect()), count_clip_bounds:countClipBounds(), words,
        buttons:buttons.map(button => ({text:button.textContent.trim(), ...rect(button.getBoundingClientRect())})),
        immediately_before_apply:node.parentElement === footer && node.nextElementSibling === apply,
        font:style.font, font_css_px:parseFloat(style.fontSize)};
    };
    const withoutStatus = () => {
      const copy = dialog.cloneNode(true);
      copy.querySelector('[role=status]').remove();
      return copy;
    };
    const rest = withoutStatus();
    const originalStatus = node.cloneNode(true);
    const original = sample();
    const together = arm === 'beside-actions-together';
    const footerArm = arm === 'beside-actions' || together;
    if (footerArm) apply.before(node);
    const footerBeforeGrouping = together ? sample() : null;
    if (together) {
      // Nonbreaking spaces preserve the single source text node and every token's index.
      originalStatus.firstChild.data = originalStatus.firstChild.data.replace('98 open slots', '98\u00a0open\u00a0slots');
      text.data = originalStatus.firstChild.data;
    }
    const actual = sample();
    const other_dom_unchanged = rest.isEqualNode(withoutStatus());
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const visibleAtCentre = (element, box) => box.x >= 0 && box.y >= 0 && box.width > 0 && box.height > 0
      && box.x + box.width <= innerWidth && box.y + box.height <= innerHeight
      && element.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
    const applyBox = actual.buttons[buttons.indexOf(apply)];
    const oldCount = original.words.find(word => word.text === '98');
    const count = actual.words.find(word => word.text === '98');
    const previous = actual.buttons.find(button => button.text === 'Preview draft');
    const countWords = actual.words.slice(actual.words.indexOf(count), actual.words.indexOf(count) + 3);
    const clip = actual.count_clip_bounds;
    const countFits = countWords.every(word => word.x >= clip.x && word.y >= clip.y
      && word.x + word.width <= clip.x + clip.width && word.y + word.height <= clip.y + clip.height);
    const fitsBetween = previous.y + previous.height <= actual.status.y
      && actual.status.y + actual.status.height <= applyBox.y
      && count.y > oldCount.y && actual.status.x === applyBox.x && actual.status.width === applyBox.width;
    const qualified = (arm === 'current' && same(original, actual)
        || footerArm && actual.immediately_before_apply && fitsBetween && countFits)
      && (!together || countWords.every(word => word.y === count.y))
      && !original.immediately_before_apply && other_dom_unchanged
      && node.firstChild === text && originalStatus.isEqualNode(node)
      && original.font === actual.font && actual.font_css_px === fontSize
      && same(original.buttons[buttons.indexOf(apply)], applyBox)
      && actual.words.every(word => visibleAtCentre(node, word))
      && buttons.every((button, index) => !button.disabled && visibleAtCentre(button, actual.buttons[index]));
    return {arm, qualified, other_dom_unchanged, original, actual,
      ...(together ? {footer_before_grouping:footerBeforeGrouping} : {})};
  }, {arm, applyText, fontSize:rendering === 'enlarged' ? 20 : 16});
}

module.exports = {placeCount};
