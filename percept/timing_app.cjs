'use strict';

const assert = require('node:assert/strict');
const {startClock} = require('./timing_clock.cjs');

// The original button, its layout and the production restoration handler stay in use.
// Visibility preserves its space when the timed affordance expires.
async function installLifetime(page, config) {
  const {variant, expiry_ms, look_ms, pointer_ms} = config;
  assert(['timed', 'persistent'].includes(variant));
  assert([expiry_ms, look_ms, pointer_ms].every(Number.isSafeInteger));
  assert(0 < expiry_ms && 0 <= look_ms && look_ms <= pointer_ms);
  const clock = await startClock(page);
  const probe = await page.evaluateHandle(({origin, variant, expiry_ms}) => {
    const button = document.querySelector('#lb-restore');
    const now = () => Date.now() - origin;
    const state = () => {
      const {x, y, width, height} = button.getBoundingClientRect();
      const visible = button.checkVisibility({opacityProperty:true, visibilityProperty:true});
      const hit = visible && button.contains(document.elementFromPoint(x + width/2, y + height/2));
      return {at_ms:now(), visible, actionable:hit && !button.disabled,
        bounds:{x, y, width, height}, label:button.textContent.trim()};
    };
    const style = button.style;
    const properties = ['visibility', 'transition-property'];
    const inline = () => properties.map(name => [name, style.getPropertyValue(name), style.getPropertyPriority(name)]);
    const original = inline();
    // The app transitions visibility. Make the scheduled change instantaneous
    // in both arms so the expiration event and the painted/hit-tested state agree.
    style.setProperty('transition-property', 'none', 'important');
    const events = [{kind:'appeared', ...state()}];
    const timer = variant === 'timed' ? setTimeout(() => {
      style.setProperty('visibility', 'hidden', 'important');
      events.push({kind:'expired', ...state()});
    }, expiry_ms) : null;
    const received = event => {
      if (!button.contains(event.target)) return;
      events.push({kind:'input', ...state(), x:event.clientX, y:event.clientY, trusted:event.isTrusted});
      clearTimeout(timer);
    };
    document.addEventListener('click', received, true);
    return {
      state, events,
      remove() {
        clearTimeout(timer);
        document.removeEventListener('click', received, true);
        for (const [name, value, priority] of original) {
          if (value) style.setProperty(name, value, priority);
          else style.removeProperty(name);
          // Resolve visibility before restoring the app's normal transitions.
          // The clock stays at its final dispatch time during teardown.
          if (name === 'visibility') getComputedStyle(button).visibility;
        }
        const restored = inline();
        return {original, restored, control:state(), matched:JSON.stringify(original) === JSON.stringify(restored)};
      },
    };
  }, {origin:clock.origin, variant, expiry_ms});
  const phases = [];
  async function dispatch(operation, at) {
    await clock.advanceTo(at);
    phases.push({operation, ...await probe.evaluate(p => p.state())});
  }
  return {
    observe:() => dispatch('observation', look_ms),
    pointer:() => dispatch('pointer', pointer_ms),
    // The app changes the lightbox after its async server write. Browser time
    // is frozen, so wait for that DOM mutation without relying on animation frames.
    async waitForRestore() {
      await page.evaluate(() => new Promise(resolve => {
        function changed() { return !els.lightbox.open || !lbList[lbIndex]?.binned_at; }
        if (changed()) return resolve();
        const observer = new MutationObserver(() => {
          if (changed()) { observer.disconnect(); resolve(); }
        });
        observer.observe(els.lightbox, {attributes:true, childList:true, subtree:true});
      }));
    },
    async finish() {
      const measured = await probe.evaluate(p => {
        const final = p.state();
        const cleanup = p.remove();
        return {events:p.events, final, cleanup, removed:cleanup.matched};
      });
      await probe.dispose();
      return {config, phases, ...measured};
    },
  };
}

module.exports = {installLifetime};
