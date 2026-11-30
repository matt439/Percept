'use strict';
// Standalone, trusted capture of a static scene. There is no fixture server.
const {snapshot} = require('./decklab_worker.cjs');

const scenes = {
  phrase: '98 open slots (38 lands, 60 spells).',
  'separate-labels': '<span>98 open</span> <span class="separate">slots (38 lands, 60 spells).</span>',
};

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
          #main { position:absolute; left:68px; top:552px; white-space:nowrap;
            font:1rem/1.3 "Segoe UI", Arial, sans-serif; }
          .separate { border-left:1px solid; padding-left:2px; }
          </style><main id="main">${markup}</main>`);
        const sizes = await page.evaluate(async () => {
          const root = document.documentElement;
          const size = () => parseFloat(getComputedStyle(root).fontSize);
          const before = size();
          root.style.fontSize = '125%';
          await document.fonts.ready;
          return {default_root_css_px:before, enlarged_root_css_px:size()};
        });
        captured[name] = {...sizes, capture:await snapshot(page)};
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
