'use strict';

const {snapshot} = require('./decklab_worker.cjs');

async function measure(page) {
  return page.evaluate(() => {
    const main = document.querySelector('#main');
    const style = getComputedStyle(main);
    const words = [];
    const tree = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    for (let node; (node = tree.nextNode());) {
      for (const token of node.data.matchAll(/\S+/gu)) {
        const range = document.createRange();
        range.setStart(node, token.index);
        range.setEnd(node, token.index + token[0].length);
        const {x, y, width, height} = range.getBoundingClientRect();
        words.push({text:token[0], box:{x, y, width, height}});
      }
    }
    return {words, width:parseFloat(style.width), font:style.font, root_px:parseFloat(
      getComputedStyle(document.documentElement).fontSize), left:main.getBoundingClientRect().left,
      status_count:main.querySelectorAll('[role=status]').length};
  });
}

async function main() {
  const [module, executablePath] = process.argv.slice(2);
  const {chromium} = require(module);
  const browser = await chromium.launch(executablePath ? {executablePath} : {channel:'chrome'});
  const scenes = {};
  try {
    for (const [condition, content] of [
      ['draft-count', '<span role="status">98 open slots</span>'],
      ['different-count', '<span role="status">47 open slots</span>'],
      ['unrelated-labels', '<span role="status" aria-label="Open requests">98 open</span> ' +
        '<span role="status" aria-label="Available field types">slots</span>'],
    ]) {
      const context = await browser.newContext({viewport:{width:393, height:852}, deviceScaleFactor:2,
        offline:true, serviceWorkers:'block'});
      try {
        const page = await context.newPage();
        await page.setContent(`<!doctype html><meta charset="utf-8"><style>
          #main { position:absolute; top:552px; left:20px; width:350px; text-indent:224px;
                  font:1rem/1.3 "Segoe UI", Arial, sans-serif; }
        </style><main id="main">${content}</main>`);
        const defaultRoot = await page.evaluate(async () => {
          const size = parseFloat(getComputedStyle(document.documentElement).fontSize);
          document.documentElement.style.fontSize = '125%';
          await document.fonts.ready;
          return size;
        });
        const record = async () => ({default_root_px:defaultRoot, geometry:await measure(page),
          capture:await snapshot(page)});
        const native = await record();
        await page.locator('#main').evaluate(el => { el.style.width = '310px'; });
        const wrapped = await record();
        await page.locator('#main').evaluate(el => { el.style.removeProperty('width'); });
        scenes[condition] = {native, wrapped, restored:await record()};
      } finally {
        await context.close();
      }
    }
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify({browser_version:browser.version(), scenes, browser_closed:true,
    closed_contexts:Object.keys(scenes).length}));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
