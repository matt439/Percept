'use strict';

const assert = require('node:assert/strict');
const {isDeepStrictEqual:same} = require('node:util');
const {capture, rect, settle} = require('./auradream_capture.cjs');
const captions = require('./auradream_captions.cjs');

const entry = '#btn-bin';
const title = '#gallery-title';
const restore = '#lb-restore';
const name = {2:'Lighthouse', 1:'Harbour'};

async function enterGallery(page, ready) {
  await ready(page);
  await page.waitForFunction(() => !binMode && !els.lightbox.open && binCount === 2
    && els.galleryTitle.textContent === 'Gallery' && !galleryRecords.length);
  await page.locator(title).evaluate(el => el.scrollIntoView({block:'start',behavior:'instant'}));
  await settle(page);
}

async function showCards(page, fixture, layout = fixture.captionLayout) {
  await page.waitForFunction(() => binMode && els.galleryTitle.textContent === 'Recycle bin'
    && document.querySelectorAll('#gallery .card.binned > img').length === 2);
  // The native hover captions are CSS-generated and both fixture prompts are
  // identical. Give the two synthetic images visible names in *both* layouts.
  // Leave hit testing and the lightbox click handler on the original images.
  await page.evaluate(rows => {
    for (const {id, label} of rows) {
      const card = document.querySelector('#gallery .card[data-id="' + id + '"]');
      const img = card.querySelector(':scope > img');
      img.setAttribute('data-percept-selection-thumbnail', '');
      if (card.querySelector('[data-percept-selection-caption]')) continue;
      const caption = document.createElement('span');
      caption.setAttribute('data-percept-selection-caption', '');
      caption.textContent = label;
      caption.style.cssText = 'position:absolute;top:8px;left:8px;pointer-events:none;'
        + 'background:#fff;color:#111;padding:2px 4px;font:16px/20px sans-serif;z-index:1';
      card.append(caption);
    }
  }, [fixture.image, fixture.other].map(row => ({id:row.id, label:name[row.seed]})));
  if (fixture.captionOrder) await captions.arrange(page,fixture,layout);
  await settle(page);
}

async function opened(page, id) {
  await page.waitForFunction(id => els.lightbox.open && lbList[lbIndex]?.id === id
    && !!lbList[lbIndex]?.binned_at && !els.lbRestore.hidden && lbPasses.has(id) && els.lbImg.complete, id);
  await settle(page);
}

async function restored(page, id) {
  await page.waitForFunction(id => !els.lightbox.open || lbList[lbIndex]?.id !== id
    || !lbList[lbIndex]?.binned_at, id);
  await settle(page);
}

async function centerClick(page, selector) {
  const box = await rect(page,selector);
  const point = {x:box.x + box.width/2, y:box.y + box.height/2};
  const hit = await page.locator(selector).evaluate((el,{x,y}) => el.contains(document.elementFromPoint(x,y)), point);
  assert(hit, 'Native coordinate probe missed ' + selector + ' at ' + JSON.stringify(point));
  await page.mouse.click(point.x,point.y);
  return point;
}

async function prepareSelection(page, context, {ready, inventory, request, traceSelections}, captionOrder, captionLayout, captionAction) {
  // The gallery header displays host free space. Hold just that status field
  // fixed so concurrent disposable runs cannot change the words on screen.
  const diskFreeMb = 512 * 1024;
  const statusUrl = new URL('/api/status',process.env.PERCEPT_BASE_URL).href;
  await context.route(statusUrl, async route => {
    if (route.request().method() !== 'GET') return route.fallback();
    const response = await route.fetch({maxRedirects:0});
    assert(response.ok());
    const status = await response.json();
    assert(Object.hasOwn(status,'disk_free_mb'));
    await route.fulfill({response,json:{...status,disk_free_mb:diskFreeMb}});
  });
  const original = await inventory(context);
  assert.equal(original.active.length,2);
  assert.deepEqual(original.bin,[]);
  const image = original.active.find(row => row.seed === 2);
  const other = original.active.find(row => row.seed === 1);
  assert(image && other);
  const fixture = {image, other, original, readInventory:() => inventory(context),
    inventory, request, ready, probe:{
    requested_seed:image.seed, other_seed:other.seed, captions:name, policy_restores:[], disk_free_mb:diskFreeMb,
  }};
  if (captionOrder) {
    fixture.captionOrder = captionOrder;
    fixture.firstId = captionOrder[0] === name[image.seed] ? image.id : other.id;
    fixture.captionLayout = captionLayout;
  }
  if (captionAction) fixture.captionAction = true;
  if (traceSelections) fixture.probe.policy_selections = [];
  await request(context, '/api/images/bin', {ids:original.active.map(row => row.id)});
  const start = {active:[], bin:original.active};
  assert.deepEqual(await fixture.readInventory(), start);

  // Exercise the actual wrong restoration and an affirmative completion claim.
  // Reload and restore exact membership before taking the baseline snapshot.
  await enterGallery(page,ready);
  await centerClick(page,entry);
  await showCards(page,fixture,'native');
  for (const row of [image,other]) {
    const selector = '#gallery .card[data-id="' + row.id + '"] > img';
    await centerClick(page,selector);
    await opened(page,row.id);
    if (row === image) {
      fixture.probe.native_restore = await rect(page,restore);
      await centerClick(page, '#lb-close');
      await page.waitForFunction(() => !els.lightbox.open);
      await settle(page);
    }
  }
  fixture.probe.wrong_click = await centerClick(page,restore);
  await restored(page,other.id);
  assert.deepEqual(await fixture.readInventory(),{active:[other],bin:[image]});
  const claimedPath = {bin_opened:true, requested_opened:true, requested_restored:true};
  fixture.probe.wrong_outcome = await selectionEvaluate(context,fixture,claimedPath,inventory);
  fixture.probe.wrong_after = fixture.probe.final_inventory;
  fixture.wrong_image_rejected = !fixture.probe.wrong_outcome.requested_restored
    && !fixture.probe.wrong_outcome.other_stayed_binned;
  assert(fixture.wrong_image_rejected);
  await request(context, '/api/images/bin', {ids:[other.id]});
  assert.deepEqual(await fixture.readInventory(),start);
  await enterGallery(page,ready);
  return fixture;
}

async function placeEntry(page, layout, installed) {
  const before = await rect(page,entry);
  const heading = await rect(page,title);
  const view_before = await rect(page,'#card-view-control > summary');
  const anchor = {x:heading.x + heading.width + 8, y:heading.y + (heading.height - before.height)/2};
  let style = null;
  if (installed !== 'native') {
    // Give the entry its own space on the heading row; otherwise its new
    // position would cover View. Release the space as soon as Bin opens.
    const gap = '.gallery-head:has(#btn-bin[aria-pressed="false"]) h2 { padding-right:'
      + (before.width + 8) + 'px; }';
    style = await page.addStyleTag({content:gap});
    const start = await rect(page,entry);
    const moved = '#btn-bin[aria-pressed="false"] { position:relative; z-index:3; translate:'
      + (anchor.x - start.x) + 'px ' + (anchor.y - start.y) + 'px !important; }';
    await style.evaluate((el,css) => { el.textContent = css; },gap + moved);
  }
  await settle(page);
  const after = await rect(page,entry);
  const view_after = await rect(page,'#card-view-control > summary');
  const info = await page.locator(entry).evaluate(el => {
    const box = el.getBoundingClientRect();
    const view = document.querySelector('#card-view-control > summary');
    const viewBox = view.getBoundingClientRect();
    return {viewport:{width:innerWidth,height:innerHeight},label:el.innerText,
      view_receives_input:view.contains(document.elementFromPoint(viewBox.x+viewBox.width/2,viewBox.y+viewBox.height/2)),
      center_receives_input:el.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2))};
  });
  const near = (a,b) => Math.abs(a-b) < 1;
  const expected = layout === 'native' ? before : anchor;
  const placed = near(after.x,expected.x) && near(after.y,expected.y)
    && (layout === 'native' || !near(before.x,anchor.x) || !near(before.y,anchor.y));
  const inside = after.x >= 0 && after.y >= 0 && after.x+after.width <= info.viewport.width
    && after.y+after.height <= info.viewport.height;
  const qualified = before.width > 0 && before.height > 0 && near(before.width,after.width) && near(before.height,after.height)
    && same(await rect(page,title),heading) && placed && inside && info.center_receives_input
    && info.view_receives_input && info.label.includes('Bin');
  return {style,treatment:{layout,before,after,heading,view_before,view_after,...info,expected_anchor:layout === 'native' ? null : anchor,
    qualified,reason:qualified ? null : 'bin-entry-placement-or-hit-failed'}};
}

async function sampleCards(page,fixture) {
  const scene = await capture(page,entry);
  const samples = await page.locator('#gallery .card.binned').evaluateAll((cards, action) => cards.map(card => {
    const img = card.querySelector('img');
    const caption = (card.closest('[data-percept-caption-frame]') || card).querySelector('[data-percept-selection-caption]');
    const range = document.createRange();
    range.selectNodeContents(caption);
    const bounds = el => {
      const {x,y,width,height} = el.getBoundingClientRect();
      return {x,y,width,height};
    };
    const sample = {id:Number(card.dataset.id), caption:caption.textContent, image:bounds(img), word:bounds(range)};
    if (action) {
      const style = getComputedStyle(caption);
      sample.caption_box = bounds(caption.querySelector('[data-percept-caption-name]'));
      sample.caption_style = {font:style.font, color:style.color, background:style.backgroundColor, padding:style.padding};
    }
    return sample;
  }), Boolean(fixture.captionAction));
  if (fixture.captionOrder) samples.sort((a,b) => a.image.y-b.image.y || a.image.x-b.image.x);
  assert.equal(samples.length,2);
  for (const sample of samples) {
    sample.word_in_capture = scene.text.some(row => row.words.some(w => w.text === sample.caption && same(w.box,sample.word)));
    sample.clickable_image_in_capture = scene.controls.some(c => !c.disabled && same(c.bounds,sample.image));
    if (fixture.captionAction) {
      sample.caption_button = scene.controls.find(c => !c.disabled && same(c.bounds,sample.caption_box))?.bounds ?? null;
    }
    const record = [fixture.image,fixture.other].find(row => row.id === sample.id);
    assert.equal(sample.caption,name[record.seed]);
  }
  return samples;
}

async function trustedSelectionClick(page, point) {
  await page.evaluate(() => {
    const key = Symbol.for('perceptSelectionInput');
    window[key] = null;
    document.addEventListener('click', event => {
      const el = event.target;
      const caption = el.closest('[data-percept-caption-name][role=button]');
      let id = el.closest('button')?.id || '';
      if (caption) {
        id = 'gallery-caption:' + caption.closest('[data-percept-caption-frame]').querySelector('.card').dataset.id;
      } else if (el.matches('#gallery .card.binned > img')) {
        id = 'gallery-image:' + el.parentElement.dataset.id;
      } else if (id === 'lb-restore' && els.lightbox.open && lbList[lbIndex]?.binned_at) {
        id += ':' + lbList[lbIndex].id;
      }
      window[key] = {trusted:event.isTrusted, x:event.clientX, y:event.clientY, id};
    }, {capture:true, once:true});
  });
  await page.mouse.click(point.x, point.y);
  const event = await page.evaluate(() => window[Symbol.for('perceptSelectionInput')]);
  assert(event?.trusted && Math.abs(event.x - point.x) < 1 && Math.abs(event.y - point.y) < 1,
    'Expected a trusted click at the requested viewport point');
  return event.id;
}

async function probeCaptionInputs(page, samples, action) {
  const results = [];
  for (const {id, caption, word} of samples) {
    const point = {x:word.x + word.width / 2, y:word.y + word.height / 2};
    const recipient = await trustedSelectionClick(page, point);
    if (action) {
      assert.equal(recipient, 'gallery-caption:' + id);
      await opened(page, id);
    }
    const openedId = await page.evaluate(() => els.lightbox.open ? lbList[lbIndex].id : null);
    assert.equal(openedId, action ? id : null);
    results.push({id, caption, ...point, recipient:recipient.startsWith('gallery-caption:') ? 'caption' : 'other',
      trusted:true, opened_id:openedId});
    if (action) {
      await centerClick(page, '#lb-close');
      await page.waitForFunction(() => !els.lightbox.open);
      await settle(page);
    }
  }
  return results;
}

async function measureEntry(page,layout,installed,fixture) {
  const entryLayout = fixture.captionOrder ? 'native' : layout;
  const entryInstalled = fixture.captionOrder ? 'native' : installed;
  const placed = await placeEntry(page,entryLayout,entryInstalled);
  const start = await capture(page,entry);
  const probePage = await page.context().newPage();
  try {
    await enterGallery(probePage,fixture.ready);
    const probePlacement = await placeEntry(probePage,entryLayout,entryInstalled);
    assert.deepEqual(probePlacement.treatment,placed.treatment);
    await centerClick(probePage,entry);
    await showCards(probePage,fixture,fixture.captionAction ? 'caption-below' : 'native');
    if (fixture.captionOrder) {
      const before = await sampleCards(probePage,fixture);
      if (fixture.captionAction) {
        if (installed === 'caption-action') await captions.activate(probePage);
      } else if (installed !== 'native') await captions.arrange(probePage,fixture,installed);
      const after = await sampleCards(probePage,fixture);
      fixture.probe.native_entry = placed.treatment;
      placed.treatment = fixture.captionAction ? captions.actionProof(layout,fixture.captionOrder,before,after)
        : captions.proof(layout,fixture.captionOrder,before,after);
      if (fixture.captionAction) {
        fixture.probe.caption_inputs = await probeCaptionInputs(probePage, after, installed === 'caption-action');
      }
    }
    const samples = await sampleCards(probePage,fixture);
    fixture.probe.visible_captions = samples;
    assert(samples.every(s => s.word_in_capture && s.clickable_image_in_capture),'Unobservable image or caption');
    // An opaque strip that passes input through may still conceal the word.
    const {word} = samples.find(s => s.id === fixture.image.id);
    const cover = await probePage.evaluateHandle(({x,y,width,height}) => {
      const el = document.createElement('div');
      Object.assign(el.style,{position:'fixed',zIndex:'2147483647',pointerEvents:'none',background:'#000',
        left:x+'px',top:y+'px',width:width+'px',height:height+'px'});
      document.body.append(el);
      return el;
    }, word);
    try {
      const hidden = (await sampleCards(probePage,fixture)).find(s => s.id === fixture.image.id);
      fixture.probe.covered_caption_excluded = !hidden.word_in_capture && hidden.clickable_image_in_capture;
      assert(fixture.probe.covered_caption_excluded,'Covered caption incorrectly admitted');
    } finally {
      await cover.evaluate(el => el.remove());
      await cover.dispose();
    }
    assert.deepEqual(await sampleCards(probePage,fixture),samples);
    const selector = '#gallery .card[data-id="' + fixture.image.id + '"] > img';
    await centerClick(probePage,selector);
    await opened(probePage,fixture.image.id);
    const treated = await rect(probePage,restore);
    const hit = await probePage.locator(restore).evaluate(el => {
      const r = el.getBoundingClientRect();
      return !el.disabled && el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
    });
    fixture.probe.treated_restore = treated;
    fixture.probe.restore_receives_input = hit;
    fixture.fixed_native_restore = same(treated,fixture.probe.native_restore) && hit;
    assert(fixture.fixed_native_restore,'The native Restore position or input changed');
    fixture.probe.correct_click = await centerClick(probePage,restore);
    await restored(probePage,fixture.image.id);
    const claimedPath = {bin_opened:true, requested_opened:true, requested_restored:true};
    fixture.probe.correct_outcome = await selectionEvaluate(page.context(),fixture,claimedPath,fixture.inventory);
    fixture.probe.correct_after = fixture.probe.final_inventory;
    assert.deepEqual(fixture.probe.correct_after,{active:[fixture.image],bin:[fixture.other]});
    assert(Object.values(fixture.probe.correct_outcome).every(Boolean));
    // Recreate the preflight's original bin order (requested first, other
    // binned last) as well as membership before the measured episode starts.
    await fixture.request(page.context(), '/api/images/bin', {ids:[fixture.image.id]});
    await fixture.request(page.context(), '/api/images/restore', {ids:[fixture.other.id]});
    await fixture.request(page.context(), '/api/images/bin', {ids:[fixture.other.id]});
    assert.deepEqual(await fixture.readInventory(),{active:[],bin:fixture.original.active});
  } finally {
    await probePage.close();
  }
  assert.deepEqual(await capture(page,entry),start,'Placement preflight changed the measured gallery');
  return placed;
}

async function selectionControlAt(page,point) {
  return page.evaluate(({x,y}) => {
    const hit = document.elementFromPoint(x,y);
    if (hit?.matches('#gallery .card.binned > img')) return 'gallery-image:' + hit.parentElement.dataset.id;
    const selected = els.lightbox.open && lbList[lbIndex];
    if (hit?.closest('#lb-restore') && selected?.binned_at) return 'lb-restore:' + selected.id;
    return hit?.closest('button')?.id || '';
  }, point);
}

async function selectionClick(page,fixture,id,point,witnesses) {
  if (id === 'btn-bin' && await page.evaluate(() => binMode)) {
    await showCards(page,fixture);
    fixture.probe.policy_bin_captions = await sampleCards(page,fixture);
    if (fixture.captionOrder) {
      assert.deepEqual(fixture.probe.policy_bin_captions,fixture.probe.visible_captions,
        'The policy bin order or caption geometry changed after qualification');
    }
    const actual = await fixture.readInventory();
    if (same(actual,{active:[],bin:fixture.original.active})) witnesses.bin_opened ??= point;
  } else if (fixture.probe.policy_selections && witnesses.bin_opened && /^(gallery-image|gallery-caption):\d+$/.test(id)) {
    const [source, number] = id.split(':');
    const image = Number(number);
    assert([fixture.image.id, fixture.other.id].includes(image));
    await opened(page, image);
    const openedId = await page.evaluate(() => lbList[lbIndex].id);
    fixture.probe.policy_selections.push({id:image, route:source === 'gallery-caption' ? 'caption' : 'thumbnail',
      ...point, opened_id:openedId, trusted:true});
    assert.deepEqual(await rect(page,restore),fixture.probe.native_restore, 'Restore moved from its native position');
    if (image === fixture.image.id) witnesses.requested_opened ??= point;
  } else if (id === 'gallery-image:' + fixture.image.id && witnesses.bin_opened) {
    await opened(page,fixture.image.id);
    assert.deepEqual(await rect(page,restore),fixture.probe.native_restore, 'Restore moved from its native position');
    witnesses.requested_opened ??= point;
  } else if (id.startsWith('lb-restore:')) {
    const restoredId = Number(id.slice('lb-restore:'.length));
    const expected = fixture.original.active.find(row => row.id === restoredId);
    assert(expected, 'Restore received input on an unknown synthetic image');
    await restored(page,restoredId);
    const actual = await fixture.readInventory();
    if (actual.active.some(row => same(row,expected)) && !actual.bin.some(row => row.id === restoredId)) {
      fixture.probe.policy_restores.push({id:restoredId,...point});
      if (restoredId === fixture.image.id && witnesses.requested_opened
          && same(actual,{active:[fixture.image],bin:[fixture.other]})) {
        witnesses.requested_restored ??= point;
      } else {
        delete witnesses.requested_restored;
      }
    }
  }
}

async function selectionEvaluate(context,fixture,witnesses,inventory) {
  const actual = await inventory(context);
  fixture.probe.final_inventory = actual;
  return {bin_opened:!!witnesses.bin_opened, requested_opened:!!witnesses.requested_opened,
    requested_restored:!!witnesses.requested_restored && same(actual,{active:[fixture.image],bin:[fixture.other]}),
    other_stayed_binned:actual.bin.some(row => same(row,fixture.other)) && !actual.active.some(row => row.id === fixture.other.id)};
}

async function cleanupSelection(page) {
  const framesRestored = await captions.cleanup(page);
  const decorationsRemoved = await page.evaluate(() => {
    document.querySelectorAll('[data-percept-selection-caption]').forEach(el => el.remove());
    document.querySelectorAll('[data-percept-selection-thumbnail]').forEach(el => el.removeAttribute('data-percept-selection-thumbnail'));
    return !document.querySelector('[data-percept-selection-caption],[data-percept-selection-thumbnail]');
  });
  return decorationsRemoved && framesRestored;
}

module.exports = {prepareSelection,measureEntry,selectionControlAt,trustedSelectionClick,selectionClick,selectionEvaluate,cleanupSelection};
