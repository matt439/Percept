'use strict';

// Check the exported report in a new directory containing just its public files.
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');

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

async function verify(browser, files, root, jsonLinks, width) {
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

async function main([brief, playwright, executablePath]) {
  if (!brief || !playwright) throw Error('Usage: node percept/undo_placement_audit.cjs BRIEF_DIR PLAYWRIGHT_DIR [CHROME_EXE]');
  const {chromium} = require(path.resolve(playwright));
  const temp = path.resolve(os.tmpdir());
  const root = fs.mkdtempSync(path.join(temp, 'percept-undo-report-'));
  try {
    const replay = fs.readdirSync(path.join(brief, 'replay')).filter(name => name.endsWith('.html')).sort();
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
      for (const width of [390, 1280]) results.push(await verify(browser, files, root, jsonLinks, width));
      return {public_files_sha256: hash.digest('hex'), browser: browser.version(), results};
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
