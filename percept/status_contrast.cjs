'use strict';

const fs = require('node:fs');
const path = require('node:path');

// Both arms share the same opaque backing. Only the status foreground changes.
const foreground = {'muted-status':'rgb(170, 170, 170)', 'strong-status':'rgb(68, 68, 68)'};
const white = 'rgb(255, 255, 255)';

async function measure(page, out, snapshot, layout, preview) {
  const selector = 'dialog[open] [role=status]';
  const target = page.locator(selector);
  // The mobile sheet draws its grab handle with ::before. Render the same
  // handle as an empty, aria-hidden flex item in both fixtures so the solid-
  // backing capture can check its actual rectangle against the status words.
  const sheet = page.locator('dialog[open] > .sheet-inner');
  await sheet.evaluate(inner => {
    const style = getComputedStyle(inner, '::before');
    if (style.content !== '""') throw new Error('Expected the pinned mobile sheet grab handle');
    const handle = document.createElement('span');
    handle.setAttribute('aria-hidden', 'true');
    for (const key of ['flex', 'alignSelf', 'width', 'height', 'marginTop', 'backgroundColor', 'borderRadius']) {
      handle.style[key] = style[key];
    }
    inner.prepend(handle);
  });
  const stylesheet = new URL('/percept/status-contrast.css', page.url()).href;
  await page.route(stylesheet, route => route.fulfill({contentType:'text/css',
    body:'dialog.sheet:not(.vt-sheet) > .sheet-inner::before { content:none; }'}));
  await page.addStyleTag({url:stylesheet});
  const actual = await target.evaluate((node, colors) => {
    node.style.backgroundColor = colors.backing;
    node.style.color = colors.ink;
    const style = getComputedStyle(node);
    return {foreground:style.color, background:style.backgroundColor,
      text:node.textContent, font_css_px:parseFloat(style.fontSize)};
  }, {backing:white, ink:foreground[layout]});
  const scene = await snapshot(page, {contrastSelector:selector});
  const geometry = frame => frame.text.map(row => [row.source_node, row.font_css_px, row.words]);
  const geometryMatches = JSON.stringify(geometry(preview)) === JSON.stringify(geometry(scene))
    && JSON.stringify(preview.controls) === JSON.stringify(scene.controls);
  fs.writeFileSync(path.join(out, 'status-capture.json'), JSON.stringify(scene, null, 2) + '\n', {flag:'wx'});
  return {layout, ...actual, native_geometry_preserved:geometryMatches,
    qualified:geometryMatches && actual.foreground === foreground[layout] && actual.background === white
      && actual.font_css_px === 20 && /\b98 open slots\b/.test(actual.text)
      && scene.text.some(row => Number.isFinite(row.resolved_contrast))};
}

module.exports = {measure};
