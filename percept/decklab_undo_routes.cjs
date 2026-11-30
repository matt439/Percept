'use strict';
const assert = require('node:assert/strict');

// References to the real buttons and trusted events remain in the browser worker.
// The broker continues to send only its usual scene through the projector.
class UndoRoutes {
  constructor(layout, inert) {
    this.secondary = layout === 'native-plus-raised';
    this.inert = inert;
    this.pointerIndex = 0;
    this.activation = null;
    this.boxes = null;
    this.controls = null;
  }

  async place(page) {
    this.controls = await page.evaluateHandle(({add, inert}) => {
      const native = editor.dom.barParts.undo;
      if (native.disabled || !native.isConnected) throw Error('Expected enabled native Undo');
      const rect = button => {
        const {x,y,width,height} = button.getBoundingClientRect();
        return {x,y,width,height};
      };
      const before = rect(native);
      let secondary = null;
      if (add) {
        secondary = native.cloneNode(true);
        secondary.removeAttribute('data-focus');
        secondary.removeAttribute('onclick');
        secondary.classList.remove('bar-undo');
        Object.assign(secondary.style, {position:'fixed', left:before.x+'px', top:(before.y-300)+'px',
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
        before, boxes,
        takeEvent() {
          const event = received;
          received = null;
          return event;
        },
        dispose() {
          document.removeEventListener('click', observe, true);
          secondary?.remove();
          return !secondary?.isConnected;
        },
      };
    }, {add:this.secondary, inert:this.inert});
    const measured = await this.controls.evaluate(c => ({before:c.before, boxes:c.boxes}));
    this.boxes = measured.boxes;
    return {before:measured.before, after:this.boxes.secondary || this.boxes.native};
  }

  async clicked(point, restored) {
    this.pointerIndex++;
    if (!this.controls) return null;
    const event = await this.controls.evaluate(c => c.takeEvent());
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

async function proveRoutes({layout, actualLayout, inert, before, openProof, openPreview, editorState, trial}) {
  const dual = layout === 'native-plus-raised';
  const probes = {};
  let firstPlacement = null, boxes = null;
  for (const route of actualLayout === 'native-plus-raised' ? ['native','secondary'] : ['native']) {
    // Each probe starts at a pristine editor and applies the same draft itself.
    const proof = await openProof();
    const routes = new UndoRoutes(actualLayout, inert);
    try {
      const prefix = 'route-proof-'+route+'-';
      const preview = await openPreview(proof, prefix+'preview');
      const apply = preview.controls.filter(control => !control.disabled && control.label === 'Use this draft');
      assert.equal(apply.length, 1);
      const button = apply[0].bounds;
      await proof.page.mouse.click(button.x+button.width/2, button.y+button.height/2);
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
      probes[route] = {box, point, recipient, trusted:recipient !== null, restored, controls_retired:retired};
    } finally {
      try {
        const removed = await routes.dispose();
        if (probes[route]) probes[route].control_removed = removed;
      } finally {
        await proof.page.context().close();
      }
    }
  }
  const {before:original, after} = firstPlacement;
  const policyBoxesMatch = !trial.boxes || (Object.keys(trial.boxes).length === Object.keys(boxes).length
    && Object.entries(boxes).every(([name, b]) => sameBox(trial.boxes[name], b)));
  const geometry = sameBox(original, boxes.native)
    && (dual ? sameBox(original, boxes.secondary, -300) : !boxes.secondary);
  const restored = Object.entries(probes).every(([name, proof]) =>
    proof.recipient === name && proof.restored && proof.controls_retired && proof.control_removed);
  const qualified = Boolean(policyBoxesMatch && geometry && restored);
  return {
    treatment:{layout, before:original, after, route_probes:probes, qualified, restored,
      reason:qualified ? null : dual && !boxes.secondary ? 'requested-placement-absent'
        : !restored ? 'route-recovery-failed' : 'unexpected-placement'},
    recovery_routes:{boxes:trial.boxes || boxes, activation:trial.activation},
  };
}

module.exports = {UndoRoutes, proveRoutes};
