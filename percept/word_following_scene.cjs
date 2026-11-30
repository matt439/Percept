'use strict';
const {snapshot} = require('./decklab_worker.cjs');

async function capture(page, name) {
  const count = name === 'second-count' ? 47 : 98;
  const markup = name === 'unrelated-labels'
    ? '<span role="status" aria-label="Doors open">98 open</span> <span role="status" aria-label="Category">slots</span>'
    : `<span role="status">${count} ${name === 'missing-open' ? '' : 'open '}slots</span>`;
  // The spacing keeps each word readable while putting both adjacent pairs beyond
  // the narrow field. Keep a single line when the last word belongs to a second label.
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    #main { position:absolute; top:410px; left:120px; white-space:nowrap;
            font:1rem/1.5 "Segoe UI", Arial, sans-serif; word-spacing:8px; }
    </style><main id="main">${markup}</main>`);
  const geometry = await page.evaluate(async () => {
    const root = document.documentElement;
    const defaultSize = parseFloat(getComputedStyle(root).fontSize);
    root.style.fontSize = '125%';
    await document.fonts.ready;
    const statuses = [...document.querySelectorAll('[role=status]')];
    const words = statuses.flatMap((element, source) => {
      const node = element.firstChild;
      return [...node.data.matchAll(/\S+/gu)].map((match, index) => {
        const range = document.createRange();
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const {x, y, width, height} = range.getBoundingClientRect();
        return {text:match[0], source, index, box:{x, y, width, height}};
      });
    });
    return {default_root_css_px:defaultSize, root_font_css_px:parseFloat(getComputedStyle(root).fontSize),
      sources:statuses.length, words};
  });
  return {geometry, capture:await snapshot(page)};
}

async function main() {
  const [modulePath, executablePath] = process.argv.slice(2);
  const {chromium} = require(modulePath);
  const browser = await chromium.launch(executablePath ? {executablePath} : {channel:'chrome'});
  const scenes = {}, closed = [];
  try {
    for (const name of ['intact', 'second-count', 'missing-open', 'unrelated-labels', 'repeat']) {
      const context = await browser.newContext({viewport:{width:375, height:852}, deviceScaleFactor:2,
        offline:true, serviceWorkers:'block'});
      try {
        scenes[name] = await capture(await context.newPage(), name);
      } finally {
        await context.close();
        closed.push(name);
      }
    }
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify({scenes, closed_contexts:closed,
    playwright_core:require(require('node:path').join(modulePath, 'package.json')).version,
    browser_version:browser.version(), browser_closed:!browser.isConnected()}));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
