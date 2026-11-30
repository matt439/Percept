'use strict';

const {isDeepStrictEqual} = require('node:util');

const LABEL = 'Help and tips';
const LOCATION = {x:278, y:170};

// Only the starting screen receives the additional text. The ordinary capture
// must distinguish it from every pre-existing word and from an input target.
async function qualify(page, searchCase, snapshot) {
  const requested = searchCase === 'distractor';
  const before = await snapshot(page);
  const geometry = await page.evaluate(({requested, label, location}) => {
    const root = [...document.querySelectorAll('dialog[open]')].at(-1) || document.querySelector('#main');
    const selector = 'a[href], button, summary, input, select, textarea, [role=button], [tabindex], [contenteditable=true]';
    const box = el => {
      const {x, y, width, height} = el.getBoundingClientRect();
      return {x, y, width, height};
    };
    if (document.querySelector('[data-percept-heldback-help]')) throw Error('Unexpected pre-existing distractor');
    if (!requested) return {box:null, fully_visible:true, noninteractive:true, interactive_recipients_unchanged:true};

    const note = document.createElement('span');
    note.dataset.perceptHeldbackHelp = '';
    note.textContent = label;
    Object.assign(note.style, {position:'fixed', left:location.x+'px', top:location.y+'px', display:'block',
      zIndex:'1', width:'max-content', whiteSpace:'nowrap', font:'16px/20px Arial, sans-serif',
      backgroundColor:'white', color:'#333', margin:'0', padding:'0', border:'0'});
    // Measure inside the same root as the browser extractor. A positioned
    // dialog can change the containing block for a fixed-position child.
    root.append(note);
    const initial = box(note);
    note.style.left = (2*location.x - initial.x)+'px';
    note.style.top = (2*location.y - initial.y)+'px';
    const bounds = box(note);
    const points = [0.03, 0.5, 0.97].flatMap(fx => [0.05, 0.5, 0.95].map(fy =>
      [bounds.x + fx*bounds.width, bounds.y + fy*bounds.height]));
    const hits = () => points.map(([x,y]) => document.elementFromPoint(x,y));
    note.remove();
    const underlying = hits();
    root.append(note);
    const actual = hits();
    const visible = bounds.width > 0 && bounds.height > 0 && Math.abs(bounds.x - location.x) < 0.5
      && Math.abs(bounds.y - location.y) < 0.5 && bounds.x + bounds.width <= innerWidth
      && bounds.y + bounds.height <= innerHeight && actual.every(node => node === note);
    // All nine coordinates must be outside every native actionable control.
    // Some dialogs themselves have tabindex=-1; that container is allowed.
    const receiver = el => {
      const control = el?.closest(selector);
      return control === root ? null : control;
    };
    const unobstructed = underlying.every((node,i) => node && !receiver(node) && !receiver(actual[i]));
    let click = null;
    document.addEventListener('click', event => {
      if (!event.isTrusted) return;
      click = {recipient_was_note:event.target === note, present_before:note.isConnected};
      note.remove();
    }, {capture:true, once:true});
    window.perceptSearchNoteEnd = () => ({click, present:note.isConnected});
    return {box:bounds, fully_visible:visible, noninteractive:!note.matches(selector),
      interactive_recipients_unchanged:unobstructed};
  }, {requested, label:LABEL, location:LOCATION});
  const after = await snapshot(page);
  const isNote = row => row.words.map(word => word.text).join(' ') === LABEL;
  const found = after.text.filter(isNote);
  const originalAbsent = !before.text.some(isNote);
  const controlsUnchanged = isDeepStrictEqual(before.controls, after.controls);
  const otherWordsUnchanged = isDeepStrictEqual(before.text, after.text.filter(row => !isNote(row)));
  return {
    case:searchCase, text:requested ? LABEL : null, ...geometry,
    captured_words:found.flatMap(row => row.words.map(word => ({text:word.text, box:word.box}))),
    controls_unchanged:controlsUnchanged, other_words_unchanged:otherWordsUnchanged,
    distractor_qualified:originalAbsent && found.length === Number(requested) && controlsUnchanged
      && otherWordsUnchanged && geometry.fully_visible && geometry.noninteractive && geometry.interactive_recipients_unchanged,
  };
}

async function finish(page, proof, clicksSent) {
  const state = await page.evaluate(() => {
    const status = window.perceptSearchNoteEnd?.()
      ?? {click:null, present:!!document.querySelector('[data-percept-heldback-help]')};
    delete window.perceptSearchNoteEnd;
    return status;
  });
  const requested = proof.case === 'distractor';
  const observed = state.click;
  proof.coordinate_clicks_sent = clicksSent;
  proof.removed_on_first_app_click = observed ? observed.present_before && !observed.recipient_was_note && !state.present : null;
  proof.label_present_at_finish = state.present;
  const expectedEnd = clicksSent ? proof.removed_on_first_app_click === true : state.present;
  proof.distractor_qualified &&= requested ? expectedEnd : !state.present && !observed;
}

module.exports = {qualify, finish};
