'use strict';

const assert = require('node:assert/strict');

// These measurements and native click events belong to the evaluator. They never
// enter the scene passed to the projector or the receipt returned to a policy.
async function selection(page) {
  return page.evaluate(() => {
    const pane = document.querySelector('.lib-detail');
    return {
      route: location.hash,
      pressed_ids: [...document.querySelectorAll('.lib-preview[aria-pressed=true]')].map(node => node.dataset.id),
      selected_ids: [...document.querySelectorAll('a.deck-row[aria-current=true]')].map(node => node.dataset.id),
      pane_id: pane?.dataset.id ?? null,
      pane_title: pane?.querySelector('.lib-detail-title')?.textContent.trim() ?? null,
    };
  });
}

async function measureRows(page) {
  return page.evaluate(() => {
    const rect = ({ x, y, width, height }) => ({ x, y, width, height });
    function words(element) {
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      const result = [];
      let text;
      while ((text = walker.nextNode())) {
        for (const match of text.data.matchAll(/\S+/gu)) {
          const range = document.createRange();
          range.setStart(text, match.index);
          range.setEnd(text, match.index + match[0].length);
          result.push({ text: match[0], ...rect(range.getBoundingClientRect()) });
        }
      }
      return result;
    }
    return [...document.querySelectorAll('.lib-deck-row')].filter(node => node.getClientRects().length)
      .map(node => {
        const link = node.querySelector('a.deck-row'), title = link.querySelector('.deck-title');
        const button = node.querySelector('button.lib-preview');
        if (link.dataset.id !== button.dataset.id) throw Error('Library row and Preview deck identities differ');
        return { id: button.dataset.id, title: title.innerText.trim(), label: button.innerText.trim(),
          row_bounds: rect(node.getBoundingClientRect()), link_bounds: rect(link.getBoundingClientRect()),
          title_bounds: rect(title.getBoundingClientRect()), button_bounds: rect(button.getBoundingClientRect()),
          title_words: words(title), button_words: words(button) };
      });
  });
}

async function start(page, spec) {
  assert(['original', 'named'].includes(spec.layout) && ['label', 'row'].includes(spec.policy));
  const rows = await measureRows(page);
  const targets = rows.filter(row => row.title === spec.title);
  assert.equal(targets.length, 1, 'Expected exactly one row for the requested deck');
  assert(rows.length > 1 && new Set(rows.map(row => row.id)).size === rows.length, 'Need distinct competing deck rows');
  for (const row of rows) {
    const link = row.link_bounds, button = row.button_bounds;
    assert.equal(row.label, spec.layout === 'named' ? `Preview ${row.title}` : 'Preview');
    assert.equal(row.button_words.map(w => w.text).join(' '), row.label);
    assert.equal(row.title_words.map(w => w.text).join(' '), row.title);
    assert(row.button_words.every(w => w.width > 0 && w.height > 0));
    assert(row.title_words.every(w => w.width > 0 && w.height > 0));
    if (spec.layout === 'named') assert(button.y >= link.y + link.height - 1, 'Named Preview belongs below the deck link');
    else assert(button.x >= link.x + link.width - 1, 'Original Preview belongs beside the deck link');
  }
  const initial = await selection(page);
  assert.deepEqual(initial.pressed_ids, [initial.pane_id]);
  assert.deepEqual(initial.selected_ids, [initial.pane_id]);
  assert(rows.some(row => row.id === initial.pane_id && row.title === initial.pane_title));
  assert.notEqual(initial.pane_id, targets[0].id, 'The requested deck must start unselected');

  await page.evaluate(() => {
    const key = Symbol.for('perceptLibraryClickEvents');
    if (window[key]) throw Error('Library witness already installed');
    const events = [];
    window[key] = events;
    document.addEventListener('click', event => {
      if (!event.isTrusted) return;
      const element = event.target.closest('button, a, input, select, textarea, summary, [role=button]');
      const bounds = element?.getBoundingClientRect();
      const hit = document.elementFromPoint(event.clientX, event.clientY);
      events.push({
        trusted: event.isTrusted, click_index: events.length + 1, client_x: event.clientX, client_y: event.clientY,
        control_identity: element ? window[Symbol.for('perceptControlIdentities')]?.get(element) ?? null : null,
        control_label: element?.innerText?.trim() ?? null,
        control_bounds: bounds ? { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height } : null,
        hit_recipient: Boolean(hit && element?.contains(hit)),
        preview_id: element?.matches('button.lib-preview') ? element.dataset.id : null,
        row_id: element?.closest('.lib-deck-row')?.querySelector('a.deck-row')?.dataset.id ?? null,
      });
    }, true);
  });
  return { layout: spec.layout, target_id: targets[0].id, target_title: spec.title, selection: initial, rows };
}

async function clickEvent(page, ordinal) {
  const witness = await page.evaluate(index => {
    const events = window[Symbol.for('perceptLibraryClickEvents')];
    return events?.length === index ? events[index - 1] : null;
  }, ordinal);
  assert(witness?.trusted && witness.click_index === ordinal, 'Missing or unexpected native Library click');
  const box = witness.control_bounds;
  assert(witness.hit_recipient && box && witness.client_x >= box.x && witness.client_x < box.x + box.width
    && witness.client_y >= box.y && witness.client_y < box.y + box.height,
    'The native Library click must hit its recorded recipient at its event-time position');
  return witness;
}

function selected(state, id) {
  return state.pane_id === id && state.selected_ids.length === 1 && state.selected_ids[0] === id
    && state.pressed_ids.length === 1 && state.pressed_ids[0] === id;
}

module.exports = { start, selection, measureRows, clickEvent, selected };
