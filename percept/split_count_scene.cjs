'use strict';
const {snapshot} = require('./decklab_worker.cjs');

async function capture(page, name) {
  const number = name === 'second-count' ? 47 : 98;
  const ending = name === 'missing-qualifier' ? 'open tables' : 'open slots';
  const content = name === 'unrelated-labels'
    ? '<span role="status" aria-label="Filled seats">98</span> <span role="status" aria-label="Table columns">open slots</span>'
    : `<span role="status">${number} ${ending}</span>`;
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    #main { position:absolute; top:420px; left:16px; width:343px;
      text-indent:${name === 'intact' ? 220 : 298}px; font:1rem/24px "Segoe UI", Arial, sans-serif; }
    </style><main id="main">${content}</main>`);
  const geometry = await page.evaluate(async () => {
    await document.fonts.ready;
    const statuses = [...document.querySelectorAll('[role=status]')];
    const words = statuses.flatMap((status, source) => {
      const node = status.firstChild;
      return [...node.data.matchAll(/\S+/gu)].map((match, index) => {
        const range = document.createRange();
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const {x, y, width, height} = range.getBoundingClientRect();
        return {text:match[0], source, index, box:{x,y,width,height}};
      });
    });
    return {root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
      line_height:parseFloat(getComputedStyle(statuses[0]).lineHeight), sources:statuses.length, words};
  });
  return {geometry, capture:await snapshot(page)};
}

async function main() {
  const [modulePath, executablePath] = process.argv.slice(2);
  const {chromium} = require(modulePath);
  const browser = await chromium.launch(executablePath ? {executablePath} : {channel:'chrome'});
  const scenes = {}, closed = [];
  try {
    for (const name of ['intact', 'split', 'second-count', 'unrelated-labels', 'missing-qualifier', 'repeat']) {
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
    browser_version:browser.version(), browser_closed:!browser.isConnected()}));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
