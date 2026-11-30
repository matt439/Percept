'use strict';
const {snapshot} = require('./decklab_worker.cjs');
const {serveScenes} = require('./benchmark_worker.cjs');

// The adjacent gray values straddle the reference preset's threshold of three.
// Freeze text, line geometry, backing and viewport for the color treatment.
async function capture(browser, operation) {
  if (operation !== 'measure') throw new Error('Unknown operation');
  const context = await browser.newContext({viewport:{width:640,height:400}, deviceScaleFactor:1,
    offline:true, serviceWorkers:'block'});
  const scenes = {};
  try {
    const page = await context.newPage();
    await page.setContent(`<!doctype html><style>
      #status { position:absolute; left:245px; top:181px; width:150px; padding:6px;
        font:16px/24px Arial,sans-serif; background-color:white; color:#949494; }
      #status.below { color:#959595; }
      #status.equality { color:black; }
      #status.gradient { background-image:linear-gradient(white, #ddd); }
      </style><main id="main"><div id="status">98 open slots</div></main>`);
    await page.evaluate(() => document.fonts.ready);
    for (const name of ['above', 'below', 'restored', 'gradient', 'equality']) {
      const paint = await page.locator('#status').evaluate((node, variant) => {
        node.className = variant;
        const css = getComputedStyle(node);
        return {foreground:css.color, background:css.backgroundColor, image:css.backgroundImage,
          label:node.textContent, box:node.getBoundingClientRect().toJSON()};
      }, name);
      scenes[name] = {paint, capture:await snapshot(page, {contrastSelector:'#status'})};
    }
  } finally {
    await context.close();
  }
  return {scenes, browser_version:browser.version(), cleanup:browser.contexts().length === 0};
}

serveScenes(capture);
