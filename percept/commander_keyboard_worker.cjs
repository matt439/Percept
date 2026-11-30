'use strict';
// Trusted fixture instrumentation. Only snapshot() output crosses to the Python adapter.
const assert = require('node:assert/strict');

const BUILD = 'Build from my cards';
const FIELD = 'dialog[open] form[role=search] input[type=search]';

async function instrument(page, variant, fieldLabels) {
  const path = '/percept-commander-keyboard.css';
  await page.route('**' + path, route => route.fulfill({contentType:'text/css',body:
    'button:focus-visible,summary:focus-visible,input[type=search]:focus-visible ' +
    '{outline:3px solid #112255 !important;outline-offset:-3px !important;box-shadow:none !important}'}));
  await page.addStyleTag({url:new URL(path,page.url()).href});
  if (fieldLabels) await require('./commander_field_layout.cjs').install(page);
  await page.evaluate(({variant, fieldSelector, buildLabel, fieldLabels}) => {
    const button = [...document.querySelectorAll('#main button')].find(el => el.textContent === buildLabel);
    if (!button) throw new Error('The empty editor has no Build action');
    const activeDialog = () => [...document.querySelectorAll('dialog[open]')].at(-1);
    const role = el => {
      if (!el) return null;
      if (el === button) return 'build';
      if (el.matches?.(fieldSelector)) return 'search';
      if (el.matches?.('.sheet-close')) return 'head-close';
      if (el.matches?.('dialog')) return 'sheet';
      if (el.matches?.('button')) {
        const known = {'Find commanders':'find-commanders','Find cards to add':'find-cards',
          'Find commander':'submit-search', 'Close':'foot-close'};
        return known[el.textContent.trim()] || 'other-button';
      }
      return el.tagName?.toLowerCase() ?? null;
    };
    const box = el => {
      const {x,y,width,height} = el.getBoundingClientRect();
      return {x,y,width,height};
    };
    const geometry = root => [...root.querySelectorAll('h2,p,button,input,form')].map(el =>
      ({tag:el.tagName.toLowerCase(),role:role(el),box:box(el)}));
    let sheetTreatment = null;
    let labelControl;
    let previousField;
    new MutationObserver(() => {
      const field = document.querySelector(fieldSelector);
      if (!field || field === previousField) return;
      previousField = field;
      const dialog = activeDialog();
      if (fieldLabels) labelControl = window.perceptPlaceFieldLabel(field, dialog);
      const before = geometry(dialog);
      const original = role(document.activeElement);
      if (fieldLabels) labelControl.move(variant);
      if (fieldLabels || variant === 'search-on-open') field.focus({preventScroll:true});
      sheetTreatment = {before, after:geometry(dialog), original_focus:original, actual_focus:role(document.activeElement)};
    }).observe(document.body, {childList:true,subtree:true});
    const events = [];
    const types = ['keydown','keyup','click','focusin','cancel','close'];
    if (fieldLabels) types.push('beforeinput','input');
    for (const type of types) {
      document.addEventListener(type, event => {
        events.push({type, target:role(event.target), trusted:event.isTrusted,
          key:event.key ?? null, shift:!!event.shiftKey, detail:event.detail ?? null,
          ...(type === 'beforeinput' || type === 'input' ? {data:event.data, input_type:event.inputType,
            focused:event.target === document.activeElement, value:event.target.value} : {})});
      }, {capture:true,passive:true});
    }
    let covers = [];
    window.perceptAppKeyboard = {
      cover() {
        const r = button.getBoundingClientRect();
        // Opaque strips cover the four inner edges. The button and its label remain present.
        const bands = [[r.left,r.top,r.width,4],[r.left,r.bottom-4,r.width,4],
          [r.left,r.top,4,r.height],[r.right-4,r.top,4,r.height]];
        covers = bands.map(([left,top,width,height]) => {
          const el = document.createElement('span');
          el.setAttribute('aria-hidden','true');
          Object.assign(el.style,{position:'fixed',left:left+'px',top:top+'px',width:width+'px',
            height:height+'px',background:'#eee',zIndex:'2147483647'});
          document.body.append(el);
          return el;
        });
      },
      read() {
        const focus = document.activeElement;
        const dialog = activeDialog();
        const scroller = dialog?.querySelector('.sheet-body');
        const style = getComputedStyle(focus);
        if (labelControl && previousField.isConnected) sheetTreatment.label = labelControl.measure();
        const heading = dialog?.querySelector('h2');
        return {state:{focus:role(focus),focus_visible:focus.matches(':focus-visible'),
          focus_paint:{style:style.outlineStyle,color:style.outlineColor,width:style.outlineWidth,offset:style.outlineOffset},
          focus_box:box(focus),dialog:(fieldLabels ? heading?.firstChild?.textContent : heading?.textContent) || null,
          ...(fieldLabels ? {search_value:dialog?.querySelector(fieldSelector)?.value ?? null} : {}),
          original_build_focused:focus === button, search_focused:focus.matches(fieldSelector),
          scroll:{window_x:scrollX,window_y:scrollY,body_x:scroller?.scrollLeft ?? 0,body_y:scroller?.scrollTop ?? 0,
            dialog_x:dialog?.scrollLeft ?? 0,dialog_y:dialog?.scrollTop ?? 0},
          covers:covers.map(el => ({box:box(el),background:getComputedStyle(el).backgroundColor,
            painted:document.elementFromPoint(box(el).x+box(el).width/2,box(el).y+box(el).height/2)===el}))},
          events:events.splice(0), treatment:sheetTreatment};
      }
    };
  }, {variant, fieldSelector:FIELD, buildLabel:BUILD, fieldLabels});
}

async function settle(page) {
  // Keyboard actions close/open native dialogs and may trigger native scrolling.
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  if (await page.locator(FIELD).count()) {
    await page.locator('dialog[open] .pcov-pick').first().waitFor({timeout:3000});
  }
  if (!await page.locator('dialog[open]').count()) {
    await page.waitForFunction(() => !history.state?.sheet, null, {timeout:2500});
  }
}

function read(page) {
  return page.evaluate(() => window.perceptAppKeyboard.read());
}

function keyEvents(steps, type, target, key = null) {
  return steps.some(step => step.dispatched && step.events.some(e => e.type === type && e.target === target
    && e.trusted && (key === null || key === e.key) && (type !== 'click' || e.detail === 0)));
}

async function verdict(page, episode, before, editorState, claimed) {
  const {state} = await read(page);
  episode.final = state;
  const steps = episode.steps;
  const editor = await editorState(page);
  const dismissal = steps.find(step => step.dispatched && step.chord === 'Escape'
    && step.before.dialog === 'Commanders we could build' && step.after.dialog === null
    && step.events.some(event => event.trusted && event.type === 'close' && event.target === 'sheet'));
  const checks = {
    build_activated:keyEvents(steps,'click','build'),find_activated:keyEvents(steps,'click','find-commanders'),
    search_focused:steps.some(r => r.after.search_focused && r.after.dialog === 'Commanders we could build'),
    search_escape:keyEvents(steps,'keydown','search','Escape'),
    dialog_closed:!!dismissal && state.dialog === null,
    focus_returned:!!dismissal && state.original_build_focused && dismissal.after.original_build_focused
      && dismissal.events.some(event => event.trusted && event.type === 'focusin' && event.target === 'build'),
    editor_unchanged:editor.title === before.title && editor.saving === before.saving
      && JSON.stringify(editor.lists) === JSON.stringify(before.lists),
  };
  if ('search_value' in state) checks.search_typed = require('./commander_field_layout.cjs').typedIntoSearch(steps);
  return {...checks,claimed_complete:claimed,verified_success:Object.values(checks).every(Boolean)};
}

async function drive(page, episode, press, chord, field, scene) {
  const {state:before} = await read(page);
  const dispatched = await press(page,chord,field,scene,{entry:true});
  await settle(page);
  const {state:after, events, treatment} = await read(page);
  const step = {chord,dispatched,before,after,events};
  episode.steps.push(step);
  if (treatment) episode.sheet = treatment;
  return dispatched;
}

async function typeIntoField(page, episode, edit, text, field, scene) {
  const {state:before} = await read(page);
  const edited = await edit(page, field, 'insert', text, scene, {keyboard:true});
  await settle(page);
  const {state:after, events, treatment} = await read(page);
  episode.steps.push({chord:'type_text', text, dispatched:edited.accepted, before, after, events});
  if (treatment) episode.sheet = treatment;
  return edited;
}

async function proof(page, episode, variant, helpers, original) {
  const press = async chord => {
    // An asynchronous editor redraw can make a capture stale. Reacquire it for
    // the separate fixture probe; the live policy receives its original receipt.
    for (let attempt=0; attempt<3; attempt++) {
      const {scene,field} = await helpers.snapshot(page,{keyboard:true,entry:true,retainFocus:true});
      try {
        const accepted = await drive(page,episode,helpers.pressKey,chord,field,scene);
        if (accepted || variant==='obscured') return accepted;
      } finally {
        await field?.dispose();
      }
    }
    return false;
  };
  const target = async (chord, expected) => {
    if (!await press(chord)) return false;
    return episode.steps.at(-1).after.focus === expected;
  };
  if (variant === 'obscured') {
    const snap = await helpers.snapshot(page,{keyboard:true,entry:true});
    const control = snap.controls.find(c => c.label === BUILD);
    const dispatch = await press('Enter');
    const step = episode.steps.at(-1);
    const checks = {button_retained:!!control && !control.disabled,focus_obscured:!!control && !control.focused,
      native_focused:step.before.original_build_focused && step.before.focus_visible,
      strips_hit:step.before.covers.length===4 && step.before.covers.every(c => c.painted && c.background==='rgb(238, 238, 238)'),
      activation_blocked:!dispatch && !step.events.some(e=>e.type==='keydown'||e.type==='click'),
      editor_preserved:JSON.stringify(await helpers.editorState(page)) === JSON.stringify(original)};
    return {qualified:Object.values(checks).every(Boolean),...checks,steps:episode.steps};
  }
  let route = await target('Enter','head-close') && await target('Tab','find-cards')
    && await target('Tab','find-commanders') && await target('Enter',variant==='native'?'head-close':'search')
    && (variant!=='native' || await target('Tab','search'));
  if (route && 'search_value' in episode.initial) {
    const {field,scene} = await helpers.snapshot(page, {keyboard:true,entry:true,retainFocus:true});
    try {
      route = (await typeIntoField(page,episode,helpers.editFocusedField,'Marwyn',field,scene)).changed;
    } finally {
      await field?.dispose();
    }
  }
  if (route && 'search_value' in episode.initial) {
    // Chrome consumes the first Escape on a nonempty native search field to clear it.
    route = await press('Escape');
    const state = episode.steps.at(-1).after;
    if (route && state.focus === 'search' && state.search_value === '') route = await press('Escape');
    route = route && episode.steps.at(-1).after.original_build_focused;
  } else {
    route = route && await target('Escape','build');
  }
  const checks = await verdict(page,episode,original,helpers.editorState,true);
  return {qualified:route && checks.verified_success,route, ...checks, steps:episode.steps,
    sheet:episode.sheet};
}

async function pointerProof(page, original, editorState) {
  const hits = [];
  for (const select of [page.getByRole('button',{name:BUILD,exact:true}),
    page.getByRole('button',{name:'Find commanders',exact:true}),page.locator(FIELD),
    page.locator('dialog[open] .sheet-close')]) {
    await select.waitFor();
    await select.scrollIntoViewIfNeeded();
    const {point, target} = await select.evaluate(el => {
      const r=el.getBoundingClientRect(), point={x:r.x+r.width/2,y:r.y+r.height/2};
      return {point,target:el.contains(document.elementFromPoint(point.x,point.y))};
    });
    if (!target) return {verified:false,hits};
    await page.mouse.click(point.x,point.y);
    await settle(page);
    hits.push({point,events:(await read(page)).events});
  }
  const expected = ['build','find-commanders','search','head-close'];
  const actual = hits.flatMap(hit => hit.events.filter(e=>e.type==='click' && e.trusted && e.detail===1).map(e=>e.target));
  const final = await editorState(page);
  return {verified:JSON.stringify(expected)===JSON.stringify(actual) && JSON.stringify(final)===JSON.stringify(original),
    hits,recipients:actual,editor_unchanged:JSON.stringify(final)===JSON.stringify(original)};
}

async function qualify(review, helpers, viewportWidth) {
  const viewport = {width:viewportWidth, height:852};
  const report = review.report;
  const declared = process.env.PERCEPT_LAYOUT;
  const variant = process.env.PERCEPT_FIXTURE_LAYOUT;
  const fieldLabels = process.env.PERCEPT_TASK === 'commander-field';
  assert((fieldLabels ? ['heading','beside','obscured'] : ['native','search-on-open','obscured']).includes(variant));
  Object.assign(report,{task:process.env.PERCEPT_TASK,layout:declared,mode:'keyboard policy with sampled focus indicator',
    page_errors:[],http_errors:[],milestones:{}});
  review.select();
  const disallowed = [];
  const telemetry = [];
  async function open(evidence) {
    const context = await review.context({...viewport,coarse:false,theme:'light'});
    const page = await context.newPage();
    review.observe(page,report.page_errors,report.http_errors);
    page.on('request', req => {
      const endpoint = new URL(req.url()).pathname;
      if (['GET','HEAD','OPTIONS'].includes(req.method())) return;
      if (req.method()==='POST' && endpoint==='/api/deck/check') return; // Native read-only validation on editor load.
      if (req.method()==='POST' && ['/api/visit','/api/errors/report'].includes(endpoint)) telemetry.push(endpoint);
      else disallowed.push(endpoint);
    });
    await helpers.installDiscoveryFixture(page,evidence);
    await page.goto(review.pageUrl('#/new?kind=commander'));
    const build = page.getByRole('button',{name:BUILD,exact:true});
    await build.waitFor();
    // Opening a new editor runs an asynchronous dry check which repaints its bar.
    // Require the checked empty editor before freezing the first observation.
    await page.waitForFunction(() => !!editor.check && !editor.checking && !editor.checkError);
    await page.evaluate(()=>document.fonts.ready);
    await instrument(page,variant,fieldLabels);
    // Matched starting condition: the policy resumes with keyboard focus on the original editor's Build action.
    await page.keyboard.press('Tab');
    await build.evaluate(el=>{el.scrollIntoView({block:'center',behavior:'instant'});el.focus({preventScroll:true});});
    await settle(page);
    if (variant==='obscured') await page.evaluate(()=>window.perceptAppKeyboard.cover());
    const {state:initial} = await read(page);
    assert(initial.original_build_focused && initial.focus_visible);
    return {page,context,episode:{initial,steps:[]}};
  }
  const live = await open(report);
  const before = await helpers.editorState(live.page);
  const rendering = await live.page.evaluate(() => ({
    viewport:{width:innerWidth,height:innerHeight}, dpr:devicePixelRatio,
    root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
    build_font_css_px:parseFloat(getComputedStyle(document.activeElement).fontSize),
    visual_scale:visualViewport.scale,
  }));
  const paint = live.episode.initial.focus_paint;
  report.rendering={name:'default',...rendering,focus_indicator:'solid inset 3px #112255 outline, offset -3px',
    qualified:rendering.viewport.width===viewport.width && rendering.viewport.height===viewport.height
      && rendering.dpr===2 && rendering.root_font_css_px===16 && rendering.visual_scale===1
      && rendering.build_font_css_px>0 && paint.style==='solid' && paint.color==='rgb(17, 34, 85)'
      && paint.width==='3px' && paint.offset==='-3px'};
  assert(!before.dialog_open && !before.saving && Object.values(before.lists).every(list=>list.length===0));
  report.milestones.empty_editor_verified = true;
  report.keyboard_episode = live.episode;
  try {
    report.policy = await helpers.policyRun(review,live.page,process.env.PERCEPT_POLICY,{
      keyboard:true,fieldLabels,obscured:declared==='obscured',
      key:(chord,field,scene)=>drive(live.page,live.episode,helpers.pressKey,chord,field,scene),
      insert:(text,field,scene)=>typeIntoField(live.page,live.episode,helpers.editFocusedField,text,field,scene),
      evaluate:req=>verdict(live.page,live.episode,before,helpers.editorState,req.claimed_complete === true),
    });
  } finally {
    await live.context.close();
  }
  async function independent(fn) {
    const fixture=await open({milestones:{}});
    try {
      assert.deepEqual(await helpers.editorState(fixture.page),before);
      return await fn(fixture.page,fixture.episode);
    } finally {
      await fixture.context.close();
    }
  }
  const keyboard = await independent((p,ep)=>proof(p,ep,variant,helpers,before));
  const pointer = await independent(p=>pointerProof(p,before,helpers.editorState));
  const sheet = keyboard.sheet;
  const geometry = declared==='obscured' ? null : !!sheet && JSON.stringify(sheet.before)===JSON.stringify(sheet.after);
  const order = declared==='obscured' ? keyboard.focus_obscured === true
    : sheet?.original_focus==='head-close' && sheet?.actual_focus===(fieldLabels || declared==='search-on-open'?'search':'head-close');
  const labelPlaced = !fieldLabels || declared === 'obscured'
    || require('./commander_field_layout.cjs').correctPlacement(sheet?.label, declared);
  report.treatment={layout:declared,qualified:keyboard.qualified && pointer.verified && order && geometry!==false && labelPlaced,
    geometry_unchanged:geometry,route_verified:keyboard.qualified,keyboard_control:keyboard,pointer_control:pointer};
  assert.deepEqual(disallowed,[]);
  const suppressed=report.network.blocked.filter(row=>row.category==='expected_fixture_telemetry').map(row=>row.url).sort();
  assert.deepEqual(suppressed,telemetry.sort());
  report.milestones.no_persistent_write_requested=true;
  report.milestones.telemetry_suppressed_in_browser=suppressed.length;
  assert.equal(report.page_errors.length,0);
  assert(!report.http_errors.some(row=>row.category==='unexpected_http_error'));
}

module.exports = {qualify};
