'use strict';
// Standalone, trusted capture of a static scene. There is no fixture server.
const {snapshot} = require('./decklab_worker.cjs');

const scenes = {
  phrase: '98 open slots (38 lands, 60 spells).',
  'separate-labels': '<span>98 open</span> <span class="separate">slots (38 lands, 60 spells).</span>',
};

// This fixture has one rectangular clipping ancestor, with no border, padding or transform.
// Keep its raw ranges and their visible intersections separate from the production snapshot.
function measureGeometry(page) {
  return page.evaluate(() => {
    const frame = document.querySelector('#frame');
    const overflow = getComputedStyle(frame).overflowX;
    const frameBox = frame.getBoundingClientRect();
    const left = overflow === 'clip' ? Math.max(0, frameBox.left) : 0;
    const right = overflow === 'clip' ? Math.min(innerWidth, frameBox.right) : innerWidth;
    const clip_bounds = {x:left, y:0, width:right - left, height:innerHeight};
    const words = [];
    const tree = document.createTreeWalker(document.querySelector('#main'), NodeFilter.SHOW_TEXT);
    for (let node; (node = tree.nextNode());) {
      for (const match of node.textContent.matchAll(/\S+/gu)) {
        const range = document.createRange();
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const box = range.getBoundingClientRect();
        const x = Math.max(box.left, left), y = Math.max(box.top, 0);
        words.push({text:match[0], box:{x:box.x, y:box.y, width:box.width, height:box.height},
          visible_box:{x, y, width:Math.max(0, Math.min(right, box.right) - x),
            height:Math.max(0, Math.min(innerHeight, box.bottom) - y)}});
      }
    }
    return {overflow_x:overflow, clip_bounds, words};
  });
}

async function main() {
  const [playwrightPath, executablePath] = process.argv.slice(2);
  const {chromium} = require(playwrightPath);
  const options = executablePath ? {executablePath} : {channel:'chrome'};
  const browser = await chromium.launch({headless:true, ...options});
  try {
    const captured = {};
    for (const [name, markup] of Object.entries(scenes)) {
      const context = await browser.newContext({viewport:{width:393, height:852}, deviceScaleFactor:2,
        offline:true, serviceWorkers:'block'});
      try {
        const page = await context.newPage();
        await page.setContent(`<!doctype html><meta charset="utf-8"><style>
          #frame { position:absolute; left:68px; top:552px; width:108px; }
          #main { width:max-content; white-space:nowrap; font:1rem/1.3 "Segoe UI", Arial, sans-serif; }
          .separate { border-left:1px solid; padding-left:2px; }
          </style><div id="frame"><main id="main">${markup}</main></div>`);
        const sizes = await page.evaluate(async () => {
          const root = document.documentElement;
          const size = () => parseFloat(getComputedStyle(root).fontSize);
          const before = size();
          root.style.fontSize = '125%';
          await document.fonts.ready;
          return {default_root_css_px:before, enlarged_root_css_px:size()};
        });
        const record = async () => ({...sizes, geometry:await measureGeometry(page), capture:await snapshot(page)});
        captured[name] = await record();
        if (name === 'phrase') {
          const frame = page.locator('#frame');
          await frame.evaluate(node => { node.style.overflowX = 'clip'; });
          captured.clipped = await record();
          await frame.evaluate(node => { node.style.removeProperty('overflow-x'); });
          captured.restored = await record();
        }
      } finally {
        await context.close();
      }
    }
    process.stdout.write(JSON.stringify({browser_version:browser.version(), scenes:captured}));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
