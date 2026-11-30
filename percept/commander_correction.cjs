'use strict';

const assert = require('node:assert/strict');
const FIELD = 'dialog[open] input.search-input[type=search]';
const TYPO = 'Marwym';
const QUERY = 'Marwyn';
const TARGET = 'Marwyn, the Nurturer';
const GUIDE = 'Try Marwyn';
const MISS = 'No available commander matches “Marwym”.';
const OTHER = {name:'Azami, Lady of Scrolls', free:1, incoming:0, canLead:true, colours:['U'], role:'Card advantage'};

// Both layouts reserve the same two slots. Moving the single text node neither
// resizes the focused field nor shifts the native empty result or its controls.
async function prepare(page, build, discovery) {
  await build.click();
  const dialog = page.locator('dialog[open]');
  await dialog.getByRole('button', {name:'Find commanders',exact:true}).click();
  await dialog.locator('.pcov-pick').filter({hasText:TARGET}).waitFor();
  const field = page.locator(FIELD);
  assert.equal(await field.inputValue(), '');
  const cssPath = '/percept-commander-correction.css';
  await page.route('**' + cssPath, route => route.fulfill({contentType:'text/css',body:`
    .percept-correction-form:not([hidden]) {display:grid;grid-template-columns:minmax(0,1fr) 6.5rem;gap:8px;align-items:center}
    .percept-correction-form .search-input {min-width:0;width:100%;box-sizing:border-box}
    .percept-correction-form button {grid-column:1 / -1;justify-self:start}
    .percept-guide-slot {display:block;min-height:1.5rem;text-align:left}
    .percept-guide-slot[hidden] {display:none}
    .percept-guide-text {display:inline-block;white-space:nowrap}
  `}));
  await page.addStyleTag({url:new URL(cssPath,page.url()).href});
  await field.evaluate((input, {guide, miss}) => {
    const form = input.form;
    const area = form.parentNode.querySelector('.ccand-area');
    const slot = () => Object.assign(document.createElement('span'), {className:'percept-guide-slot'});
    const near = slot(), below = slot();
    form.classList.add('percept-correction-form');
    input.after(near);
    area.after(below);
    const cue = document.createElement('span');
    cue.textContent = guide;
    cue.className = 'percept-guide-text';
    near.id = 'percept-at-field';
    below.id = 'percept-below-results';
    below.append(cue);
    const update = () => {
      const failed = area.textContent.trim() === miss;
      cue.style.visibility = failed ? 'visible' : 'hidden';
      below.hidden = !failed;
    };
    update();
    new MutationObserver(update).observe(area, {childList:true,subtree:true});
    // Browser witnesses remain in this private closure. A policy sees only the projection.
    const inputs = [], clicks = [], selections = [];
    let pointerCount = 0, collecting = false;
    window.perceptCorrectionBegin = () => { collecting = true; };
    input.addEventListener('keydown', event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'a') {
        selections.push({trusted:event.isTrusted, focused:document.activeElement === input,
          key:event.key, ctrl:event.ctrlKey, meta:event.metaKey, value:input.value});
      }
    });
    input.addEventListener('beforeinput', event => inputs.push({
      trusted:event.isTrusted, focused:document.activeElement === input, before:input.value,
      start:input.selectionStart, end:input.selectionEnd, text:event.data, type:event.inputType
    }));
    input.addEventListener('input', event => {
      const last = inputs.at(-1);
      if (event.isTrusted && last && !Object.hasOwn(last,'after')) last.after = input.value;
    });
    document.addEventListener('click', event => {
      if (!collecting || !event.isTrusted || event.detail !== 1) return;
      ++pointerCount;
      const pick = event.target.closest('.pcov-pick');
      if (!pick) return;
      clicks.push({trusted:event.isTrusted, pointer:event.detail === 1, query:input.value,
        candidate:pick.querySelector('strong').firstChild.textContent.trim(), pointer_ordinal:pointerCount,
        x:event.clientX, y:event.clientY});
    }, true);
    window.perceptCorrectionWitness = () => ({inputs, clicks, selections});
  }, {guide:GUIDE,miss:MISS});
  await field.click();
  await page.keyboard.insertText(TYPO);
  await dialog.getByText(MISS,{exact:true}).waitFor();
  await page.evaluate(() => document.fonts.ready);
  const start = await field.evaluate(el => ({
    typo:el.value, focused:document.activeElement === el && el.matches(':focus-visible')
      && getComputedStyle(el).boxShadow !== 'none',
    result_count:document.querySelectorAll('dialog[open] .ccand-area .pcov-pick').length,
    message:document.querySelector('dialog[open] .ccand-area').innerText.trim()
  }));
  start.empty_response = discovery.requests.some(row => row.operation === 'search' && row.query === TYPO && !row.matches.length);
  assert(start.focused && start.empty_response && start.typo === TYPO && start.result_count === 0 && start.message === MISS,
    'The native focused query did not reach its empty result');
  await page.evaluate(() => window.perceptCorrectionBegin());
  return start;
}

async function measure(page, layout, actualLayout, rendering) {
  const measurements = await page.locator(FIELD).evaluate((input, {actualLayout, miss}) => {
    const area = input.form.parentNode.querySelector('.ccand-area');
    const message = [...area.querySelectorAll('*')].find(node => node.firstChild?.nodeType === Node.TEXT_NODE
      && node.textContent.trim() === miss);
    if (!message) throw Error('Expected the empty result message');
    const cue = input.form.parentNode.querySelector('.percept-guide-text');
    const range = document.createRange();
    const rect = ({x,y,width,height}) => ({x,y,width,height});
    const textBox = node => {
      range.selectNodeContents(node);
      return rect(range.getBoundingClientRect());
    };
    const sample = () => ({viewport:{width:innerWidth,height:innerHeight,dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
      labels:{guidance:{font_css_px:parseFloat(getComputedStyle(cue).fontSize)},
        empty_result:{font_css_px:parseFloat(getComputedStyle(message).fontSize)}}});
    const originalField = rect(input.getBoundingClientRect());
    const originalMiss = textBox(message);
    const before = textBox(cue);
    if (actualLayout === 'field-guidance') document.querySelector('#percept-at-field').append(cue);
    const after = textBox(cue), field = rect(input.getBoundingClientRect()), no_match_box = textBox(message);
    const actual = sample(), root = document.documentElement;
    const previous = root.style.fontSize;
    root.style.removeProperty('font-size');
    const baseline = sample();
    root.style.fontSize = previous;
    const hit = box => document.elementFromPoint(box.x + box.width/2, box.y + box.height/2);
    return {before,after,field,no_match_box,original_field:originalField,original_message:originalMiss,
      area:rect(area.getBoundingClientRect()), field_hittable:hit(field) === input,
      text_visible:getComputedStyle(cue).visibility === 'visible' && cue.contains(hit(after)),
      text:cue.innerText,actual,baseline};
  },{actualLayout,miss:MISS});
  const {before,after,field,original_field,no_match_box,original_message,area,baseline,actual,...rest} = measurements;
  const close = (a,b) => Math.abs(a-b)<0.5;
  const sameBox = (a,b) => ['x','y','width','height'].every(k => close(a[k],b[k]));
  const below = before.y >= area.y + area.height - 0.5;
  const beside = after.x >= field.x + field.width && after.x - (field.x + field.width) <= 12
    && after.y < field.y + field.height && after.y + after.height > field.y;
  const placed = layout === 'native' ? sameBox(before,after) && below : beside && below && before.y-after.y > 1;
  const intact = sameBox(original_field,field) && sameBox(original_message,no_match_box) &&
    close(before.width,after.width) && close(before.height,after.height) && rest.field_hittable && rest.text_visible && rest.text === GUIDE;
  const scale = rendering === 'enlarged' ? 1.25 : 1;
  const fonts = Object.keys(actual.labels);
  const scaled = (a,b) => a > 0 && Math.abs(a*scale - b) < 0.05;
  return {rendering:{name:rendering,scale,default:baseline,actual,qualified:scaled(baseline.root_font_css_px,actual.root_font_css_px)
        && fonts.every(key => scaled(baseline.labels[key].font_css_px,actual.labels[key].font_css_px))},
    treatment:{layout,before,after,field,original_field,no_match_box,original_message,area,...rest,qualified:placed && intact,
      reason:!placed && intact && layout === 'field-guidance' && sameBox(before,after) ? 'requested-placement-absent' : null}};
}

async function resultReady(page) {
  await page.locator('dialog[open] .ccand-area > *').first().waitFor({state:'attached',timeout:3000});
}

async function evidence(page, start, requests, before, editorState) {
  const {inputs,clicks,selections} = await page.evaluate(() => window.perceptCorrectionWitness());
  const correction = inputs.find(event => event.trusted && event.focused && event.before === TYPO
    && event.start === 0 && event.end === TYPO.length && event.text === QUERY && event.after === QUERY);
  const repeated = inputs.some(event => event.trusted && event.focused && event.before === TYPO
    && event.start === 0 && event.end === TYPO.length && event.text === TYPO && event.after === TYPO);
  const after = await editorState(page);
  const heading = await page.evaluate(() => document.querySelector('dialog[open] .sheet-head h2')?.textContent ?? null);
  const detail = requests.filter(row => row.operation === 'detail').at(-1)?.candidate ?? null;
  const clicked = clicks.at(-1);
  const initial_no_match = start.typo === TYPO && start.message === MISS && start.result_count === 0 && start.empty_response && start.focused;
  const corrected_query = !!correction && requests.some(row => row.operation === 'search' && row.query === QUERY && row.matches.includes(TARGET));
  const selected_commander = clicked?.trusted === true && clicked.pointer && clicked.query === QUERY &&
    clicked.candidate === TARGET && detail === TARGET && heading === TARGET;
  const unsaved_route = new URL(page.url()).hash === '#/new?kind=commander';
  const editor_unsaved = after.title === before.title && !after.saving
    && JSON.stringify(after.lists) === JSON.stringify(before.lists) && unsaved_route;
  const verified_success = initial_no_match && corrected_query && selected_commander && editor_unsaved;
  return {inputs,clicks,selections,requests,heading,detail,editor:{before,after,unsaved_route},
    evaluation:{initial_no_match,corrected_query,selected_commander,editor_unsaved,repeated_mistype:repeated,verified_success}};
}

async function prove(openEditor, before, editorState, layout, kind) {
  const reset = {milestones:{}};
  const {page,build,discovery} = await openEditor(reset,kind === 'wrong_card' ? OTHER : undefined);
  try {
    assert.deepEqual(await editorState(page),before);
    const start = await prepare(page,build,discovery);
    await measure(page,layout,layout,'default');
    const replace = async text => {
      await page.keyboard.press('ControlOrMeta+a');
      await page.keyboard.insertText(text);
      await resultReady(page);
    };
    if (kind === 'uncorrected') {
      await replace(TYPO);
      await page.getByText(MISS,{exact:true}).waitFor();
    } else {
      await replace(QUERY);
      const candidates = page.locator('dialog[open] .pcov-pick');
      await candidates.filter({hasText:TARGET}).waitFor();
      const name = kind === 'wrong_card' ? OTHER.name : TARGET;
      if (kind === 'wrong_card') await replace('Azami');
      const box = await candidates.filter({hasText:name}).boundingBox();
      assert(box, 'Expected a visible named candidate');
      await page.mouse.click(box.x + box.width/2, box.y + box.height/2);
      await page.getByRole('heading', {name,exact:true}).waitFor();
      await page.getByRole('heading', {name:'Available cards by role',exact:true}).waitFor();
    }
    const record = await evidence(page,start,discovery.requests,before,editorState);
    const v = record.evaluation;
    assert(v.editor_unsaved && v.initial_no_match && v.verified_success === (kind === 'correct'));
    if (kind === 'uncorrected') assert(v.repeated_mistype && !v.corrected_query && !v.selected_commander && !record.clicks.length);
    if (kind === 'wrong_card') assert(v.corrected_query && !v.selected_commander && record.detail === OTHER.name
      && record.heading === OTHER.name && record.clicks.at(-1)?.candidate === OTHER.name);
    return record;
  } finally {
    await page.context().close();
  }
}

async function run(review, {page,build,discovery,before,layout,fixtureLayout,rendering,mode,openEditor,editorState,snapshot,saveStart,policyRun}) {
  assert(['native','field-guidance'].includes(layout) && ['native','field-guidance'].includes(fixtureLayout));
  assert(!before.saving && !before.dialog_open && Object.values(before.lists).every(list => list.length === 0));
  const report = review.report;
  report.mode = 'correct a mistyped Commander query through observed focus and open the intended result';
  report.milestones.empty_editor_verified = true;
  const start = await prepare(page,build,discovery);
  saveStart(review, await snapshot(page,{entry:true}));
  const measured = await measure(page,layout,fixtureLayout,rendering);
  report.treatment = measured.treatment;
  report.rendering = measured.rendering;
  report.correction = {start};
  const hooks = {selectAll:true, allowScroll:true,
    typed:() => resultReady(page),
    clicked:async () => {
      if (await page.locator('.ccand-head').isVisible()) {
        await page.getByRole('heading', {name:'Available cards by role',exact:true}).waitFor();
      }
    },
    evaluate:async () => {
      const record = await evidence(page,start,discovery.requests,before,editorState);
      Object.assign(report.correction,record);
      return record.evaluation;
    }
  };
  report.policy = await policyRun(review,page,mode,hooks);
  await page.context().close();
  report.correction.controls = {};
  for (const kind of ['uncorrected','wrong_card','correct']) {
    report.correction.controls[kind] = await prove(openEditor,before,editorState,fixtureLayout,kind);
  }
  report.milestones.correction_controls_verified = true;
}

module.exports = {run};
