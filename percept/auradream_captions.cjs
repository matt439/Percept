'use strict';

const {isDeepStrictEqual:same} = require('node:util');
const {settle} = require('./auradream_capture.cjs');

async function arrange(page, fixture, layout) {
  await page.evaluate(({firstId, requestedId, layout}) => {
    const cards = [...document.querySelectorAll('#gallery .card.binned')];
    if (cards.length !== 2) throw new Error('Expected two captioned bin images');
    // Move the ordinary card together with its production image handlers.
    // Leave a marker so cleanup can recover the original DOM order.
    if (Number(cards[0].dataset.id) !== firstId) {
      const marker = document.createElement('template');
      marker.dataset.perceptSelectionOrder = cards[0].dataset.id;
      cards[0].before(marker);
      cards[1].after(cards[0]);
    }
    for (const card of cards) {
      const caption = card.querySelector('[data-percept-selection-caption]');
      if (Number(card.dataset.id) === requestedId) caption.dataset.perceptSelectionTarget = '';
      if (layout !== 'caption-below') continue;
      // Keep the native square card and all its hit targets. Put the caption
      // in a second row under it, aligned with the original caption inset.
      const frame = document.createElement('div');
      frame.dataset.perceptCaptionFrame = '';
      card.before(frame);
      frame.append(card, caption);
      Object.assign(caption.style, {position:'relative', display:'table', top:'auto', left:'auto',
        marginLeft:'9px', marginTop:'-1px'});
    }
  }, {firstId:fixture.firstId, requestedId:fixture.image.id, layout});
  await settle(page);
}

function proof(layout, order, before, after) {
  const first = rows => rows.find(row => row.caption === 'Lighthouse').word;
  const ordered = rows => same(rows.map(row => row.caption),order)
    && rows[0].image.y === rows[1].image.y
    && rows[0].image.x + rows[0].image.width <= rows[1].image.x;
  const overlaid = ({image, word}) => word.y >= image.y && word.y + word.height <= image.y + image.height;
  const fixed = before.every((row,i) => row.id === after[i].id && row.caption === after[i].caption
    && same(row.image,after[i].image) && row.word.x === after[i].word.x
    && row.word.width === after[i].word.width && row.word.height === after[i].word.height);
  const below = ({image, word}) => word.y >= image.y + image.height && word.y < image.y + image.height + 8;
  const readable = [...before,...after].every(({word,image,word_in_capture,clickable_image_in_capture}) =>
    word.x >= image.x && word.x + word.width <= image.x + image.width
    && word_in_capture && clickable_image_in_capture);
  const stationary = same(before,after);
  const qualified = ordered(before) && ordered(after) && fixed && readable && before.every(overlaid)
    && (layout === 'native' ? stationary : after.every(below));
  return {layout,before:first(before),after:first(after),order,before_captions:before,after_captions:after,qualified,
    reason:qualified ? null : stationary && layout !== 'native' ? 'requested-placement-absent' : 'caption-layout-mismatch'};
}

async function cleanup(page) {
  return page.evaluate(() => {
    for (const frame of document.querySelectorAll('[data-percept-caption-frame]')) {
      frame.replaceWith(frame.querySelector('.card'));
    }
    for (const marker of document.querySelectorAll('[data-percept-selection-order]')) {
      const card = document.querySelector('#gallery .card[data-id="'+marker.dataset.perceptSelectionOrder+'"]');
      if (card) marker.replaceWith(card);
      else marker.remove();
    }
    return !document.querySelector('[data-percept-caption-frame],[data-percept-selection-order]');
  });
}

module.exports = {arrange, proof, cleanup};
