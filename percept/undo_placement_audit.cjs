'use strict';

// Check the exported report in a new directory containing just its public files.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const {isDeepStrictEqual} = require('node:util');

function decisionLinks(value, links = []) {
  for (const [key, child] of Object.entries(value)) {
    if ((key === 'href' || key === 'replay') && typeof child === 'string') links.push(child);
    else if (child && typeof child === 'object') decisionLinks(child, links);
  }
  return links;
}

function target(href, source, files) {
  assert.ok(href && !/^[a-z]+:|^[/\\]/i.test(href), 'Expected a relative report link in ' + source + ': ' + href);
  const url = new URL(href, pathToFileURL(source));
  const file = fileURLToPath(url);
  assert.ok(files.has(file) && !url.search, 'Link leaves the public report: ' + href);
  return {file, id: decodeURIComponent(url.hash.slice(1))};
}

function inspect() {
  const links = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
  const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
  const steps = [...document.querySelectorAll('.step[id]')].map(el => ({
    id: el.id,
    navigation: [...el.querySelectorAll('nav a')].map(a => [a.textContent.trim(), a.getAttribute('href')]),
  }));
  return {links, ids, steps, width: document.documentElement.scrollWidth};
}

// Link each exported episode to its own fixture, even when two trials produced identical steps.
function pairedPreviewSources(study, replays, arms, fixedUndo = 'native', condition = 'w375-enlarged') {
  const measured = JSON.parse(fs.readFileSync(path.join(study, 'exit-codes.json'), 'utf8'));
  assert.deepEqual(Object.keys(measured).sort(), Object.keys(arms).sort(), 'Unexpected study treatments');
  const sources = new Map();
  for (const [block, arm] of Object.entries(arms)) {
    const trials = Object.entries(measured[block]);
    assert.equal(trials.length, 6, 'Expected both searches on all three profiles for ' + arm);
    for (const [trial, code] of trials) {
      const match = /^((?:narrow|reference|full)-(?:coverage|top-to-bottom))-(.+)$/.exec(trial);
      assert.ok(match && match[2] === (fixedUndo ?? block) && code === 0,
        'Unexpected preview trial or failed exit: ' + trial);
      const replay = condition + '-' + match[1] + '-' + arm + '.html';
      sources.set(replay, path.join(study, block, trial));
    }
  }
  assert.deepEqual([...replays].sort(), [...sources.keys()].sort(), 'Replay files differ from the measured preview trials');
  return sources;
}

function sourceTraces(study, replays) {
  const layouts = ['native', 'native-plus-raised', 'native-plus-heading'];
  const undoArms = Object.fromEntries(layouts.map(k => [k, k]));
  const conditions = fs.readdirSync(study, {withFileTypes: true})
    .filter(entry => entry.isDirectory() && /^w\d+/.test(entry.name)).map(entry => entry.name).sort();
  const hasArm = arm => conditions.some(block => fs.existsSync(path.join(study, block, arm)));
  let arms, renderings, fixedUndo = 'native-plus-raised';
  if (hasArm('together')) {
    arms = {current: 'current', together: 'together'};
    renderings = ['default', 'enlarged'];
  } else if (hasArm('revised')) {
    arms = {ordinary: 'ordinary', revised: 'revised'};
    renderings = ['default'];
  } else if (hasArm('native-plus-raised')) {
    arms = undoArms;
    renderings = ['enlarged'];
    fixedUndo = null;
  }
  if (arms) {
    const required = [375, 393].flatMap(width => renderings.map(rendering => 'w' + width + '-' + rendering));
    assert.deepEqual(conditions, required, 'Unexpected study widths or renderings');
    const sources = new Map();
    for (const block of conditions) {
      const files = replays.filter(file => file.startsWith(block + '-'));
      const trials = pairedPreviewSources(path.join(study, block), files, arms, fixedUndo, block);
      for (const [file, folder] of trials) sources.set(file, folder);
    }
    assert.equal(new Set(sources.values()).size, conditions.length * Object.keys(arms).length * 6,
      'Expected a separate measured fixture for each search, treatment and width');
    assert.equal(sources.size, replays.length, 'Unexpected width or rendering in the replays');
    return sources;
  }
  if (fs.existsSync(path.join(study, 'native-plus-raised'))) {
    return pairedPreviewSources(study, replays, undoArms, null);
  }
  if (replays.some(file => /-(?:current|beside-actions)-count\.html$/.test(file))) {
    return pairedPreviewSources(study, replays, {current: 'current-count', 'beside-actions': 'beside-actions-count'});
  }
  if (replays.some(file => /-(?:ordinary|short)-label\.html$/.test(file))) {
    return pairedPreviewSources(study, replays, {ordinary: 'ordinary-label', short: 'short-label'});
  }
  if (replays.some(file => /-(?:padded|ordinary)\.html$/.test(file))) {
    return pairedPreviewSources(study, replays, {'after-open': 'padded', native: 'ordinary'});
  }
  const sources = new Map();
  const readerStudy = fs.existsSync(path.join(study, 'word-following', 'w375-enlarged'));
  const blocks = new Set();
  if (readerStudy) {
    for (const reader of ['follow-line', 'word-following']) blocks.add(path.join(study, reader, 'w375-enlarged'));
  }
  for (const file of replays) {
    const match = /^(w\d+-(?:default|enlarged))-(.+)\.html$/.exec(file);
    assert.ok(match, 'Unrecognized Undo replay filename: ' + file);
    const [, block, suffix] = match;
    let directory = path.join(study, block);
    let trial = suffix.replace(/native-plus-heading-broken-candidate$/, 'broken-heading')
      .replace(/native-unchanged-candidate$/, 'unchanged-repeat');
    if (readerStudy) {
      const currentReader = suffix.endsWith('-follow-line');
      directory = path.join(study, currentReader ? 'follow-line' : 'word-following', block);
      if (currentReader) trial = suffix.replace(/-follow-line$/, '-native');
    }
    sources.set(file, path.join(directory, trial));
    blocks.add(directory);
  }
  const folders = new Set(sources.values());
  assert.equal(folders.size, replays.length, 'Multiple replay files use the same source episode');
  for (const block of blocks) {
    const measured = JSON.parse(fs.readFileSync(path.join(block, 'exit-codes.json'), 'utf8'));
    for (const trial of Object.keys(measured)) {
      assert.ok(folders.has(path.join(block, trial)), 'Measured trial missing from replay: ' + trial);
    }
    assert.equal([...folders].filter(folder => path.dirname(folder) === block).length,
      Object.keys(measured).length, 'Replay count differs from the measured trials: ' + block);
  }
  return sources;
}

async function verify(browser, files, root, jsonLinks, width, sources) {
  const context = await browser.newContext({viewport: {width, height: 852}, offline: true});
  try {
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    context.on('request', request => {
      const url = new URL(request.url());
      if (url.protocol !== 'file:' || !files.has(fileURLToPath(url))) errors.push('Unexpected request ' + url.href);
    });
    const index = path.join(root, 'index.html');
    await page.goto(pathToFileURL(index).href);
    const home = await page.evaluate(inspect);
    assert.equal(home.width, width, 'Brief overflows the viewport');
    const indexTargets = home.links.map(h => target(h, index, files));
    const jsonTargets = jsonLinks.map(h => target(h, index, files));
    const citations = new Map();
    for (const {file, id} of [...indexTargets, ...jsonTargets]) {
      if (!id.startsWith('step-')) continue;
      if (!citations.has(file)) citations.set(file, new Set());
      citations.get(file).add(id);
    }
    assert.ok(citations.size, 'No projected steps cited in the brief');

    const anchors = new Map(), targets = [...jsonTargets];
    let steps = 0, checked = 0;
    for (const file of files) {
      if (!file.endsWith('.html')) continue;
      if (file !== index) await page.goto(pathToFileURL(file).href);
      const data = file === index ? home : await page.evaluate(inspect);
      assert.equal(data.width, width, 'Page overflows the viewport: ' + file);
      anchors.set(file, new Set(data.ids));
      assert.equal(anchors.get(file).size, data.ids.length, 'Duplicate HTML IDs in ' + file);
      for (const href of data.links) targets.push(target(href, file, files));
      if (file === index) continue;
      const cited = [...(citations.get(file) || [])];
      assert.ok(cited.length, 'Replay has no step citations: ' + file);
      for (const [i, step] of data.steps.entries()) {
        assert.equal(step.id, 'step-' + (i + 1), 'Discontinuous replay: ' + file);
        const navigation = new Map(step.navigation);
        if (i > 0) assert.equal(navigation.get('Previous step'), '#step-' + i);
        if (i + 1 < data.steps.length) assert.equal(navigation.get('Next step'), '#step-' + (i + 2));
      }
      assert.ok(data.steps.length, 'Replay is empty: ' + file);
      steps += data.steps.length;
      if (sources) {
        const rendered = await page.locator('article.step').evaluateAll(articles =>
          articles.map(article => [...article.querySelectorAll('pre')].map(pre => JSON.parse(pre.textContent))));
        const folder = sources.get(path.basename(file));
        const raw = JSON.parse(fs.readFileSync(path.join(folder, 'percept-qualification', 'policy-trace.json'), 'utf8'));
        const expectedWidth = Number(/^w(\d+)-/.exec(path.basename(file))[1]);
        assert.equal(raw.trace[0].view.viewport_css_px.width, expectedWidth, 'Source viewport differs from replay: ' + file);
        assert.equal(rendered.length, raw.trace.length, 'Displayed step count differs from the source trace: ' + file);
        for (const [index, {view, action, receipt}] of raw.trace.entries()) {
          assert.ok(isDeepStrictEqual(rendered[index], [view, action, receipt]),
            'Displayed view, action or receipt differs from the source trace: ' + file + '#step-' + (index + 1));
        }
      }
      const bad = await page.evaluate(({cited, width}) => cited.filter(id => {
        location.hash = id;
        const el = document.querySelector('.step:target');
        return el?.id !== id || !el.getClientRects().length || document.documentElement.scrollWidth !== width;
      }), {cited, width});
      assert.deepEqual(bad, [], 'Cited steps missing, hidden or overflowing: ' + file);
      checked += cited.length;
    }
    for (const {file, id} of targets) {
      if (id) assert.ok(anchors.get(file)?.has(id), 'Missing destination: ' + file + '#' + id);
    }

    // Exercise a user's route from a finding to its cited step and an adjacent step.
    await page.goto(pathToFileURL(index).href);
    const start = indexTargets.findIndex(t => t.id.startsWith('step-'));
    assert.ok(start >= 0, 'No step link in the HTML brief');
    const citedLink = page.locator('a[href]').nth(start);
    await citedLink.evaluate(el => {
      for (let node = el.parentElement; node; node = node.parentElement) {
        if (node.tagName === 'DETAILS') node.open = true;
      }
    });
    await citedLink.click();
    const active = page.locator('.step:target');
    assert.equal(await active.getAttribute('id'), indexTargets[start].id);
    assert.equal(fileURLToPath(page.url()), indexTargets[start].file);
    assert.ok(await active.isVisible());
    const adjacent = active.getByRole('link', {name: /^(?:Next|Previous) step$/}).first();
    const destination = await adjacent.getAttribute('href');
    await adjacent.click();
    assert.equal(await active.getAttribute('id'), destination.slice(1));
    assert.ok(await active.isVisible());
    assert.deepEqual(errors, []);
    return {width, html_pages: anchors.size, html_links: targets.length - jsonTargets.length,
      decision_links: jsonTargets.length, projected_steps: steps, distinct_step_citations: checked,
      clicked_step_navigation: true, off_bundle_requests: 0};
  } finally {
    await context.close();
  }
}

async function main([brief, playwright, ...args]) {
  let executablePath, study;
  if (args.length && args[0] !== '--study') executablePath = args.shift();
  if (args[0] === '--study' && args[1]) {
    study = path.resolve(args[1]);
    args.splice(0, 2);
  }
  if (!brief || !playwright || args.length) {
    throw Error('Usage: node percept/undo_placement_audit.cjs BRIEF_DIR PLAYWRIGHT_DIR [CHROME_EXE] [--study STUDY_DIR]');
  }
  const {chromium} = require(path.resolve(playwright));
  const temp = path.resolve(os.tmpdir());
  const root = fs.mkdtempSync(path.join(temp, 'percept-undo-report-'));
  try {
    const replay = fs.readdirSync(path.join(brief, 'replay')).filter(name => name.endsWith('.html')).sort();
    const sources = study && sourceTraces(study, replay);
    const names = ['index.html', 'decision.json', ...replay.map(name => 'replay/' + name)];
    fs.mkdirSync(path.join(root, 'replay'));
    const hash = createHash('sha256');
    for (const name of names) {
      const destination = path.join(root, name);
      fs.copyFileSync(path.join(brief, name), destination);
      const digest = createHash('sha256').update(fs.readFileSync(destination)).digest('hex');
      hash.update(name + '\n' + digest + '\n');
    }
    const files = new Set(names.map(name => path.join(root, name)));
    const jsonLinks = decisionLinks(JSON.parse(fs.readFileSync(path.join(root, 'decision.json'), 'utf8')));
    assert.ok(jsonLinks.length, 'No replay evidence links in decision.json');
    const browser = await chromium.launch(executablePath ? {executablePath} : {channel: 'chrome'});
    try {
      const results = [];
      for (const width of [390, 1280]) results.push(await verify(browser, files, root, jsonLinks, width,
        width === 390 ? sources : null));
      const receipt = {public_files_sha256: hash.digest('hex'), browser: browser.version(), results};
      if (sources) receipt.matched_raw_traces = {episodes: sources.size, projected_steps: results[0].projected_steps};
      return receipt;
    } finally {
      await browser.close();
    }
  } finally {
    assert.equal(path.dirname(root), temp);
    fs.rmSync(root, {recursive: true, force: true});
  }
}

main(process.argv.slice(2)).then(receipt => console.log(JSON.stringify(receipt, null, 2))).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
