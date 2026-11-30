'use strict';
const assert = require('node:assert/strict');

// References to the real buttons and trusted events remain in the browser worker.
// The broker continues to send only its usual scene through the projector.
class UndoRoutes {
  constructor(layout, inert) {
    assert(['native', 'native-plus-raised', 'native-plus-heading', 'native-plus-row'].includes(layout));
    this.layout = layout;
    this.inert = inert;
    this.pointerIndex = 0;
    this.activation = null;
    this.boxes = null;
    this.controls = null;
  }

  async place(page) {
    this.controls = await page.evaluateHandle(({layout, inert}) => {
      const native = editor.dom.barParts.undo;
      if (native.disabled || !native.isConnected) throw Error('Expected enabled native Undo');
      const rect = button => {
        const {x,y,width,height} = button.getBoundingClientRect();
        return {x,y,width,height};
      };
      const before = rect(native);
      let secondary = null;
      let anchor = null, restoreAnchor = () => {};
      if (layout !== 'native') {
        let x = before.x, y = before.y - 300;
        if (layout === 'native-plus-heading' || layout === 'native-plus-row') {
          const gap = 8;
          const kind = layout === 'native-plus-heading' ? 'heading' : 'row';
          let container, label;
          if (kind === 'heading') {
            container = editor.dom.page.querySelector('.edit-head');
            label = container?.querySelector('h1');
            if (label?.innerText.trim() !== 'New deck') throw Error('Expected the new editor heading');
          } else {
            const commander = editor.lists.Commander[0];
            container = [...editor.dom.page.querySelectorAll('.edit-row[data-uid]')]
              .find(row => row.dataset.uid === String(commander?.uid));
            label = container?.querySelector('.edit-card');
            if (commander?.name !== 'Marwyn, the Nurturer'
                || label?.querySelector('.nm-text')?.textContent.trim() !== commander.name) {
              throw Error('Expected the changed Marwyn card row');
            }
          }
          const oldStyle = label.getAttribute('style');
          restoreAnchor = () => {
            if (oldStyle === null) label.removeAttribute('style');
            else label.setAttribute('style', oldStyle);
          };
          if (kind === 'heading') {
            Object.assign(label.style, {width:'fit-content', minHeight:before.height+'px',
              display:'flex', alignItems:'center'});
          } else {
            // Reserve an actual slot after the card control, as on the single-Undo row layout.
            label.style.marginRight = (before.width + gap)+'px';
          }
          const box = rect(label);
          x = box.x + box.width + gap;
          y = box.y + (box.height - before.height) / 2;
          const right = x + before.width, bottom = y + before.height;
          const bounds = rect(container);
          const intersects = r => r.width > 0 && r.height > 0 && r.left < right && r.right > x
            && r.top < bottom && r.bottom > y;
          const controls = container.querySelectorAll('button, input, a[href], select, textarea, summary');
          const occupied = [...controls].some(control => intersects(control.getBoundingClientRect()));
          const words = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
          const range = document.createRange();
          let coveredText = false;
          while (words.nextNode() && !coveredText) {
            if (!words.currentNode.textContent.trim()) continue;
            range.selectNodeContents(words.currentNode);
            coveredText = [...range.getClientRects()].some(intersects);
          }
          const uncovered = [2, before.width / 2, before.width - 2].every(dx =>
            [2, before.height / 2, before.height - 2].every(dy =>
              container.contains(document.elementFromPoint(x+dx, y+dy))));
          const unobstructed = uncovered && !occupied && !coveredText
            && x >= bounds.x - 1 && y >= bounds.y - 1
            && right <= bounds.x + bounds.width + 1 && bottom <= bounds.y + bounds.height + 1;
          if (!unobstructed) throw Error('No clear Undo slot beside '+kind+': '+JSON.stringify({
            x, y, right, bottom, bounds, occupied, coveredText, uncovered}));
          anchor = {kind, box, container:bounds, gap, unobstructed};
        }
        secondary = native.cloneNode(true);
        secondary.removeAttribute('data-focus');
        secondary.removeAttribute('onclick');
        secondary.classList.remove('bar-undo');
        Object.assign(secondary.style, {position:'fixed', left:x+'px', top:y+'px',
          width:before.width+'px', height:before.height+'px', margin:'0', zIndex:'3'});
        // Use DeckLab's ordinary guarded Undo on the same draft and editor instance.
        if (!inert) secondary.addEventListener('click', () => native.click());
        native.after(secondary);
      }
      const buttons = secondary ? {native, secondary} : {native};
      const boxes = {};
      for (const [name, button] of Object.entries(buttons)) {
        const box = rect(button);
        if (button.innerText.trim() !== 'Undo' || box.width <= 0 || box.height <= 0
            || box.x < 0 || box.y < 0 || box.x + box.width > innerWidth || box.y + box.height > innerHeight
            || !button.contains(document.elementFromPoint(box.x+box.width/2, box.y+box.height/2))) {
          throw Error('Undo route is not fully visible and actionable: '+name);
        }
        boxes[name] = box;
      }
      let received = null;
      function observe(event) {
        if (!event.isTrusted) return; // The secondary handler's delegated native click is excluded.
        const match = Object.entries(buttons).find(([, button]) => button.contains(event.target));
        received = match ? {route:match[0], x:event.clientX, y:event.clientY} : null;
      }
      document.addEventListener('click', observe, true);
      return {
        before, boxes, anchor,
        takeEvent(restored) {
          const event = received;
          received = null;
          if (restored) restoreAnchor();
          return event;
        },
        dispose() {
          document.removeEventListener('click', observe, true);
          secondary?.remove();
          restoreAnchor();
          return !secondary?.isConnected;
        },
      };
    }, {layout:this.layout, inert:this.inert});
    const measured = await this.controls.evaluate(c => ({before:c.before, boxes:c.boxes, anchor:c.anchor}));
    this.boxes = measured.boxes;
    this.anchor = measured.anchor;
    return {before:measured.before, after:this.boxes.secondary || this.boxes.native,
      ...(this.anchor && {anchor:this.anchor})};
  }

  async clicked(point, restored) {
    this.pointerIndex++;
    if (!this.controls) return null;
    const event = await this.controls.evaluate((c, done) => c.takeEvent(done), restored);
    if (!event) return null;
    // Chromium click client coordinates can be rounded to an integer CSS pixel.
    assert(Math.abs(event.x-point.x) < 1 && Math.abs(event.y-point.y) < 1);
    if (restored) this.activation = {route:event.route, pointer_index:this.pointerIndex, ...point};
    return event.route;
  }

  async dispose() {
    if (!this.controls) return true;
    try {
      return await this.controls.evaluate(c => c.dispose());
    } finally {
      await this.controls.dispose();
    }
  }
}

function sameBox(left, right, dy = 0) {
  return left && right && ['x','y','width','height'].every(key =>
    Math.abs(right[key] - left[key] - (key === 'y' ? dy : 0)) < 1);
}

function matchesLayout(layout, original, boxes, anchor) {
  if (!sameBox(original, boxes.native)) return false;
  if (layout === 'native') return !boxes.secondary && !anchor;
  if (layout === 'native-plus-raised') return sameBox(original, boxes.secondary, -300) && !anchor;
  if (!anchor || !anchor.unobstructed || anchor.gap !== 8 || layout !== 'native-plus-'+anchor.kind) return false;
  const {box} = anchor;
  return sameBox({x:box.x + box.width + anchor.gap, y:box.y + (box.height - original.height) / 2,
    width:original.width, height:original.height}, boxes.secondary);
}

async function proveRoutes({layout, actualLayout, inert, before, openProof, openPreview, editorState, trial,
                            applyText = 'Use this draft', observeApply = false}) {
  const probes = {};
  let firstPlacement = null, boxes = null;
  for (const route of actualLayout === 'native' ? ['native'] : ['native','secondary']) {
    // Each probe starts at a pristine editor and applies the same draft itself.
    const proof = await openProof();
    const routes = new UndoRoutes(actualLayout, inert);
    try {
      const prefix = 'route-proof-'+route+'-';
      const preview = await openPreview(proof, prefix+'preview');
      const apply = preview.controls.filter(control => !control.disabled && control.label === applyText);
      assert.equal(apply.length, 1);
      const button = apply[0].bounds;
      const applyPoint = {x:button.x + button.width / 2, y:button.y + button.height / 2};
      await proof.page.mouse.click(applyPoint.x, applyPoint.y);
      const applyLabel = observeApply ? await proof.readApplyLabel() : null;
      if (applyLabel) {
        const event = applyLabel.activation;
        assert(event && event.pointer_index === 1 && event.recipient === 'draft-apply' && event.label === applyText);
        assert(Math.abs(event.x - applyPoint.x) < 1 && Math.abs(event.y - applyPoint.y) < 1);
        assert.deepEqual(applyLabel.bounds, button);
      }
      await proof.page.waitForFunction(() => editor.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
        && editor.lists.Deck?.[0]?.name === 'Llanowar Elves' && !document.querySelector('dialog[open]'));
      const measured = await routes.place(proof.page);
      if (!firstPlacement) {
        firstPlacement = measured;
        boxes = routes.boxes;
      }
      assert.deepEqual(measured, firstPlacement);
      assert.deepEqual(routes.boxes, boxes);
      const applied = await proof.capture(prefix+'applied');
      const box = boxes[route];
      assert(applied.controls.some(c => c.label === 'Undo' && !c.disabled && sameBox(c.bounds, box)));
      const point = {x:box.x+box.width/2, y:box.y+box.height/2};
      await proof.page.mouse.click(point.x, point.y);
      const restored = JSON.stringify(await editorState(proof.page)) === JSON.stringify(before);
      const recipient = await routes.clicked(point, restored);
      const final = await proof.capture(prefix+'after-click');
      const retired = !final.controls.some(c => c.label === 'Undo' && !c.disabled);
      probes[route] = {box, point, recipient, trusted:recipient !== null, restored, controls_retired:retired,
        ...(applyLabel && {apply_label:applyLabel})};
    } finally {
      try {
        const removed = await routes.dispose();
        if (probes[route]) probes[route].control_removed = removed;
      } finally {
        await proof.page.context().close();
      }
    }
  }
  const {before:original, after, anchor} = firstPlacement;
  const policyBoxesMatch = !trial.boxes || (Object.keys(trial.boxes).length === Object.keys(boxes).length
    && Object.entries(boxes).every(([name, b]) => sameBox(trial.boxes[name], b))
    && JSON.stringify(trial.anchor ?? null) === JSON.stringify(anchor ?? null));
  const geometry = matchesLayout(layout, original, boxes, anchor);
  const restored = Object.entries(probes).every(([name, proof]) =>
    proof.recipient === name && proof.restored && proof.controls_retired && proof.control_removed);
  const qualified = Boolean(policyBoxesMatch && geometry && restored);
  return {
    treatment:{layout, ...firstPlacement, route_probes:probes, qualified, restored,
      reason:qualified ? null : layout !== 'native' && !boxes.secondary ? 'requested-placement-absent'
        : !restored ? 'route-recovery-failed' : 'unexpected-placement'},
    recovery_routes:{boxes:trial.boxes || boxes, activation:trial.activation},
  };
}

module.exports = {UndoRoutes, proveRoutes};
