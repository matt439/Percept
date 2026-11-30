'use strict';
// Private browser fixture. The policy receives only the Episode projection of scene.
const {serveScenes} = require('./benchmark_worker.cjs');
const {snapshot, pressKey} = require('./decklab_worker.cjs');

const markup = `<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Temporary editor</title>
<style>
  * { box-sizing:border-box; }
  body { margin:0; font:16px/1.25 Arial,sans-serif; }
  #editor { position:absolute; top:120px; width:100%; text-align:center; }
  #scroller { position:absolute; left:120px; top:280px; width:160px; height:92px;
    overflow:auto; overscroll-behavior:contain; border:1px solid #666; }
  #recovery, button { width:100px; height:32px; margin:0; font:inherit; text-align:center; }
  #recovery { margin:8px auto 0; line-height:32px; background:#eee; }
  #panel { position:relative; height:440px; }
  #panel button { position:absolute; left:50%; transform:translateX(-50%); }
  #review { top:8px; }
  #detour { bottom:12px; }
  button:focus-visible, summary:focus-visible { outline:3px solid #125; outline-offset:-3px; }
  dialog { padding:6px 12px; border:1px solid #666; }
  dialog button, dialog output { display:block; margin:4px auto; text-align:center; }
  dialog::backdrop { background:#ddd; }
</style>
<main id="main">
  <output id="editor">original</output>
  <div id="scroller" tabindex="-1">
    <details id="disclosure">
      <summary id="recovery">Recovery</summary>
      <div id="panel">
        <button id="detour" type="button" tabindex="-1">Details</button>
        <button id="review" type="button">Review</button>
      </div>
    </details>
  </div>
  <dialog id="dialog">
    <button id="undo" type="button" autofocus>Undo</button>
    <button id="close" type="button">Close</button>
    <output id="value">temporary</output>
  </dialog>
</main></html>`;

async function setUp(page, variant) {
  await page.setContent(markup);
  await page.evaluate(variant => {
    const el = id => document.getElementById(id);
    const detour = el('detour');
    let restoredFromDetour = false;
    if (variant !== 'original') detour.tabIndex = 0;
    if (variant === 'restored') {
      restoredFromDetour = detour.tabIndex === 0;
      detour.tabIndex = -1;
    }
    const dialog = el('dialog');
    const editor = el('editor');
    const savedValue = editor.value;
    editor.value = 'temporary';
    let undoCount = 0;
    el('review').addEventListener('click', () => {
      el('value').value = editor.value;
      dialog.showModal();
    });
    el('undo').addEventListener('click', () => {
      editor.value = savedValue;
      el('value').value = editor.value;
      undoCount++;
    });
    el('close').addEventListener('click', () => dialog.close());

    const events = [];
    for (const type of ['keydown', 'keyup', 'click', 'wheel', 'focusin', 'focusout', 'cancel', 'close']) {
      document.addEventListener(type, event => {
        events.push({type, target:event.target.id || null, trusted:event.isTrusted,
          key:event.key ?? null, shift:!!event.shiftKey, x:event.clientX ?? null, y:event.clientY ?? null});
      }, {capture:true, passive:true});
    }
    // Private measurement reads layout and native focus independently of the extractor.
    window.readNavigationState = () => {
      const ids = ['scroller', 'recovery', 'review', 'detour', 'undo', 'close'];
      const boxes = {}, visible = {};
      const scroller = el('scroller');
      const scrollBox = scroller.getBoundingClientRect();
      for (const id of ids) {
        const node = el(id);
        const b = node.getBoundingClientRect();
        boxes[id] = {x:b.x, y:b.y, width:b.width, height:b.height};
        let inside = b.width > 0 && b.height > 0 && b.left >= 0 && b.right <= innerWidth
          && b.top >= 0 && b.bottom <= innerHeight;
        if (id !== 'scroller' && scroller.contains(node)) {
          const x = scrollBox.left + scroller.clientLeft, y = scrollBox.top + scroller.clientTop;
          inside &&= b.left >= x && b.top >= y && b.right <= x + scroller.clientWidth
            && b.bottom <= y + scroller.clientHeight;
        }
        visible[id] = inside && node.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2));
      }
      const focused = document.activeElement;
      const style = getComputedStyle(focused);
      return {
        state:{viewport:{width:innerWidth, height:innerHeight}, focus:focused.id || null,
          focus_style:{focus_visible:focused.matches(':focus-visible'), outline_style:style.outlineStyle,
            outline_width:style.outlineWidth}, expanded:el('disclosure').open, dialog_open:dialog.open,
          edit_value:editor.value, original_value:savedValue, undo_count:undoCount, scroll_top:scroller.scrollTop,
          scroll_max:scroller.scrollHeight - scroller.clientHeight, detour_tab_index:detour.tabIndex,
          restored_from_detour:restoredFromDetour, boxes, visible},
        events:events.splice(0),
      };
    };
  }, variant);
}

let context, page, field, scene;

async function finish() {
  try {
    await field?.dispose();
  } finally {
    field = null;
    scene = null;
    page = null;
    await context?.close();
    context = null;
  }
  return {closed:true};
}

async function handle(browser, operation, fields) {
  let dispatched = false;
  if (operation === 'start') {
    if (context) throw new Error('Finish the previous fixture first');
    if (!['original', 'detour', 'restored'].includes(fields.variant)) throw new Error('Unknown navigation variant');
    context = await browser.newContext({viewport:{width:400,height:640}, deviceScaleFactor:1,
      offline:true, serviceWorkers:'block'});
    page = await context.newPage();
    await setUp(page, fields.variant);
  } else if (operation === 'finish') {
    return finish();
  } else {
    if (!page) throw new Error('Start the fixture first');
    if (operation === 'key') {
      dispatched = await pressKey(page, fields.chord, field, scene);
    } else if (operation === 'click') {
      await page.mouse.click(fields.x, fields.y);
      dispatched = true;
    } else if (operation === 'wheel') {
      await page.mouse.move(fields.x, fields.y);
      await page.mouse.wheel(0, fields.dy);
      dispatched = true;
    } else {
      throw new Error('Unknown navigation operation');
    }
    // Wait for native wheel scrolling and dialog close events before measuring.
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  }
  await field?.dispose();
  ({scene, field} = await snapshot(page, {keyboard:true, retainFocus:true}));
  const {state, events} = await page.evaluate(() => window.readNavigationState());
  return {browser_version:browser.version(), scene, state, events, dispatched};
}

serveScenes(handle);
