'use strict';

const assert = require('node:assert/strict');

const FIELD = 'dialog[open] input.search-input[type=search]';
const names = {Marwyn:'Marwyn, the Nurturer', Azami:'Azami, Lady of Scrolls'};
const extraLeader = {name:names.Azami, free:1, incoming:0, canLead:true, colours:['U'], role:'Card advantage'};

async function prepare(page, build, layout, first, second) {
  await build.click();
  await page.getByRole('button', {name:'Find commanders', exact:true}).click();
  const field = page.locator(FIELD);
  await page.waitForFunction(() => document.querySelectorAll('dialog[open] .pcov-pick').length === 2);
  await field.fill(first);
  await field.focus();
  await page.waitForFunction(name => {
    const rows = document.querySelectorAll('dialog[open] .pcov-pick strong');
    return rows.length === 1 && rows[0].firstChild.textContent.trim() === name;
  }, names[first]);

  // Interpose only on the two ranking promises in this disposable page. The
  // pinned app still queries the fixture API, draws its real buttons, discards
  // obsolete generations and opens the ordinary detail using its own handlers.
  await field.evaluate((field, {layout, first, second}) => {
    const dialog = field.closest('dialog'), form = field.form;
    const area = dialog.querySelector('.ccand-area'), message = dialog.querySelector('.col-sheet-message');
    const cache = [...area.childNodes];
    const status = 'Ranking commanders…';
    const cue = document.createElement('span');
    cue.textContent = 'Try ' + second;
    cue.id = 'percept-pending-cue';
    form.before(cue);
    const byQuery = new Map(), ranks = new Map(), clicks = [], inputs = [];
    let now = 0;
    const originalApi = api;
    api = async (...args) => {
      const url = new URL(args[0], location.href);
      if (url.pathname !== '/api/commanders/candidates') return originalApi(...args);
      const query = url.searchParams.get('q');
      if (![first, second].includes(query) || byQuery.has(query)) throw Error('Unexpected ranking query: ' + query);
      let release;
      const gate = new Promise(resolve => { release = resolve; });
      const record = {release, ready:false};
      byQuery.set(query, record);
      const response = await originalApi(...args);
      record.matches = response.candidates.map(card => card.name);
      record.ready = true;
      await gate;
      return response;
    };
    const originalRank = rankCandidates;
    rankCandidates = ctx => {
      const query = field.value;
      const finished = originalRank(ctx);
      // Refresh of the original query always retains its own cached rows.
      // For a new query, only the keep-clickable arm retains those buttons.
      if (query === first || layout === 'keep-clickable') area.replaceChildren(...cache);
      ranks.set(query, finished);
      return finished;
    };
    field.addEventListener('input', () => {
      // DeckLab clears the area on input and again when its debounce starts
      // the request. Preserve the original nodes during both stages.
      if (layout === 'keep-clickable') area.replaceChildren(...cache);
      const latest = inputs.at(-1);
      if (latest && latest.after === null) latest.after = field.value;
    });
    field.addEventListener('beforeinput', event => {
      inputs.push({before:field.value, after:null, selected:field.selectionStart === 0 && field.selectionEnd === field.value.length,
        text:event.data, focused:document.activeElement === field, trusted:event.isTrusted});
    });
    const nameOf = el => el.querySelector('strong').firstChild.textContent.trim();
    document.addEventListener('click', event => {
      const button = event.target.closest('.pcov-pick');
      if (button && event.isTrusted && event.detail === 1) clicks.push({
        candidate:nameOf(button), query:field.value, at_ms:now, x:event.clientX, y:event.clientY, trusted:true
      });
    }, true);
    function state() {
      const rows = [...area.querySelectorAll('.pcov-pick')];
      const clickable = rows.filter(row => {
        const r = row.getBoundingClientRect();
        return !row.disabled && row.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
      });
      return {at_ms:now, field:field.value, status:message.innerText.trim(), pending:message.innerText.trim() === status,
        rows:rows.map(nameOf), clickable:clickable.map(nameOf), heading:dialog.querySelector('.sheet-head h2').textContent,
        focused:document.activeElement === field && field.matches(':focus-visible') && getComputedStyle(field).boxShadow !== 'none'};
    }
    window.perceptPending = {state, ready:query => byQuery.get(query)?.ready === true,
      evidence:() => ({clicks, inputs}), time:ms => { now = ms; },
      deliver:async query => {
        const record = byQuery.get(query);
        if (!record?.ready || record.delivered || !ranks.has(query)) throw Error('Ranking response not pending: ' + query);
        record.delivered = true;
        record.release();
        await ranks.get(query);
        const current = state();
        return {query, at_ms:now, matches:record.matches, visible_after:current.rows, heading_after:current.heading};
      }};
    form.requestSubmit();
  }, {layout, first, second});
  await page.waitForFunction(query => window.perceptPending.ready(query), first);
  const start = await page.evaluate(() => {
    const current = window.perceptPending.state();
    const root = document.documentElement;
    const rendering = {viewport:{width:innerWidth, height:innerHeight, dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(root).fontSize),
      labels:{cue:{font_css_px:parseFloat(getComputedStyle(document.querySelector('#percept-pending-cue')).fontSize)}}};
    return {...current, query:current.field, refresh_in_flight:true,
      rendering, root_inline_size:root.style.fontSize};
  });
  assert(start.focused && start.pending && start.query === first);
  assert.deepEqual(start.clickable, [names[first]]);
  return start;
}

async function session({page, build, discovery}, {layout, first, second, schedule, checkpoints}, before, editorState) {
  const start = await prepare(page, build, layout, first, second);
  const captures = [], deliveries = [];
  const times = [[first, schedule.first_ms], [second, schedule.second_ms]].sort((a,b) => a[1]-b[1]);
  let now = 0, corrected = false;
  const state = () => page.evaluate(() => window.perceptPending.state());
  async function advance(to) {
    assert(Number.isSafeInteger(to) && to >= now);
    for (const [query, at] of times) {
      if (at > to || deliveries.some(row => row.query === query)) continue;
      await page.evaluate(ms => window.perceptPending.time(ms), at);
      deliveries.push(await page.evaluate(q => window.perceptPending.deliver(q), query));
    }
    now = to;
    await page.evaluate(ms => window.perceptPending.time(ms), now);
    const capture = await state();
    captures.push(capture);
    return capture;
  }
  async function typed(value) {
    assert.equal(value, second);
    // Wait for DeckLab's native 250 ms input debounce and the local fake API.
    // The response clock starts with both results held for delivery to DeckLab.
    await page.waitForFunction(query => window.perceptPending.ready(query), second);
    corrected = true;
    captures.push(await state());
    await advance(checkpoints[0]);
  }
  async function wait(duration) {
    assert(Number.isSafeInteger(duration) && duration > 0 && duration <= 60000);
    if (!corrected) return;
    await advance(now + duration);
  }
  async function clicked() {
    if (await page.locator('dialog[open] .ccand-head').isVisible()) {
      await page.getByRole('heading', {name:'Available cards by role', exact:true}).waitFor();
    }
  }
  async function record() {
    // Drain any outstanding app responses after the actor stops, keeping this
    // private cleanup/late-response check out of its projected observations.
    const stopped_at_ms = now;
    if (corrected) {
      for (const at of checkpoints) if (at > now) await advance(at);
    }
    const {inputs, clicks} = await page.evaluate(() => window.perceptPending.evidence());
    const detail = discovery.requests.filter(row => row.operation === 'detail').at(-1)?.candidate ?? null;
    const heading = (await state()).heading;
    const opened = detail && detail === heading ? detail : null;
    const after = await editorState(page);
    const unsaved_route = new URL(page.url()).hash === '#/new?kind=commander';
    const editor_intact = before.title === after.title && !after.saving && unsaved_route
      && JSON.stringify(before.lists) === JSON.stringify(after.lists);
    const corrected_query = inputs.some(row => row.trusted && row.focused && row.selected && row.before === first
      && row.text === second && row.after === second)
      && discovery.requests.some(row => row.operation === 'search' && row.query === second
        && row.matches.length === 1 && row.matches[0] === names[second]);
    const selected = clicks.at(-1);
    const correct_selection = opened === names[second] && selected?.candidate === opened && selected.query === second;
    const evaluation = {corrected_query, correct_selection, editor_intact,
      verified_success:corrected_query && correct_selection && editor_intact};
    return {start, inputs, clicks, deliveries, checkpoints:captures, stopped_at_ms, requested_detail:detail, opened, heading,
      editor:{before, after, unsaved_route}, evaluation};
  }
  return {start, typed, wait, clicked, record, advance, state};
}

async function probe(openEditor, options, before, editorState) {
  const editor = await openEditor({milestones:{}}, extraLeader);
  const {page} = editor;
  try {
    assert.deepEqual(await editorState(page), before);
    const run = await session(editor, options, before, editorState);
    await page.keyboard.press('Control+a');
    await page.keyboard.insertText(options.second);
    await run.typed(options.second);
    for (const at of options.checkpoints.slice(1)) await run.advance(at);
    const row = page.locator('dialog[open] .pcov-pick');
    assert.equal(await row.count(), 1);
    const box = await row.boundingBox();
    assert(box);
    await page.mouse.click(box.x + box.width/2, box.y + box.height/2);
    await run.clicked();
    return await run.record();
  } finally {
    await page.context().close();
  }
}

async function run(review, {page, build, discovery, before, layout, fixtureLayout, mode,
                            openEditor, editorState, snapshot, saveStart, policyRun}) {
  const report = review.report;
  const second = process.env.PERCEPT_PENDING_TARGET;
  assert(Object.hasOwn(names, second));
  const first = second === 'Marwyn' ? 'Azami' : 'Marwyn';
  const schedule = JSON.parse(process.env.PERCEPT_PENDING_SCHEDULE);
  const checkpoints = JSON.parse(process.env.PERCEPT_PENDING_CHECKPOINTS);
  assert.deepEqual(checkpoints, [1,100,200]);
  assert([1,200].includes(schedule.first_ms) && [1,100].includes(schedule.second_ms));
  assert(['keep-clickable','clear'].includes(fixtureLayout) && !before.saving && !before.dialog_open
    && Object.values(before.lists).every(list => !list.length));
  const options = {layout:fixtureLayout, first, second, schedule, checkpoints};
  const active = await session({page,build,discovery}, options, before, editorState);
  saveStart(review, await snapshot(page, {entry:true}));
  report.mode = 'observe and replace the focused query while the original search refresh is outstanding';
  report.milestones.empty_editor_verified = true;
  const pending = report.pending = {first_query:first, second_query:second, target:names[second], source:names[first], schedule};
  try {
    report.policy = await policyRun(review, page, mode, {selectAll:true, allowScroll:true,
      typed:active.typed, pendingWait:active.wait, clicked:active.clicked,
      evaluate:async () => {
        pending.trial = await active.record();
        return pending.trial.evaluation;
      }});
  } finally {
    await page.context().close();
  }
  const proof = pending.proof = await probe(openEditor, options, before, editorState);
  const expectedPending = layout === 'keep-clickable' ? [names[first]] : [];
  const correctState = row => JSON.stringify(row.rows) === JSON.stringify(expectedPending)
    && JSON.stringify(row.clickable) === JSON.stringify(expectedPending) && row.pending;
  const proofTimes = proof.checkpoints.map(row => row.at_ms);
  const proofOk = JSON.stringify(proofTimes) === JSON.stringify([0,...checkpoints])
    && proof.checkpoints.every(row => row.at_ms < schedule.second_ms ? correctState(row)
      : !row.pending && row.rows.length === 1 && row.rows[0] === names[second] && row.clickable[0] === names[second]);
  const expectedOrder = schedule.first_ms <= schedule.second_ms ? [first,second] : [second,first];
  assert.deepEqual(proof.deliveries.map(row => row.query), expectedOrder);
  for (const row of proof.deliveries) {
    assert.equal(row.at_ms, row.query === first ? schedule.first_ms : schedule.second_ms);
    assert.deepEqual(row.matches, [names[row.query]]);
    if (row.query === first && row.at_ms > schedule.second_ms) assert.deepEqual(row.visible_after, [names[second]]);
  }
  report.treatment = {layout, qualified:proofOk && proof.evaluation.verified_success, candidate_during_pending:expectedPending};
  const actual = active.start.rendering, baseline = proof.start.rendering;
  report.rendering = {name:'default', scale:1, default:baseline, actual,
    qualified:actual.root_font_css_px > 0 && actual.labels.cue.font_css_px > 0 && active.start.root_inline_size === ''
      && JSON.stringify(actual) === JSON.stringify(baseline)};
}

module.exports = {run, extraLeader};
