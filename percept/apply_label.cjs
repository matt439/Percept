'use strict';

// The same native button and text node keep the handler, layout and source order.
// Keep its identity and trusted event witness in the fixture's browser context.
async function installApplyLabel(page, arm) {
  const original = 'Use this draft';
  const button = page.locator('dialog[open]').getByRole('button', {name:original, exact:true});
  const observer = await button.evaluateHandle((node, {arm, original}) => {
    const word = node.firstChild;
    if (node.disabled || node.childNodes.length !== 1 || word.nodeType !== Node.TEXT_NODE || word.data !== original) {
      throw Error('Expected the enabled ordinary draft button and its original text node');
    }
    const measure = () => {
      const {x, y, width, height} = node.getBoundingClientRect();
      return {x, y, width, height};
    };
    const bounds = measure();
    if (arm === 'short') word.data = 'Apply';
    const actual = node.innerText.trim();
    if (actual !== (arm === 'short' ? 'Apply' : original) || JSON.stringify(bounds) !== JSON.stringify(measure())
        || !node.contains(document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2))) {
      throw Error('The native draft button changed bounds or its label is unavailable');
    }
    let pointerIndex = 0;
    let activation = null;
    const observe = event => {
      if (!event.isTrusted || event.pointerType !== 'mouse') return;
      pointerIndex++;
      if (node.contains(event.target)) {
        activation = {recipient:'draft-apply', label:node.innerText.trim(), pointer_index:pointerIndex,
          x:event.clientX, y:event.clientY};
      }
    };
    document.addEventListener('click', observe, true);
    return () => {
      document.removeEventListener('click', observe, true);
      return {arm, original, actual, bounds, activation};
    };
  }, {arm, original});
  return async () => {
    try {
      return await observer.evaluate(finish => finish());
    } finally {
      await observer.dispose();
    }
  };
}

module.exports = {installApplyLabel};
