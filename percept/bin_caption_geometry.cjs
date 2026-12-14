'use strict';

// Trusted geometry and native input measurements for the long bin.
const assert = require('node:assert/strict');
const {capture, rect, settle} = require('./auradream_capture.cjs');

function checkPlacement(placement, original, actual) {
  const {rows:before, ...start} = original;
  const {rows:after, ...placed} = actual;
  assert.deepEqual(placed,start,'Caption placement changed the scrollport or start offset');
  assert.equal(before.length,18);
  assert.equal(after.length,before.length);
  for (let i=0; i<before.length; i++) {
    const source = before[i], row = after[i];
    assert.deepEqual([row.id,row.caption,row.image], [source.id,source.caption,source.image]);
    const image = row.image;
    for (const key of ['label','word']) {
      const {y:oldY,...oldBox} = source[key];
      const {y,...box} = row[key];
      assert.deepEqual(box,oldBox,'Only the vertical position of the caption may change');
      assert(box.width > 0 && box.height > 0 && box.x >= image.x && box.x+box.width <= image.x+image.width);
      assert(oldY >= image.y && oldY+box.height <= image.y+image.height,'Original caption must overlay its image');
      if (placement === 'overlay') assert.equal(y,oldY);
      else assert(y >= image.y+image.height && y < image.y+image.height+8,
        'Caption must sit directly below its image: ' + JSON.stringify({caption:row.caption,part:key,
          gap:y-image.y-image.height,overlay:source[key],placed:row[key],image}));
    }
  }
}

async function probeCaptions(page, geometry, harbour, placement, clickBox) {
  const {caption,word} = geometry.rows.find(row => row.id === harbour);
  const visibleAt = async box => {
    const scene = await capture(page,'#lb-restore');
    return scene.text.some(row => row.words.some(w => w.text === caption &&
      ['x','y','width','height'].every(k => w.box[k] === box[k])));
  };
  assert(await visibleAt(word),'The starting Harbour word did not reach trusted capture');
  const click = await clickBox(page,word,1);
  const overlay = placement === 'overlay';
  assert.equal(click.recipient.role,overlay ? 'image' : 'other','Unexpected recipient at the word');
  assert.equal(click.opened_id,overlay ? harbour : null,'The word opened an unexpected lightbox');
  if (overlay) {
    assert.equal(click.recipient.id,harbour);
    await clickBox(page,await rect(page,'#lb-close'),2);
  }

  const cover = await page.evaluateHandle(box => {
    const cover = document.createElement('div');
    Object.assign(cover.style,{position:'fixed',left:box.x+'px',top:box.y+'px',width:box.width+'px',
      height:box.height+'px',background:'black',zIndex:'2147483647',pointerEvents:'none'});
    document.body.append(cover);
    return cover;
  }, word);
  try {
    assert(!await visibleAt(word),'An opaque cover must exclude the caption from capture');
  } finally {
    await cover.evaluate(el => el.remove());
    await cover.dispose();
  }
  // Place the viewport edge of the scroll container through the middle of
  // the actual word, while the whole word is still on the browser screen.
  const grid = page.locator('#gallery');
  let clipped;
  try {
    await grid.evaluate((el,y) => {el.scrollTop = y;},geometry.start + word.y + word.height/2 - geometry.grid.y);
    await settle(page);
    const offset = await grid.evaluate(el => el.scrollTop);
    clipped = {...word,y:word.y+geometry.start-offset};
    assert(clipped.y < geometry.grid.y && clipped.y+clipped.height > geometry.grid.y);
    assert(!await visibleAt(clipped),'A word clipped by the bin must be excluded from capture');
  } finally {
    await grid.evaluate((el,y) => {el.scrollTop = y;},geometry.start);
    await settle(page);
  }
  assert(await visibleAt(word),'Removing the cover and clip did not restore the readable caption');
  return {id:harbour,caption,word,recipient:overlay ? 'image' : 'plain',image_id:click.opened_id,
    input:click,visible:true,covered_excluded:true,clipped_excluded:true,clipped_word:clipped,restored:true};
}

async function beforeWheel(page, {x,y}) {
  await page.evaluate(({x,y}) => window.perceptBinFixture.beforeWheel(x,y), {x,y});
}

async function witnessScroll(page, request, recordTarget=false) {
  const wheel = await page.evaluate(() => {
    const events = window.perceptBinFixture.wheels;
    if (events.length !== 1) throw new Error('Expected one native wheel event for the admitted scroll');
    const grid = document.querySelector('#gallery');
    return {...events.shift(),after:grid.scrollTop,grid_y_after:grid.getBoundingClientRect().y};
  });
  assert(wheel.trusted && Math.abs(wheel.x-request.x) < 1 && Math.abs(wheel.y-request.y) < 1 &&
    wheel.dx === request.dx && wheel.dy === request.dy,'Native wheel event differed from the projected input');
  if (recordTarget) {
    assert.equal(wheel.same_target,true,'Wheel event did not land on the sampled element at its starting offset');
    delete wheel.same_target;
    const box = wheel.target_bounds;
    assert(box.width > 0 && box.height > 0 && request.x >= box.x && request.x < box.x+box.width &&
      request.y >= box.y && request.y < box.y+box.height,'Wheel point missed the measured recipient');
    return {...wheel,client_x:wheel.x,client_y:wheel.y,x:request.x,y:request.y};
  }
  return {...wheel,x:request.x,y:request.y};
}

async function probeWheel(page, geometry, harbour) {
  const target = geometry.rows.find(row => row.id === harbour).image;
  const request = {x:target.x+target.width/2,y:target.y+target.height/2,dx:0,dy:288};
  const initial = await capture(page,'#lb-restore');
  const hasWord = (scene,label,box) => scene.text.some(line => line.words.some(
    word => word.text === label && ['x','y','width','height'].every(k => word.box[k] === box[k])));
  const grid = page.locator('#gallery');
  let thumbnail, newly_visible;
  try {
    await page.mouse.move(request.x,request.y);
    await beforeWheel(page,request);
    await page.mouse.wheel(request.dx,request.dy);
    await page.waitForFunction(start => document.querySelector('#gallery').scrollTop > start,geometry.start);
    await settle(page);
    thumbnail = await witnessScroll(page,request,true);
    assert.deepEqual(thumbnail.recipient,{role:'image',id:harbour});
    assert.deepEqual(thumbnail.target_bounds,target);
    assert.equal(thumbnail.before,geometry.start);
    assert(thumbnail.after > thumbnail.before && thumbnail.after <= geometry.maximum);
    assert.equal(thumbnail.grid_y_before,geometry.grid.y);
    assert.equal(thumbnail.grid_y_after,geometry.grid.y);
    const current = await capture(page,'#lb-restore');
    const bottom = geometry.grid.y+geometry.grid.height;
    for (const row of geometry.rows) {
      if (row.word.y < bottom) continue;
      const word = {...row.word,y:row.word.y+geometry.start-thumbnail.after};
      if (word.y >= geometry.grid.y && word.y+word.height <= bottom && hasWord(current,row.caption,word)) {
        assert(!hasWord(initial,row.caption,row.word),'Off-grid caption was captured before scrolling');
        newly_visible = {id:row.id,caption:row.caption,word};
        break;
      }
    }
    assert(newly_visible,'Wheel failed to expose a previously off-grid image name in capture');
  } finally {
    await grid.evaluate((el,start) => {el.scrollTop = start;},geometry.start);
    await settle(page);
  }
  const returned_offset = await grid.evaluate(el => el.scrollTop);
  assert.equal(returned_offset,geometry.start);
  return {thumbnail,newly_visible,returned_offset};
}

module.exports = {checkPlacement, probeCaptions, beforeWheel, witnessScroll, probeWheel};
