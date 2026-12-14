'use strict';

const {isDeepStrictEqual:same} = require('node:util');
const {settle} = require('./auradream_capture.cjs');

async function arrange(page, fixture, layout) {
  await page.evaluate(({firstId, requestedId, layout, captionAction}) => {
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
      if (layout !== 'caption-below' && layout !== 'caption-action') continue;
      // Keep the native square card and all its hit targets. Put the caption
      // in a second row under it, aligned with the original caption inset.
      const frame = document.createElement('div');
      frame.dataset.perceptCaptionFrame = '';
      card.before(frame);
      frame.append(card, caption);
      Object.assign(caption.style, {position:'relative', display:'table', top:'auto', left:'auto',
        marginLeft:'9px', marginTop:'-1px'});
      if (captionAction) {
        // Only the visible name becomes an input target. Its padded background
        // can extend past the viewport even when the entire word fits.
        const name = document.createElement('span');
        name.dataset.perceptCaptionName = '';
        name.append(caption.firstChild);
        caption.append(name);
      }
    }
  }, {firstId:fixture.firstId, requestedId:fixture.image.id, layout, captionAction:!!fixture.captionAction});
  if (layout === 'caption-action') await activate(page);
  await settle(page);
}

async function activate(page) {
  // Keep the measured caption element, text node and line box. Use the same
  // image record and ordinary lightbox entry point as the native thumbnail.
  await page.locator('[data-percept-caption-frame]').evaluateAll(frames => {
    for (const frame of frames) {
      const caption = frame.querySelector('[data-percept-caption-name]');
      const id = Number(frame.querySelector('.card').dataset.id);
      const record = galleryRecords.find(item => item.id === id);
      if (!record || !record.binned_at) throw Error('Caption needs a binned image record');
      caption.setAttribute('role', 'button');
      caption.tabIndex = 0;
      caption.style.pointerEvents = 'auto';
      caption.style.cursor = 'pointer';
      caption.addEventListener('click', () => openLightbox(record, galleryRecords));
      caption.addEventListener('keydown', event => {
        if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault();
          if (event.key === 'Enter' && !event.repeat) caption.click();
        }
      });
      caption.addEventListener('keyup', event => {
        if (event.key === ' ') { event.preventDefault(); caption.click(); }
      });
    }
  });
}

function actionProof(layout, order, before, after) {
  const target = order.indexOf('Lighthouse');
  const fixed = before.length === 2 && after.length === 2 && same(before.map(row => row.caption), order)
    && before[0].image.y === before[1].image.y
    && before[0].image.x + before[0].image.width <= before[1].image.x
    && before.every(({caption_button, ...row}, index) => {
      const {caption_button:actual, ...other} = after[index];
      return caption_button === null && same(row, other) && row.word_in_capture && row.clickable_image_in_capture
        && row.word.y >= row.image.y + row.image.height && row.word.y < row.image.y + row.image.height + 8;
    });
  const eligible = after.every(row => layout === 'caption-action'
    ? same(row.caption_button, row.caption_box) : row.caption_button === null);
  const qualified = fixed && eligible;
  return {layout, order, before:before[target].word, after:after[target].word, before_captions:before,
    after_captions:after, qualified, reason:qualified ? null : fixed ? 'requested-activation-absent' : 'caption-layout-mismatch'};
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

module.exports = {arrange, activate, proof, actionProof, cleanup};
