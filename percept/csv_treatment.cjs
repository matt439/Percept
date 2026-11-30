'use strict';

const assert = require('node:assert/strict');

// Keep the nodes and their event listeners. Source identities are private to this
// document and remain stable when the sheet is expanded, moved or scrolled.
async function install(page, layout) {
  assert(['native', 'entry-guidance', 'entry-field-together', 'entry-wrap-restored'].includes(layout));
  await page.addInitScript(layout => {
    const originals = new WeakMap();
    const ids = new WeakMap();
    let nextId = 0;
    window.perceptCsvSources = {
      id(node) {
        if (!ids.has(node)) ids.set(node, ++nextId);
        return ids.get(node);
      },
      original(details) { return originals.get(details); },
      templateSourceIds(root) {
        const template = originals.get(root.querySelector('details.col-import-help'))?.template;
        if (!template || !root.contains(template)) return [];
        const ids = [];
        const tree = document.createTreeWalker(template, NodeFilter.SHOW_TEXT);
        for (let node; (node = tree.nextNode());) ids.push(this.id(node));
        return ids;
      },
    };
    new MutationObserver(() => {
      const details = document.querySelector('dialog[open] details.col-import-help');
      if (!details || originals.has(details)) return;
      const guide = details.querySelector(':scope > p.sub');
      const template = details.querySelector(':scope > button');
      if (!guide || !template) return;
      // Only the separator changes. Keep the same text node, words and token
      // indices so the same reader and source-citation checks apply.
      const guideText = guide.firstChild;
      const originalText = guideText?.textContent;
      const protectedText = originalText?.replace('collector number', 'collector\u00a0number');
      const together = layout === 'entry-field-together' || layout === 'entry-wrap-restored';
      let protectedBeforeRestore = null;
      if (together && guide.childNodes.length === 1 && guideText?.nodeType === Node.TEXT_NODE) {
        guideText.data = protectedText;
        if (layout === 'entry-wrap-restored') {
          protectedBeforeRestore = guideText.data;
          guideText.data = originalText;
        }
      }
      originals.set(details, {guide, template, originalText, protectedText, protectedBeforeRestore});
      if (layout !== 'native') details.before(guide, template);
    }).observe(document, {childList:true, subtree:true, attributes:true, attributeFilter:['open']});
  }, layout);
}

async function status(page, csvWords = {}) {
  return page.evaluate(evidence => {
    const details = document.querySelector('dialog[open] details.col-import-help');
    const sources = window.perceptCsvSources;
    const nodes = details && sources?.original(details);
    const supported = {set_code:false, collector_number:false, blank_template:false};
    const disclosureOpened = !!details?.open;
    if (!nodes) return {disclosureOpened, importSheetPresent:!!details, correctGuide:false,
      templateVisible:false, supported};
    const {guide, template} = nodes;
    const presented = el => el.isConnected && el.checkVisibility({opacityProperty:true, visibilityProperty:true})
      && (!details.contains(el) || details.open);
    const correctGuide = presented(guide) && /set code, collector[ \u00a0]number/u.test(guide.textContent);
    const box = template.getBoundingClientRect();
    const templateVisible = presented(template) && !template.disabled && box.width > 0 && box.height > 0
      && box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight
      && template.contains(document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2));
    // References may span looks. Both words must come from adjacent positions of
    // the same real text node in a single scene revision. A matching label in a
    // different control or sheet cannot authenticate a template citation.
    const supports = (key, elements, first, second) => {
      const rows = evidence[key] || [];
      const normalize = word => word.toLowerCase().replace(/^[^a-z]+|[^a-z]+$/g, '');
      for (const el of elements) {
        if (!el || !presented(el)) continue;
        const tree = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        for (let node; (node = tree.nextNode());) {
          const id = sources.id(node);
          const words = node.textContent.match(/\S+/gu) || [];
          if (rows.some(([epoch, source, index, text]) =>
            source === id && text === words[index] && normalize(text) === first
            && rows.some(([otherEpoch, otherSource, otherIndex, otherText]) =>
              otherEpoch === epoch && otherSource === id && otherIndex === index + 1
              && otherText === words[otherIndex] && normalize(otherText) === second))) return true;
        }
      }
      return false;
    };
    const guidance = [guide, details.querySelector('ul')];
    supported.set_code = supports('set_code', guidance, 'set', 'code');
    supported.collector_number = supports('collector_number', guidance, 'collector', 'number');
    supported.blank_template = supports('blank_template', [template], 'blank', 'collection');
    return {disclosureOpened, importSheetPresent:true, correctGuide, templateVisible, supported};
  }, csvWords);
}

async function prove(page, layout, rendering = 'default') {
  const add = page.getByRole('button', {name:'Add cards', exact:true});
  await add.click();
  await page.getByRole('button', {name:'Import a list', exact:true}).click();
  const details = page.locator('dialog[open] details.col-import-help');
  await details.locator('summary').waitFor();
  await page.evaluate(() => document.fonts.ready);
  const proof = await details.evaluate(async (details, {layout, rendering}) => {
    const dialog = details.closest('dialog');
    await Promise.all(dialog.getAnimations().filter(a => Number.isFinite(a.effect?.getTiming().iterations))
      .map(a => a.finished.catch(() => {})));
    const {guide, template, originalText, protectedText, protectedBeforeRestore} =
      window.perceptCsvSources.original(details);
    const file = dialog.querySelector('label.col-file-field');
    const box = node => {
      const {x, y, width, height} = node.getBoundingClientRect();
      return {x, y, width, height};
    };
    const label = node => {
      const range = document.createRange();
      range.selectNodeContents(node);
      const rects = [...range.getClientRects()].filter(r => r.width > 0 && r.height > 0);
      return {font_css_px:parseFloat(getComputedStyle(node).fontSize),
        bounds:box(node), lines:new Set(rects.map(r => r.y)).size};
    };
    const measureRendering = () => ({
      viewport:{width:innerWidth, height:innerHeight, dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(document.documentElement).fontSize),
      labels:{guide:label(guide), template:label(template)},
    });
    const resetScroll = () => {
      for (let node = details; node; node = node.parentElement) node.scrollTop = 0;
    };
    const native = guide.parentElement === details && template.parentElement === details
      && guide.nextElementSibling === template;
    const atEntry = guide.parentElement === file?.parentElement && template.parentElement === file.parentElement
      && guide.nextElementSibling === template && template.nextElementSibling === details
      && details.nextElementSibling === file;
    const originalLabels = /set code, collector[ \u00a0]number/u.test(guide.textContent)
      && template.textContent === 'Download blank collection CSV' && !template.disabled
      && details.querySelector('summary').textContent === 'Where to export, or start a CSV';
    const presented = el => el.checkVisibility({opacityProperty:true, visibilityProperty:true})
      && (!details.contains(el) || details.open);
    const closed = {initially_closed:!details.open, guide_presented:presented(guide),
      template_presented:presented(template), file:box(file)};
    let fieldWrap = null;
    if (atEntry) {
      const node = guide.firstChild;
      const wrapMode = layout === 'entry-field-together' ? 'together'
        : layout === 'entry-wrap-restored' ? 'restored' : 'natural';
      const actualText = guide.textContent;
      const measure = () => {
        const words = {};
        const lines = [];
        for (const match of node.data.matchAll(/\S+/gu)) {
          const range = document.createRange();
          range.setStart(node, match.index);
          range.setEnd(node, match.index + match[0].length);
          if (range.getClientRects().length !== 1) continue;
          const bounds = box(range);
          const token = match[0].replace(/[,.;]$/u, '');
          if (['set', 'code', 'collector', 'number'].includes(token) && !Object.hasOwn(words, token))
            words[token] = bounds;
          const previous = lines.at(-1);
          if (previous && Math.abs(previous.y - bounds.y) < 1) {
            previous.text += ' ' + match[0];
            previous.width = bounds.x + bounds.width - previous.x;
          } else {
            lines.push({...bounds, text:match[0]});
          }
        }
        return {words, guide:box(guide), template:box(template), guide_lines:label(guide).lines, lines};
      };
      // Measure the actual, closed entry sheet before rebuilding either
      // counterfactual. Template movement caused by reflow is part of the result.
      const actual = measure();
      let treatmentBeforeRestore = null;
      if (protectedBeforeRestore !== null) {
        node.data = protectedBeforeRestore;
        treatmentBeforeRestore = measure();
      }
      node.data = originalText;
      const natural = measure();
      node.data = actualText;
      const complete = row => ['set','code','collector','number'].every(key =>
        row.words[key]?.width > 0 && row.words[key]?.height > 0) && row.guide_lines > 0
        && row.guide_lines === row.lines.length && row.lines.map(line => line.text).join(' ') === originalText
        && row.template.width > 0 && row.template.height > 0;
      const oneLine = row => Math.abs(row.words.collector.y - row.words.number.y) < 1;
      const wordsRetained = originalText.includes('set code, collector number and finish')
        && protectedText !== originalText && guide.childNodes.length === 1
        && actualText === (wrapMode === 'together' ? protectedText : originalText);
      const restoreProved = wrapMode !== 'restored' || (protectedBeforeRestore === protectedText
        && treatmentBeforeRestore && complete(treatmentBeforeRestore) && oneLine(treatmentBeforeRestore));
      const qualified = Boolean(wordsRetained && complete(natural) && complete(actual) && restoreProved
        && (wrapMode === 'together' ? oneLine(actual) : JSON.stringify(actual) === JSON.stringify(natural)));
      fieldWrap = {mode:wrapMode, qualified, original_text:originalText, actual_text:actualText, natural, actual,
        ...(treatmentBeforeRestore ? {treatment_before_restore:treatmentBeforeRestore} : {})};
    }
    details.open = true;
    resetScroll();
    const after = box(template);
    const guideAfter = box(guide);
    const actual = measureRendering();
    const root = document.documentElement;
    const inlineSize = root.style.fontSize;
    root.style.removeProperty('font-size');
    const baseline = measureRendering();
    root.style.fontSize = inlineSize;
    // Observe the actual placement first. Rebuild only the baseline for a
    // within-fixture counterfactual at the same expansion and scroll position.
    if (atEntry) details.append(guide, template);
    resetScroll();
    const before = box(template);
    const guideBefore = box(guide);
    const sameSize = (a, b) => a.width > 0 && a.height > 0 && b.width > 0 && b.height > 0
      && Math.abs(a.width - b.width) < 1 && Math.abs(a.height - b.height) < 1;
    const retainedSizes = sameSize(before, after) && sameSize(guideBefore, guideAfter);
    const valid = retainedSizes && originalLabels && closed.initially_closed
      && ((atEntry && closed.guide_presented && closed.template_presented)
        || (native && !closed.guide_presented && !closed.template_presented));
    const placed = layout !== 'native'
      ? atEntry && after.y < before.y - 1 && guideAfter.y < guideBefore.y - 1
      : native && Object.keys(before).every(k => Math.abs(before[k] - after[k]) < 1);
    const scale = rendering === 'enlarged' ? 1.25 : 1;
    const scaled = (a, b) => a > 0 && Math.abs(a * scale - b) < .05;
    const renderingQualified = scaled(baseline.root_font_css_px, actual.root_font_css_px)
      && JSON.stringify(baseline.viewport) === JSON.stringify(actual.viewport)
      && Object.keys(actual.labels).every(k => scaled(baseline.labels[k].font_css_px, actual.labels[k].font_css_px));
    const wrapVerified = layout === 'native' || fieldWrap?.qualified === true;
    const reason = !valid ? 'invalid-import-sheet' : !placed ? 'requested-placement-absent'
      : !wrapVerified ? 'requested-wrap-absent' : null;
    return {qualified:valid && placed && wrapVerified, reason, before, after,
      ...(fieldWrap ? {field_wrap:fieldWrap} : {}), guide_before:guideBefore, guide_after:guideAfter,
      original_labels:originalLabels, retained_sizes:retainedSizes,
      placement:atEntry ? 'entry-guidance' : native ? 'native' : 'other', closed,
      rendering:{name:rendering, scale, qualified:renderingQualified, default:baseline, actual}};
  }, {layout, rendering});
  await page.locator('dialog[open]').getByRole('button', {name:'Cancel', exact:true}).click();
  await page.locator('dialog[open]').first().waitFor({state:'detached'});
  await add.waitFor();
  return proof;
}

module.exports = {install, prove, status};
