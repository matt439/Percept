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
    const sample = () => {
      const style = getComputedStyle(node);
      const words = [...text.data.matchAll(/\S+/g)].map(match => {
        const range = document.createRange();
        range.setStart(text, match.index);
        range.setEnd(text, match.index + match[0].length);
        return {text:match[0], ...rect(range.getBoundingClientRect())};
      });
      return {status:rect(node.getBoundingClientRect()), words,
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
    if (arm === 'beside-actions') apply.before(node);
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
    const fitsBetween = previous.y + previous.height <= actual.status.y
      && actual.status.y + actual.status.height <= applyBox.y
      && count.y > oldCount.y && actual.status.x === applyBox.x && actual.status.width === applyBox.width;
    const qualified = (arm === 'current' && same(original, actual)
        || arm === 'beside-actions' && actual.immediately_before_apply && fitsBetween)
      && !original.immediately_before_apply && other_dom_unchanged
      && node.firstChild === text && originalStatus.isEqualNode(node)
      && original.font === actual.font && actual.font_css_px === fontSize
      && same(original.buttons[buttons.indexOf(apply)], applyBox)
      && actual.words.every(word => visibleAtCentre(node, word))
      && buttons.every((button, index) => !button.disabled && visibleAtCentre(button, actual.buttons[index]));
    return {arm, qualified, other_dom_unchanged, original, actual};
  }, {arm, applyText, fontSize:rendering === 'enlarged' ? 20 : 16});
}

module.exports = {placeCount};
