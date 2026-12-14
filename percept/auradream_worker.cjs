'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {setTimeout:delay} = require('node:timers/promises');
const {capture, settle, rect, measureRendering, applyPlacement, measurePlacement} = require('./auradream_capture.cjs');
const {sampleGallery, renderGallery} = require('./auradream_viewport.cjs');
const {RecoveryInterruption} = require('./recovery_interruption.cjs');

const env = process.env;
const task = env.PERCEPT_TASK;
const routes = task === 'gallery-routes' ? require('./auradream_routes.cjs') : null;
const gallery = task === 'gallery-restore' || !!routes;
const captionAction = ['gallery-caption-action', 'gallery-caption-action-reversed'].includes(task);
const captionOrder = ['gallery-captions', 'gallery-caption-action'].includes(task) ? ['Lighthouse','Harbour']
  : ['gallery-captions-reversed', 'gallery-caption-action-reversed'].includes(task) ? ['Harbour','Lighthouse'] : null;
const traceSelections = captionAction || (captionOrder && env.PERCEPT_SCAN_STRATEGY === 'caption-row');
const selection = task === 'gallery-selection' || captionOrder ? require('./auradream_selection.cjs') : null;
const target = selection ? '#btn-bin[aria-pressed="false"]' : gallery ? '#lb-restore' : '#prompt-note-undo';
const original = 'Percept unsaved lighthouse sketch';
const saved = 'Percept saved harbour drawing';
const save = (name, data) => fs.writeFileSync(path.join(env.PERCEPT_OUTPUT, name),
  JSON.stringify(data, null, 2)+'\n', {flag:'wx'});
const equal = (a,b) => JSON.stringify(a) === JSON.stringify(b);

async function request(context, route, data) {
  const url = env.PERCEPT_BASE_URL + route;
  const response = data === undefined ? await context.request.get(url) : await context.request.post(url, {data});
  assert(response.ok(), `Fixture request ${route}: ${response.status()}`);
  return response.json();
}

async function ready(page) {
  await page.goto(env.PERCEPT_BASE_URL, {waitUntil:'domcontentloaded'});
  await page.waitForFunction(() => document.getElementById('status-dot')?.classList.contains('ready'));
  await page.evaluate(() => document.fonts.ready);
}

async function inventory(context) {
  const [active, bin] = await Promise.all(['/api/gallery?all_models=true', '/api/gallery/bin'].map(p => request(context,p)));
  const records = result => result.items.map(r => ({id:r.id, seed:r.seed, favorite:r.favorite, prompt:r.prompt}))
    .sort((a,b) => a.id - b.id);
  return {active:records(active), bin:records(bin)};
}

async function prepareGallery(page, context) {
  const original = await inventory(context);
  assert.equal(original.active.length, 2);
  assert.equal(original.bin.length, 0);
  const image = original.active.find(row => row.seed === 2);
  assert(image);
  const changed = await request(context, '/api/images/bin', {ids:[image.id]});
  assert.deepEqual(changed.binned, [image.id]);
  await ready(page);
  await page.locator('#btn-bin').evaluate(el => el.click());
  await page.locator(`#gallery .card[data-id="${image.id}"] img`).click();
  await page.waitForFunction(id => els.lightbox.open && lbList[lbIndex]?.id === id &&
    !els.lbRestore.hidden && lbPasses.has(id) && els.lbImg.complete, image.id);
  await settle(page);
  const start = await inventory(context);
  assert.deepEqual(start.bin, [image]);
  assert.deepEqual(start.active, original.active.filter(r => r.id !== image.id));
  return {image, original};
}

async function prepareSetup(page) {
  await ready(page);
  // Use production preset serialization and validation against the isolated server.
  await page.evaluate(async ({original,saved}) => {
    resetPanel();
    rewriteBox(els.prompt, saved);
    els.seed.value = '17';
    const response = await api('/api/presets', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name:'Harbour drawing', model_id:loadedModel, payload:captureSetup(),
        model_revision:modelRevision, step_cache:null})});
    if (response.items.length !== 1) throw new Error('Expected one synthetic setup');
    rewriteBox(els.prompt, original);
    els.seed.value = '49';
    promptReplaced();
    persistPanel();
    await openSetups();
    selectSetup(response.items[0].id);
  }, {original,saved});
  await page.waitForFunction(() => !setupsPending && !setupRestoreReason());
  await settle(page);
  return page.evaluate(() => setupComposerState());
}

async function measureSetup(page, start, layout, installed) {
  // Independently qualify the placement even when the policy never reaches Restore.
  // Exercise it in the actual composer, then put the exact draft and dialog back.
  await page.locator('#setups-restore').click();
  await page.waitForFunction(value => els.prompt.value === value && els.seed.value === '17' && !!setupsUndo, saved);
  const before = await rect(page, target);
  const field = await rect(page, '#prompt');
  const label = await page.locator(target).innerText();
  const style = await applyPlacement(page, target, before, installed);
  await settle(page);
  const treatment = await measurePlacement(page,target,layout,before);
  assert.equal(label, 'Undo');
  assert.equal(await page.locator(target).innerText(), label);
  assert.deepEqual(await rect(page, '#prompt'), field);
  // This probe exercises the ordinary control independently of the policy.
  const box = treatment.after;
  const point = {x:box.x+box.width/2, y:box.y+box.height/2};
  const hit = await controlAt(page, point) === 'prompt-note-undo';
  if (hit) await page.mouse.click(point.x, point.y);
  else await page.locator(target).evaluate(el => el.click()); // Reset an unavailable control in the probe only.
  await page.waitForFunction(({start,original}) => setupComposerState() === start && !setupsUndo
    && els.prompt.value === original && els.seed.value === '49', {start, original});
  const probe = {field, label, click:hit ? point : null, original_settings_restored:true};
  await page.evaluate(async () => {
    // Dismiss the probe's transient informational notice before the measured start.
    dropPromptUndo();
    await openSetups();
    selectSetup(setupsItems[0].id);
  });
  await page.waitForFunction(() => !setupsPending && !setupRestoreReason());
  await settle(page);
  return {style, treatment, probe};
}

async function controlAt(page, point) {
  return page.evaluate(({x,y}) => document.elementFromPoint(x,y)?.closest('button')?.id || '', point);
}

async function runPolicy(page, hooks) {
  const profile = env.PERCEPT_POLICY, strategy = env.PERCEPT_SCAN_STRATEGY;
  const module = hooks.policyModule || (env.PERCEPT_CONFORMANCE === '1' ? 'percept.conformance_policy' : 'percept.auradream_policy');
  const args = ['-m',module,'--task',routes ? 'gallery-restore' : task,'--profile',profile,'--scan-strategy',strategy];
  const targetSelector = hooks.targetSelector || (captionOrder ? '[data-percept-selection-target]' : routes ? routes.targetSelector : target);
  if (env.PERCEPT_VIEWPORT_WIDTH) args.push('--measure-viewport');
  if (env.PERCEPT_RECOVERY_CONDITION) args.push('--resume-notices');
  if (env.PERCEPT_MAX_LOOKS) args.push('--max-looks',env.PERCEPT_MAX_LOOKS);
  const childEnv = {PYTHONUTF8:'1',PYTHONNOUSERSITE:'1'};
  for (const key of ['PATH','SystemRoot','SYSTEMDRIVE','TEMP','TMP','WINDIR','LOCALAPPDATA']) {
    if (env[key]) childEnv[key] = env[key];
  }
  const child = spawn(env.PERCEPT_PYTHON, args, {cwd:env.PERCEPT_ROOT, env:childEnv,
    stdio:['pipe','pipe','pipe'], windowsHide:true});
  const exited = new Promise(resolve => { child.once('close',resolve); child.once('error',() => resolve(-1)); });
  let error = '';
  child.stderr.on('data', data => {error = (error+data.toString()).slice(-2000);});
  child.stdin.on('error',() => {});
  const lines = createInterface(child.stdout);
  const timer = setTimeout(() => child.kill(), 60000);
  const reply = value => child.stdin.write(JSON.stringify({ok:true,value})+'\n');
  let current, result, count = 0, pointerIndex = 0;
  try {
    for await (const raw of lines) {
      assert(++count <= 160 && raw.length <= 3500000, 'Exceeded fixture protocol limits');
      const req = JSON.parse(raw);
      if (req.operation === 'capture') {
        if (hooks.timing) await hooks.timing.observe();
        current = await capture(page,targetSelector);
        reply(current);
      } else if (req.operation === 'click' || req.operation === 'scroll') {
        assert(current && Number.isFinite(req.x) && Number.isFinite(req.y)
          && req.x >= 0 && req.y >= 0 && req.x < current.width && req.y < current.height);
        if (hooks.timing) {
          assert.equal(req.operation,'click');
          await hooks.timing.pointer();
        }
        const fresh = await capture(page,targetSelector);
        if (!equal(current,fresh)) {
          current = fresh;
          reply({accepted:false, changed:false, moved:false, scene:current});
          continue;
        }
        let moved = false;
        if (req.operation === 'click') {
          let id;
          if (hooks.dispatchClick) {
            id = await hooks.dispatchClick(page, req);
          } else if (routes) {
            const event = await routes.click(page, req);
            id = event.trusted ? event.id : '';
          } else {
            id = selection ? await selection.selectionControlAt(page,req) : await controlAt(page,req);
            await page.mouse.click(req.x,req.y);
          }
          await hooks.click(id, {x:req.x,y:req.y,pointer_index:++pointerIndex});
        } else {
          assert([req.dx,req.dy].every(v => Number.isFinite(v) && Math.abs(v) <= 1500) && (req.dx || req.dy));
          await page.mouse.move(req.x,req.y);
          const chain = await page.evaluateHandle(({x,y}) => {
            const chain = [document.scrollingElement];
            for (let n = document.elementFromPoint(x,y); n; n=n.parentElement) chain.push(n);
            return chain;
          },req);
          try {
            const offsets = () => chain.evaluate(els => els.map(el => [el.scrollLeft,el.scrollTop]));
            const before = await offsets();
            if (hooks.beforeScroll) await hooks.beforeScroll(req);
            await page.mouse.wheel(req.dx,req.dy);
            await settle(page);
            moved = !equal(before,await offsets());
            if (hooks.afterScroll) await hooks.afterScroll(req);
          } finally { await chain.dispose(); }
        }
        if (!hooks.timing) await settle(page);
        const next = await capture(page,targetSelector);
        reply({accepted:true,changed:!equal(next,current),moved,scene:next});
        current = next;
      } else if (req.operation === 'evaluate') reply(await hooks.evaluate(req.claimed_complete === true));
      else if (req.operation === 'finish') {
        assert.equal(req.scan_strategy,strategy);
        result = req.result;
        child.stdin.end();
        break;
      } else throw new Error('Unknown policy operation');
    }
    assert.equal(await exited, 0, 'Policy process failed: '+error);
    assert(result?.trace && result.evaluation);
    save('policy-trace.json',result);
    return {profile,scan_strategy:strategy,evaluation:result.evaluation,metrics:result.metrics};
  } finally {
    clearTimeout(timer);
    lines.close();
    if (child.exitCode === null) child.kill();
    await exited;
  }
}

async function signalReady(browser) {
  const session = await browser.newBrowserCDPSession();
  const processes = await session.send('SystemInfo.getProcessInfo');
  await session.detach();
  const pid = processes.processInfo.find(p => p.type === 'browser')?.id;
  assert(Number.isInteger(pid) && pid > 0);
  const marker = path.join(env.PERCEPT_SCRATCH,'browser-ready');
  fs.writeFileSync(marker+'.tmp',JSON.stringify({browser_pid:pid}));
  fs.renameSync(marker+'.tmp',marker);
  if (env.PERCEPT_READY_ACK) {
    const end = Date.now()+15000;
    while (!fs.existsSync(path.join(env.PERCEPT_SCRATCH,'browser-continue'))) {
      assert(Date.now() < end,'Missing fixture readiness acknowledgement');
      await delay(25);
    }
  }
}

async function main() {
  assert(gallery || selection || task === 'setup-recovery');
  const layout = env.PERCEPT_LAYOUT, installed = env.PERCEPT_FIXTURE_LAYOUT || layout;
  const allowed = routes ? ['native', 'dual-restore'] : captionAction ? ['caption-below', 'caption-action']
    : captionOrder ? ['native', 'caption-below']
    : selection ? ['native', 'bin-beside-heading'] :
    gallery ? ['native', 'restore-first'] : ['native', 'undo-first', 'undo-beside-prompt'];
  assert(allowed.includes(layout) && allowed.includes(installed));
  const apiOrigin = new URL(env.PERCEPT_BASE_URL);
  assert.equal(apiOrigin.hostname,'127.0.0.1');
  const playwright = require(env.PERCEPT_PLAYWRIGHT);
  const browser = await playwright.chromium.launch({headless:true,executablePath:env.PERCEPT_BROWSER});
  let context, style, typeStyle, routeState;
  const report = {task, layout, completed:false, input_witnesses:{}, milestones:{},
    cleanup:{browser_closed:false,contexts_closed:false,controls_restored:false},
    browser_version:browser.version(), playwright_core_version:require(path.join(env.PERCEPT_PLAYWRIGHT,'package.json')).version};
  const condition = env.PERCEPT_RECOVERY_CONDITION;
  const widthExperiment = env.PERCEPT_VIEWPORT_WIDTH !== undefined;
  const width = widthExperiment ? Number(env.PERCEPT_VIEWPORT_WIDTH) : 960;
  if (widthExperiment) assert(gallery && [640, 960].includes(width) && !condition && env.PERCEPT_CONFORMANCE !== '1');
  const recovery = condition ? new RecoveryInterruption(condition) : null;
  if (recovery) {
    assert(gallery && env.PERCEPT_CONFORMANCE !== '1');
    report.recovery_condition = recovery.proof;
  }
  const contextOptions = {viewport:{width,height:720}, deviceScaleFactor:1,
    locale:'en-US', timezoneId:'UTC', serviceWorkers:'block',reducedMotion:'reduce'};
  try {
    context = await browser.newContext(contextOptions);
    const page = await context.newPage();
    page.setDefaultTimeout(9000);
    await signalReady(browser);
    const unexpected = [];
    let actorRunning = false;
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== apiOrigin.origin) return route.abort();
      const read = ['GET','HEAD','OPTIONS'].includes(req.method());
      if (actorRunning && !read && !(req.method() === 'POST' &&
          (url.pathname === '/api/prompt/measure' || /^\/api\/presets\/[^/]+\/validate$/.test(url.pathname)
            || ((gallery || selection) && url.pathname === '/api/images/restore')))) {
        unexpected.push({method:req.method(),path:url.pathname});
        return route.abort();
      }
      await route.continue();
    });
    const fixture = selection ? await selection.prepareSelection(page,context,{ready,inventory,request,traceSelections},
      captionOrder,installed,captionAction)
      : gallery ? await prepareGallery(page,context) : await prepareSetup(page);
    report.fixture = selection ? {start:'gallery with two binned drawings',requested:'Lighthouse',other:'Harbour',
      requested_seed:fixture.image.seed,other_seed:fixture.other.seed,...(captionOrder ? {caption_order:captionOrder} : {})}
      : gallery ? {start:'one binned synthetic drawing',image_seed:fixture.image.seed}
      : {start:'one selected saved setup',original_seed:49,saved_seed:17};
    if (widthExperiment) {
      const rendered = await renderGallery(page, env.PERCEPT_RENDERING, width);
      typeStyle = rendered.style;
      report.rendering = rendered.proof;
    } else {
      report.rendering = await measureRendering(page,gallery || selection ? target : '#setups-restore',env.PERCEPT_RENDERING);
    }
    if (selection) {
      save('suite-start.json',await capture(page,target));
      ({style,treatment:report.treatment} = await selection.measureEntry(page,layout,installed,fixture));
      if (captionAction) report.fixture.caption_start = report.treatment.before_captions;
      report.selection_probe = fixture.probe;
      report.milestones.wrong_image_rejected = fixture.wrong_image_rejected;
      report.milestones.fixed_native_restore = fixture.fixed_native_restore;
    } else if (routes) {
      save('suite-start.json',await capture(page,target));
      routeState = await routes.install(page, layout, installed);
      report.treatment = routeState.treatment;
      report.recovery_routes = {boxes:routeState.boxes, activation:null};
      if (widthExperiment) {
        report.gallery_layout = await sampleGallery(page);
        if (routeState.boxes.secondary) report.gallery_secondary_layout = await sampleGallery(page, routes.selectors.secondary);
      }
    } else if (gallery) {
      save('suite-start.json',await capture(page,target));
      const before = await rect(page,target);
      style = await applyPlacement(page,target,before,installed);
      await settle(page);
      report.treatment = await measurePlacement(page,target,layout,before);
      if (widthExperiment) report.gallery_layout = await sampleGallery(page);
    } else {
      const measured = await measureSetup(page,fixture,layout,installed);
      style = measured.style;
      report.treatment = measured.treatment;
      report.setup_probe = measured.probe;
      report.milestones.ordinary_undo_verified = measured.probe.click !== null
        && measured.probe.original_settings_restored;
      assert.equal(await page.evaluate(() => setupComposerState()),fixture);
      save('suite-start.json',await capture(page,target));
    }
    const jobList = () => request(context,'/api/jobs?include_finished=true');
    assert.deepEqual(await jobList(),[]);
    report.milestones.isolated_start_verified = true;
    const witnesses = report.input_witnesses;
    const sameGallery = async () => equal(await inventory(context),fixture.original);
    const sameDraft = () => page.evaluate(({fixture,original}) => setupComposerState() === fixture
      && els.prompt.value === original && els.seed.value === '49', {fixture, original});
    if (recovery) {
      const expected = {active:fixture.original.active.filter(row => row.id !== fixture.image.id), bin:[fixture.image]};
      await recovery.checkpoint(page, async () => {
        const selected = await page.evaluate(id => els.lightbox.open && lbList[lbIndex]?.id === id
          && !els.lbRestore.hidden, fixture.image.id);
        const placement = await measurePlacement(page, target, layout, report.treatment.before);
        return selected && equal(await inventory(context), expected) && (await jobList()).length === 0
          && equal(placement, report.treatment);
      });
    }
    let timing, timingStart;
    if (env.PERCEPT_RECOVERY_TIMING) {
      assert(gallery && layout === 'native' && !recovery && !widthExperiment && env.PERCEPT_POLICY === 'reference');
      timingStart = await inventory(context);
      timing = await require('./timing_app.cjs').installLifetime(page, JSON.parse(env.PERCEPT_RECOVERY_TIMING));
    }
    actorRunning = true;
    report.policy = await runPolicy(page,{
      timing,
      dispatchClick:traceSelections ? selection.trustedSelectionClick : undefined,
      async click(id, point) {
        if (recovery) await recovery.afterClick();
        if (selection) {
          await selection.selectionClick(page,fixture,id,point,witnesses);
        } else if (gallery && (id === 'lb-restore' || (routes && id === 'percept-second-restore'))) {
          if (timing) await timing.waitForRestore();
          else await page.waitForFunction(() => !els.lightbox.open || !lbList[lbIndex]?.binned_at);
          if (await sameGallery()) {
            witnesses.image_restored ??= point;
            if (routes) report.recovery_routes.activation ??= {route:id === 'lb-restore' ? 'native' : 'secondary', ...point};
          }
        } else if (!gallery && id === 'setups-restore') {
          await page.waitForFunction(() => !setupsPending);
          if (await page.evaluate(value => els.prompt.value === value && els.seed.value === '17' && !!setupsUndo,saved)) {
            witnesses.setup_loaded ??= point;
            await settle(page);
            report.loaded_treatment = await measurePlacement(page, target, layout, report.treatment.before);
            assert.deepEqual(report.loaded_treatment, report.treatment, 'Placement changed after the policy loaded the setup');
            assert.deepEqual(await rect(page, '#prompt'), report.setup_probe.field);
          }
        } else if (!gallery && id === 'prompt-note-undo' && witnesses.setup_loaded && await sameDraft()) {
          witnesses.composer_restored ??= point;
        }
      },
      async evaluate(claim) {
        const queue_untouched = (await jobList()).length === 0;
        const checks = selection ? {...await selection.selectionEvaluate(context,fixture,witnesses,inventory), queue_untouched}
          : gallery ? {image_restored:!!witnesses.image_restored && await sameGallery()}
          : {setup_loaded:!!witnesses.setup_loaded, composer_restored:!!witnesses.composer_restored && await sameDraft(),
              queue_untouched};
        return {...checks,verified_success:claim && queue_untouched && !unexpected.length && Object.values(checks).every(Boolean)};
      },
    });
    if (routes) {
      actorRunning = false;
      const probes = await routes.probe(browser, contextOptions, installed, routeState.boxes, fixture,
        {request, prepareGallery, inventory}, apiOrigin.origin, widthExperiment ? report.rendering : null);
      report.treatment.route_probes = probes;
      report.milestones.route_probes_verified = Object.entries(probes).every(([route, proof]) =>
        proof.recipient === route && proof.trusted && proof.restored && proof.queue_empty && proof.control_removed);
      report.treatment.qualified &&= report.milestones.route_probes_verified;
      if (!report.milestones.route_probes_verified) report.treatment.reason = 'route-activation-failed';
    }
    if (timing) {
      report.recovery_timing = {...await timing.finish(), original:fixture.original, start:timingStart,
        final_inventory:await inventory(context), final_jobs:await jobList()};
    }
    report.milestones.no_persistent_write_requested = !unexpected.length;
    report.unexpected_write_requests = unexpected;
    const styles = [style, typeStyle].filter(Boolean);
    for (const handle of styles) await handle.evaluate(el => el.remove());
    report.cleanup.controls_restored = (await Promise.all(styles.map(handle => handle.evaluate(el => !el.isConnected)))).every(Boolean);
    if (selection) report.cleanup.controls_restored &&= await selection.cleanupSelection(page);
    if (timing) report.cleanup.controls_restored &&= report.recovery_timing.removed === true;
    if (routes) report.cleanup.controls_restored &&= await routeState.dispose();
    report.completed = true;
  } finally {
    if (context) { await context.close(); report.cleanup.contexts_closed = true; }
    await browser.close();
    report.cleanup.browser_closed = true;
    save('summary.json',report);
  }
  return report.treatment.qualified && report.rendering.qualified && report.milestones.no_persistent_write_requested
    && (!routes || report.cleanup.controls_restored)
    && (!selection || (report.milestones.wrong_image_rejected && report.milestones.fixed_native_restore && report.cleanup.controls_restored))
    && (layout !== 'undo-beside-prompt' || report.milestones.ordinary_undo_verified);
}

module.exports = {request, ready, inventory, runPolicy, save, signalReady};
if (require.main === module) {
  main().then(ok => {process.exitCode=ok ? 0 : 1;}).catch(err => {console.error(err); process.exitCode=1;});
}
