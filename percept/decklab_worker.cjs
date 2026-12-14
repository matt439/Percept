'use strict';
// Trusted browser smoke-test/evidence producer; not an unrestricted persona.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');

const SEARCH_FIELD = 'dialog[open] input.search-input[type=search]';
const COMMANDER_DRAFT_TITLES = ['Ranking commanders…', 'Finding its free cards…', 'Finding cards free tonight…'];
const ENLARGED_TEXT_SCALE = 1.25;
const PAGE_CONTROLS = 'button, summary, a[href], [role=button], [role=menuitem], [role=tab], input[type=checkbox], input[type=radio]';

async function snapshot(page, {entry = false, keyboard = false, retainFocus = false,
                               fieldSelector = SEARCH_FIELD, contrastSelector = null, foregroundSelector = null,
                               wholePage = false} = {}) {
  // Explicitly scoped to the scenario; this is private extraction evidence.
  const sample = ({entry, keyboard, retainFocus, fieldSelector, contrastSelector, foregroundSelector, wholePage, pageControls}) => {
    const topLayer = wholePage && [...document.querySelectorAll('dialog[open], :popover-open')].at(-1);
    const root = wholePage ? topLayer || document.body
      : [...document.querySelectorAll('dialog[open]')].at(-1) || document.querySelector('#main');
    const identities = wholePage && (window[Symbol.for('perceptControlIdentities')] ??= new WeakMap());
    function controlIdentity(el) {
      if (!identities) return {};
      if (!identities.has(el)) {
        const counter = Symbol.for('perceptControlIdentityCounter');
        window[counter] = (window[counter] || 0) + 1;
        identities.set(el, window[counter]);
      }
      return {identity:identities.get(el)};
    }
    const tree = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const text = [];
    const inside = r => r.width > 0 && r.height > 0 && r.left >= 0 && r.top >= 0
      && r.right <= innerWidth && r.bottom <= innerHeight;
    const rect = r => ({x:r.x, y:r.y, width:r.width, height:r.height});
    const viewportX = {left:0, right:innerWidth};
    // An opted-in fixture supplies its independently qualified topmost rectangle.
    // Keep its paint coverage separate from its native pointer-event routing.
    let foreground = null, painted = null;
    if (foregroundSelector) {
      const matches = document.querySelectorAll(foregroundSelector);
      if (matches.length !== 1) throw Error('Expected one foreground rectangle');
      foreground = matches[0];
      const style = getComputedStyle(foreground);
      if (foreground.childNodes.length || !['fixed', 'sticky'].includes(style.position)
          || !['0','1'].includes(style.opacity) || !/^rgb\(\d+, \d+, \d+\)$/.test(style.backgroundColor)
          || style.backgroundImage !== 'none' || style.filter !== 'none' || style.clipPath !== 'none'
          || style.maskImage !== 'none' || style.transform !== 'none' || style.boxShadow !== 'none'
          || style.borderRadius !== '0px' || style.borderWidth !== '0px') {
        throw Error('Expected an empty, solid, axis-aligned foreground rectangle at binary opacity');
      }
      if (foreground.checkVisibility({opacityProperty:true, visibilityProperty:true})) {
        painted = foreground.getBoundingClientRect();
      }
    }
    function visualHit(x, y) {
      if (!foreground) return document.elementFromPoint(x, y);
      if (painted && x >= painted.left && x < painted.right && y >= painted.top && y < painted.bottom) {
        return foreground;
      }
      return document.elementsFromPoint(x, y).find(node => node !== foreground) ?? null;
    }
    const clipCache = new WeakMap();
    function horizontalClip(el) {
      if (!el || el === document.documentElement) return viewportX;
      if (clipCache.has(el)) return clipCache.get(el);
      // Modal dialogs paint in the top layer, outside ancestor overflow clips.
      let bounds = el.matches(':modal') ? viewportX : horizontalClip(el.parentElement);
      const style = getComputedStyle(el);
      if (style.overflowX !== 'visible' && style.display !== 'inline' && style.display !== 'contents') {
        const left = el.getBoundingClientRect().left + el.clientLeft;
        bounds = {left:Math.max(bounds.left, left), right:Math.min(bounds.right, left + el.clientWidth)};
      }
      clipCache.set(el, bounds);
      return bounds;
    }
    // A pointer-intercepting sticky/fixed overlay can enter at the end of a word
    // without reaching its centre. An adjacent inline element or the text's own
    // ancestor can also receive an edge hit; those aren't evidence of an overlay.
    function floatingCover(el, x, y) {
      const hit = visualHit(x, y);
      if (!hit || el.contains(hit) || hit.contains(el)) return false;
      for (let node = hit; node && !node.contains(el); node = node.parentElement) {
        const position = getComputedStyle(node).position;
        if (position === 'sticky' || position === 'fixed') return true;
      }
      return false;
    }
    // Only the explicitly selected solid-background fixture opts into color measurement.
    // These CSS colors and ratios stay in the trusted capture.
    function luminance(color) {
      const match = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(color);
      if (!match) return null;
      const [r, g, b] = match.slice(1).map(channel => {
        const s = Number(channel) / 255;
        return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4;
      });
      return .2126 * r + .7152 * g + .0722 * b;
    }
    function solidContrast(el, style, words) {
      const foreground = luminance(style.color);
      if (foreground === null || style.webkitTextFillColor !== style.color
          || parseFloat(style.webkitTextStrokeWidth) > 0 || style.textShadow !== 'none') return null;
      const generated = node => ['::before', '::after'].some(pseudo =>
        !['none', 'normal'].includes(getComputedStyle(node, pseudo).content));
      const intersectsWords = r => r.width > 0 && r.height > 0 && words.some(({box}) =>
        r.left < box.x + box.width && r.right > box.x && r.top < box.y + box.height && r.bottom > box.y);
      let backing = null;
      for (let node = el; node; node = node.parentElement) {
        const paint = getComputedStyle(node);
        if (paint.opacity !== '1' || paint.filter !== 'none' || paint.mixBlendMode !== 'normal'
            || paint.maskImage !== 'none' || paint.clipPath !== 'none' || generated(node)
            || paint.perspective !== 'none' || paint.rotate !== 'none' || paint.scale !== 'none') {
          return null;
        }
        if (paint.transform !== 'none') {
          const t = new DOMMatrixReadOnly(paint.transform);
          if (!t.is2D || t.a !== 1 || t.b !== 0 || t.c !== 0 || t.d !== 1) return null;
        }
        if (backing) continue;
        if (paint.backgroundImage !== 'none' || paint.backdropFilter !== 'none'
            || paint.boxShadow.includes('inset') || paint.appearance !== 'none') return null;
        if (paint.backgroundColor === 'rgba(0, 0, 0, 0)') {
          // A modal's transparent top layer can reveal its backdrop or the page
          // underneath. DOM ancestry alone cannot identify that background.
          if (node.matches(':modal, :popover-open')) return null;
          continue;
        }
        if (luminance(paint.backgroundColor) === null || !['border-box', 'padding-box'].includes(paint.backgroundClip)
            || [paint.borderTopLeftRadius, paint.borderTopRightRadius, paint.borderBottomLeftRadius,
                paint.borderBottomRightRadius].some(radius => radius !== '0px')) return null;
        const boxes = [...node.getClientRects()];
        if (!words.every(({box}) => boxes.some(r =>
          box.x >= r.left + parseFloat(paint.borderLeftWidth) && box.y >= r.top + parseFloat(paint.borderTopWidth)
          && box.x + box.width <= r.right - parseFloat(paint.borderRightWidth)
          && box.y + box.height <= r.bottom - parseFloat(paint.borderBottomWidth)))) return null;
        backing = paint.backgroundColor;
      }
      if (!backing) return null;
      // A pointer-transparent layer can paint over the words yet escape elementFromPoint.
      // Check ordinary element and text ranges. Unbounded sibling ink (for example
      // a generated positioned box or shadow) cannot be ruled out from those ranges.
      const layer = el.closest(':modal') || document;
      for (const other of layer.querySelectorAll('*')) {
        if (other.contains(el) || !other.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
        if ([...other.getClientRects()].some(intersectsWords)) return null;
        const paint = getComputedStyle(other);
        if (generated(other) || paint.boxShadow !== 'none' || paint.textShadow !== 'none'
            || paint.filter !== 'none' || paint.outlineStyle !== 'none' || parseFloat(paint.webkitTextStrokeWidth) > 0) return null;
        const range = document.createRange();
        for (const child of other.childNodes) {
          if (child.nodeType !== Node.TEXT_NODE || !child.textContent.trim()) continue;
          range.selectNodeContents(child);
          if ([...range.getClientRects()].some(intersectsWords)) return null;
        }
      }
      const background = luminance(backing);
      return {contrast_background:backing, resolved_contrast:
        (Math.max(foreground, background) + .05) / (Math.min(foreground, background) + .05)};
    }
    let textNode = 0;
    for (let n; (n = tree.nextNode());) {
      const sourceNode = window.perceptCsvSources?.id(n) ?? textNode;
      textNode++;
      const el = n.parentElement;
      if (el.closest('script, style, noscript') || el.getAttribute('aria-hidden') === 'true') continue;
      if (wholePage && el.closest('title, template, option')) continue;
      if (el.checkVisibility && !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
      const style = getComputedStyle(el);
      if (style.visibility !== 'visible' || +style.opacity === 0) continue;
      const clip = horizontalClip(el);
      let segment = [];
      const flush = () => {
        if (segment.length) {
          const contrast = contrastSelector && el.closest(contrastSelector) ? solidContrast(el, style, segment) : null;
          text.push({source_node:sourceNode, font_css_px:parseFloat(style.fontSize),
            fg:style.color, own_bg:style.backgroundColor, resolved_contrast:null, ...contrast, words:segment});
        }
        segment = [];
      };
      let wordIndex = 0;
      for (const word of n.textContent.matchAll(/\S+/gu)) {
        // Keep original positions across clipping and line wraps for the private evaluator.
        const sourceIndex = wordIndex++;
        const range = document.createRange();
        range.setStart(n, word.index);
        range.setEnd(n, word.index + word[0].length);
        const rs = [...range.getClientRects()];
        if (rs.length !== 1 || !inside(rs[0])) { flush(); continue; }
        const r = rs[0];
        if (painted && r.right > painted.left && r.left < painted.right
            && r.bottom > painted.top && r.top < painted.bottom) { flush(); continue; }
        // An overflow clip can truncate a word while its centre still hits. Only probe
        // ends that cross a possible clip: intact inline boundaries can hit the parent.
        const inset = Math.min(0.5, r.width / 4);
        const midline = r.y + r.height / 2;
        const hit = x => el.contains(visualHit(x, midline));
        if (!hit(r.x + r.width / 2) || (r.left + inset < clip.left && !hit(r.left + inset))
            || (r.right - inset > clip.right && !hit(r.right - inset))
            || floatingCover(el, r.left + inset, midline)
            || floatingCover(el, r.right - inset, midline)) { flush(); continue; }
        if (segment.length && Math.abs(segment.at(-1).box.y - r.y) > 4) flush();
        segment.push({text:word[0], box:rect(r), source_index:sourceIndex});
      }
      flush();
    }
    // The keyboard fixture uses an opaque solid inset outline on focus-visible.
    // Retain hit-tested samples of that outline so projection can clip the cue to
    // the current aperture. Other focus styles need their own measurement.
    function outlinePoints(el, r) {
      if (el !== document.activeElement || !el.matches(':focus-visible')
          || !el.checkVisibility({opacityProperty:true, visibilityProperty:true})) return [];
      const style = getComputedStyle(el);
      const width = parseFloat(style.outlineWidth);
      const inset = -parseFloat(style.outlineOffset) - width / 2;
      if (style.outlineStyle !== 'solid' || width <= 0 || inset <= 0
          || 2 * inset >= Math.min(r.width, r.height)
          || !/^rgb\([\d., %]+\)$/.test(style.outlineColor)) return [];
      const points = [];
      for (const fraction of [0.25, 0.5, 0.75]) {
        const x = r.left + fraction * r.width, y = r.top + fraction * r.height;
        points.push({x, y:r.top + inset}, {x, y:r.bottom - inset},
          {x:r.left + inset, y}, {x:r.right - inset, y});
      }
      return points.filter(({x,y}) => el.contains(visualHit(x,y)));
    }
    let focus = null;
    const controls = [...document.querySelectorAll(wholePage ? pageControls : 'button, summary')].filter(b => {
      if (wholePage && (!root.contains(b) || !b.checkVisibility({opacityProperty:true, visibilityProperty:true}))) return false;
      if ((keyboard || document.querySelector('dialog[open]')) && !root.contains(b)) return false;
      const r = b.getBoundingClientRect();
      if (!inside(r)) return false;
      return b.contains(visualHit(r.x+r.width/2,r.y+r.height/2));
    }).map(b => {
      const bounds = b.getBoundingClientRect();
      const control = {bounds:rect(bounds), label:(b.innerText ?? b.textContent).trim(),
        disabled:!!b.disabled || wholePage && b.getAttribute('aria-disabled') === 'true', ...controlIdentity(b)};
      if (keyboard && !control.disabled) {
        const points = outlinePoints(b, bounds);
        if (points.length) {
          control.focused = true;
          control.focus_points = points;
          focus = b;
        }
      }
      return control;
    });
    for (const field of entry ? root.querySelectorAll(fieldSelector) : []) {
      const bounds = field.getBoundingClientRect();
      const style = getComputedStyle(field);
      const hit = (x,y) => visualHit(x,y) === field;
      if (inside(bounds) && hit(bounds.x + bounds.width/2, bounds.y + bounds.height/2)) {
        const points = keyboard ? outlinePoints(field, bounds) : [];
        const focused = keyboard ? points.length > 0
          : document.activeElement === field && field.matches(':focus-visible') && (wholePage || style.boxShadow !== 'none');
        controls.push({bounds:rect(bounds), label:'', disabled:field.disabled, text_entry:true, focused, ...controlIdentity(field),
          ...(keyboard ? {focus_points:points} : {})});
        if (focused && !field.disabled) focus = field;
        // Input placeholders have no text nodes. Estimate the visible, single-line
        // placeholder's CSS bounds from its font, field padding and canvas metrics.
        const placeholder = getComputedStyle(field, '::placeholder');
        if (field.matches(':placeholder-shown') && placeholder.visibility === 'visible' && +placeholder.opacity > 0) {
          const paint = document.createElement('canvas').getContext('2d');
          paint.font = `${placeholder.fontWeight} ${placeholder.fontSize} ${placeholder.fontFamily}`;
          const row = paint.measureText(field.placeholder);
          const start = bounds.left + parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
          const end = bounds.right - parseFloat(style.borderRightWidth) - parseFloat(style.paddingRight);
          const height = row.fontBoundingBoxAscent + row.fontBoundingBoxDescent;
          const y = bounds.top + (bounds.height-height)/2;
          const words = [];
          for (const word of field.placeholder.matchAll(/\S+/gu)) {
            const x = start + paint.measureText(field.placeholder.slice(0, word.index)).width;
            const width = paint.measureText(word[0]).width;
            if (x + width <= end && hit(x + width/2, y + height/2)) words.push({text:word[0], box:{x,y,width,height}});
          }
          if (words.length) text.push({font_css_px:parseFloat(placeholder.fontSize), fg:placeholder.color,
            own_bg:style.backgroundColor, resolved_contrast:null, words});
        }
      }
    }
    const scene = {width:innerWidth, height:innerHeight, dpr:devicePixelRatio,
      scope:root.tagName === 'DIALOG' ? 'open dialog' : 'main', text, controls};
    if (window.perceptCsvSources) scene.csv_template_sources = window.perceptCsvSources.templateSourceIds(root);
    return retainFocus ? {scene, focus} : scene;
  };
  const options = {entry, keyboard, retainFocus, fieldSelector, contrastSelector, foregroundSelector,
    wholePage, pageControls:PAGE_CONTROLS};
  if (!retainFocus) return page.evaluate(sample, options);
  const observed = await page.evaluateHandle(sample, options);
  let sceneHandle;
  try {
    sceneHandle = await observed.getProperty('scene');
    const scene = await sceneHandle.jsonValue();
    const focusHandle = await observed.getProperty('focus');
    const field = focusHandle.asElement();
    if (!field) await focusHandle.dispose();
    return {scene, field};
  } finally {
    await sceneHandle?.dispose();
    await observed.dispose();
  }
}

// The saved handle belongs to the capture that produced the projected focus.
// Playwright's page keyboard dispatch preserves native traversal and scrolling.
// Never focus a locator (which would silently move focus to a stale target).
async function pressKey(page, chord, field, scene, {entry = false} = {}) {
  if (!['Tab', 'Shift+Tab', 'Escape', 'Enter', 'Space'].includes(chord)) return false;
  const fresh = await snapshot(page, {keyboard:true, retainFocus:true, entry});
  let guard;
  try {
    if (JSON.stringify(fresh.scene) !== JSON.stringify(scene)) return false;
    if (chord === 'Enter' || chord === 'Space') {
      if (!field || !fresh.field || !await field.evaluate((saved, current) => saved === current, fresh.field)) {
        return false;
      }
      // A focus change between preflight and native keydown (or Space keyup)
      // must not activate a different control. Keep this guard in the fixture
      // for this key only. Enter may legitimately move focus on keydown.
      guard = await field.evaluateHandle((target, code) => {
        let stale = false;
        function check(event) {
          if (event.code !== code || (event.type === 'keyup' && code === 'Enter')) return;
          if (document.activeElement !== target || event.target !== target || !target.matches(':focus-visible')) {
            stale = true;
          }
          if (stale) {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }
        window.addEventListener('keydown', check, true);
        window.addEventListener('keyup', check, true);
        return {
          accepted:() => !stale,
          dispose:() => {
            window.removeEventListener('keydown', check, true);
            window.removeEventListener('keyup', check, true);
          },
        };
      }, chord);
    }
    await page.keyboard.press(chord);
    return !guard || await guard.evaluate(g => g.accepted());
  } finally {
    try {
      if (guard) await guard.evaluate(g => g.dispose());
    } finally {
      await guard?.dispose();
      await fresh.field?.dispose();
    }
  }
}

// Select the current editable field's contents, or insert at its native selection.
// Retain the observed node throughout the input. Re-resolving a locator could
// send a queued edit to a replacement field that occupies the same pixels.
async function editFocusedField(page, field, operation, text, scene = null, captureOptions = {}) {
  const stale = {accepted:false, changed:false};
  if (!field || !['select', 'insert'].includes(operation)) return stale;
  if (operation === 'insert' && (typeof text !== 'string' || !text.length || [...text].length > 64
      || /[\p{C}\p{Z}]/u.test(text.replaceAll(' ', '')))) return stale;
  if (scene) {
    const fresh = await snapshot(page, {...captureOptions, entry:true, retainFocus:true});
    try {
      if (!fresh.field || JSON.stringify(fresh.scene) !== JSON.stringify(scene)
          || !await field.evaluate((old, now) => old === now, fresh.field)) return stale;
    } finally {
      await fresh.field?.dispose();
    }
  }
  const guard = await field.evaluateHandle((target, operation) => {
    const eligible = () => target.matches('input[type=search]') && target.isConnected && !target.disabled && !target.readOnly
      && target === document.activeElement && target.matches(':focus-visible')
      && target.closest('dialog') === [...document.querySelectorAll('dialog[open]')].at(-1);
    if (!eligible()) return null;
    const value = target.value, start = target.selectionStart, end = target.selectionEnd;
    let accepted = false;
    const eventName = operation === 'select' ? 'keydown' : 'beforeinput';
    const check = event => {
      if (!eligible() || event.target !== target) {
        event.preventDefault();
        event.stopImmediatePropagation();
      } else if (eventName === 'beforeinput' || (event.ctrlKey && event.code === 'KeyA')) {
        accepted = true;
      }
    };
    window.addEventListener(eventName, check, true);
    return {
      finish:() => ({
        accepted,
        changed:accepted && (operation === 'select'
          ? target.selectionStart === 0 && target.selectionEnd === target.value.length
            && (start !== target.selectionStart || end !== target.selectionEnd)
          : value !== target.value),
        value:target.value,
      }),
      dispose:() => window.removeEventListener(eventName, check, true),
    };
  }, operation);
  try {
    if (!await guard.evaluate(g => Boolean(g))) return stale;
    if (operation === 'select') await page.keyboard.press('Control+a');
    else await page.keyboard.insertText(text);
    return await guard.evaluate(g => g.finish());
  } finally {
    try { await guard.evaluate(g => g?.dispose()); }
    finally { await guard.dispose(); }
  }
}

function editorState(page) {
  return page.evaluate(() => ({
    title: editor.title ?? document.querySelector('#main input[type=text]')?.value ?? null,
    lists: JSON.parse(JSON.stringify(editor.lists)),
    saving: !!editor.saving,
    dialog_open: !!document.querySelector('dialog[open]'),
  }));
}

async function positionUndo(page, layout) {
  const undo = page.locator('.bar-undo');
  const before = await undo.boundingBox();
  assert(before, 'Undo has no layout geometry');
  if (layout === 'row-undo') {
    const gap = 8;
    const placement = await undo.evaluate((button, gap) => {
      const commander = editor.lists.Commander[0];
      const row = [...document.querySelectorAll('.edit-row[data-uid]')]
        .find(candidate => candidate.dataset.uid === String(commander.uid));
      const anchor = row?.querySelector('.edit-card');
      if (!anchor || anchor.querySelector('.nm-text')?.textContent.trim() !== commander.name) {
        throw new Error('Could not locate the newly added Marwyn row');
      }
      const box = node => {
        const {x, y, width, height} = node.getBoundingClientRect();
        return {x, y, width, height};
      };
      const original = box(button);
      // The retained handler checks that Undo still belongs to the editor bar.
      // Reserve space at the right of the name and visually move the same button.
      anchor.style.marginRight = `${original.width + gap}px`;
      const target = box(anchor);
      const x = target.x + target.width + gap;
      const y = target.y + (target.height - original.height) / 2;
      button.style.position = 'relative';
      button.style.zIndex = '3';
      button.style.transform = `translate(${x - original.x}px, ${y - original.y}px)`;
      const hit = document.elementFromPoint(x + original.width / 2, y + original.height / 2);
      return {row:box(row), anchor:target, retained:editor.dom.barParts.undo === button,
        hittable:button.contains(hit), label:button.innerText.trim()};
    }, gap);
    const after = await undo.boundingBox();
    const {row, anchor, retained, hittable, label} = placement;
    assert(after && retained && hittable && label === 'Undo', 'Row Undo must retain its original, hittable control');
    assert(Math.abs(after.width - before.width) < 1 && Math.abs(after.height - before.height) < 1,
      'Row Undo must retain its original dimensions');
    const adjacent = Math.abs(after.x - (anchor.x + anchor.width + gap)) < 1
      && Math.abs(after.y + after.height / 2 - (anchor.y + anchor.height / 2)) < 1
      && after.x + after.width <= row.x + row.width + 1 && after.y >= row.y - 1
      && after.y + after.height <= row.y + row.height + 1;
    assert(adjacent, 'Undo does not fit next to the Marwyn name in its row');
    return {before, after, row, anchor, adjacent};
  }
  if (layout === 'raised-undo') {
    await undo.evaluate(el => {
      el.style.position = 'relative';
      el.style.zIndex = '3';
      el.style.transform = 'translateY(-300px)';
    });
  }
  const after = await undo.boundingBox();
  assert(after && Math.abs(after.y - before.y + (layout === 'raised-undo' ? 300 : 0)) < 1);
  assert(Math.abs(after.x - before.x) < 1 && Math.abs(after.width - before.width) < 1);
  return {before, after};
}

async function previewRendering(page, name, applyText) {
  const scale = name === 'enlarged' ? ENLARGED_TEXT_SCALE : 1;
  const measurements = await page.evaluate(applyText => {
    const root = document.documentElement;
    const dialog = [...document.querySelectorAll('dialog[open]')].at(-1);
    const apply = [...dialog.querySelectorAll('button')].find(node => node.textContent === applyText);
    const slots = dialog.querySelector('[role=status]');
    const explanation = [...dialog.querySelectorAll('p')]
      .find(node => node.textContent.startsWith('Picks fill missing roles'));
    const label = (node, phrase = node.textContent) => {
      const text = node.firstChild;
      // An unbreakable count uses two NBSPs. Their UTF-16 offsets match the ordinary spaces.
      const start = text?.textContent.replaceAll('\u00a0', ' ').indexOf(phrase.replaceAll('\u00a0', ' ')) ?? -1;
      if (text?.nodeType !== Node.TEXT_NODE || start < 0) throw new Error(`Missing rendering label: ${phrase}`);
      const range = document.createRange();
      range.setStart(text, start);
      range.setEnd(text, start + phrase.length);
      const rects = [...range.getClientRects()].filter(box => box.width > 0 && box.height > 0);
      const bounds = range.getBoundingClientRect();
      const clip = {left:0, top:0, right:innerWidth, bottom:innerHeight};
      for (let parent = node; parent && parent !== root; parent = parent.parentElement) {
        const style = getComputedStyle(parent);
        const box = parent.getBoundingClientRect();
        const left = box.left + parent.clientLeft, top = box.top + parent.clientTop;
        if (style.overflowX !== 'visible') {
          clip.left = Math.max(clip.left, left);
          clip.right = Math.min(clip.right, left + parent.clientWidth);
        }
        if (style.overflowY !== 'visible') {
          clip.top = Math.max(clip.top, top);
          clip.bottom = Math.min(clip.bottom, top + parent.clientHeight);
        }
      }
      const clipped = !rects.length || rects.some(box => box.left < clip.left - .5 || box.right > clip.right + .5
        || box.top < clip.top - .5 || box.bottom > clip.bottom + .5);
      return {font_css_px:parseFloat(getComputedStyle(node).fontSize),
        bounds:{x:bounds.x,y:bounds.y,width:bounds.width,height:bounds.height},
        lines:new Set(rects.map(box => box.y)).size, clipped};
    };
    const sample = () => ({viewport:{width:innerWidth,height:innerHeight,dpr:devicePixelRatio},
      root_font_css_px:parseFloat(getComputedStyle(root).fontSize),
      labels:{apply:label(apply), slots:label(slots, '98 open slots'), explanation:label(explanation)}});
    const actual = sample();
    if (!root.style.fontSize) return {default:actual, actual};
    const previous = root.style.fontSize;
    root.style.removeProperty('font-size');
    try {
      return {default:sample(), actual};
    } finally {
      root.style.fontSize = previous;
    }
  }, applyText);
  const {default:baseline, actual} = measurements;
  const scaled = (original, current) => original > 0 && Math.abs(current - original * scale) < .05;
  const qualified = JSON.stringify(baseline.viewport) === JSON.stringify(actual.viewport)
    && scaled(baseline.root_font_css_px, actual.root_font_css_px)
    && Object.entries(baseline.labels).every(([key, label]) => scaled(label.font_css_px, actual.labels[key].font_css_px));
  return {name, scale, ...measurements, qualified};
}

async function prepareRendering(page, rendering) {
  if (rendering === 'enlarged') {
    await page.evaluate(scale => {
      document.documentElement.style.fontSize = `${scale * 100}%`;
    }, ENLARGED_TEXT_SCALE);
  }
  await page.evaluate(() => document.fonts.ready);
}

function saveStart(review, scene) {
  fs.writeFileSync(path.join(review.out, 'suite-start.json'), JSON.stringify(scene,null,2)+'\n', {flag:'wx'});
}

function undoPlacementProof(measured, requested) {
  const {before, after} = measured;
  const near = (left, right) => Math.abs(left - right) < 1;
  const unchanged = ['x','y','width','height'].every(key => near(before[key],after[key]));
  const raised = near(before.x, after.x) && near(before.y - 300, after.y)
    && near(before.width, after.width) && near(before.height, after.height);
  const qualified = requested === 'native' ? unchanged
    : requested === 'row-undo' ? measured.adjacent === true && !unchanged : raised;
  return {...measured, layout:requested, qualified, restored:true,
    reason:qualified ? null : unchanged ? 'requested-placement-absent' : 'unexpected-placement'};
}

async function wheel(page, {x,y,dx,dy}) {
  // Track the actual wheel target's ancestor chain, including a nested sheet.
  // Neither the ancestor identity nor its offsets are returned to the actor.
  await page.mouse.move(x,y);
  const chain = await page.evaluateHandle(({x,y}) => {
    const nodes = new Set([document.scrollingElement]);
    for (let el = document.elementFromPoint(x,y); el; el = el.parentElement) nodes.add(el);
    return [...nodes].filter(Boolean);
  }, {x,y});
  try {
    const offsets = () => chain.evaluate(nodes => JSON.stringify(nodes.map(el => [el.scrollLeft,el.scrollTop])));
    const beforeOffsets = await offsets();
    await page.mouse.wheel(dx,dy);
    const start = Date.now();
    let previous = beforeOffsets, current, stable = 0;
    do {
      await new Promise(resolve => setTimeout(resolve, 25));
      current = await offsets();
      stable = current === previous ? stable + 1 : 0;
      previous = current;
    } while (Date.now()-start < 360 && (Date.now()-start < 100 || stable < 3));
    return beforeOffsets !== current;
  } finally {
    await chain.dispose();
  }
}

async function policyRun(review, page, mode, hooks) {
  if (process.env.PERCEPT_SEARCH_CASE && ['marwyn', 'commander-entry'].includes(review.report.task)) {
    review.report.search_condition = await require('./heldback_distractor.cjs').qualify(
      page, process.env.PERCEPT_SEARCH_CASE, snapshot);
  }
  const strategy = process.env.PERCEPT_SCAN_STRATEGY || 'coverage';
  const env = {...process.env, PYTHONUTF8:'1'};
  // The policy process is told the task, profile and search, never the chosen fixture placement.
  delete env.PERCEPT_LAYOUT;
  delete env.PERCEPT_FIXTURE_LAYOUT;
  delete env.PERCEPT_INERT_SECONDARY;
  delete env.PERCEPT_RENDERING;
  delete env.PERCEPT_DRAFT_WRAP;
  delete env.PERCEPT_APPLY_LABEL;
  delete env.PERCEPT_COUNT_PLACEMENT;
  delete env.PERCEPT_RECOVERY_CONDITION;
  delete env.PERCEPT_OMIT_RESUME_PLACEMENT;
  delete env.PERCEPT_PENDING_SCHEDULE;
  delete env.PERCEPT_PENDING_CHECKPOINTS;
  delete env.PYTHONPATH;
  delete env.PYTHONNOUSERSITE;
  const keyboardPolicy = hooks.fieldLabels ? 'percept.commander_field_policy' : 'percept.commander_keyboard_policy';
  const broker = hooks.keyboard ? [keyboardPolicy, mode, ...(hooks.obscured ? ['--probe-obscured'] : [])]
    : process.env.PERCEPT_CONFORMANCE === '1'
    ? ['percept.conformance_policy', '--app', 'decklab', '--task', review.report.task,
       '--profile', mode, '--scan-strategy', strategy]
    : ['percept.browser_policy', mode, review.report.task === 'undo-routes' ? 'marwyn' : review.report.task, strategy];
  if (hooks.recovery) broker.push('--resume-notices');
  const child = spawn(process.env.PERCEPT_PYTHON, ['-m', ...broker], {
    cwd:process.env.PERCEPT_ROOT, env, stdio:['pipe','pipe','pipe'], windowsHide:true,
  });
  const exited = new Promise(resolve => {
    child.once('error', () => resolve(-1));
    child.once('close', code => resolve(code));
  });
  let childError = '';
  child.stderr.setEncoding('utf8');
  child.stderr.on('data', d => { childError = (childError+d).slice(-1600); });
  child.stdin.on('error', () => {});
  const rl = createInterface(child.stdout);
  const timeout = Number(process.env.PERCEPT_POLICY_TIMEOUT_MS || 50000);
  const timer = setTimeout(() => child.kill(), timeout);
  let result = null, current = null, field = null;
  let n = 0, clicksSent = 0;
  const reply = (v) => child.stdin.write(JSON.stringify({ok:true,value:v})+'\n');
  const capture = async () => {
    if (!hooks.typed && !hooks.keyboard) return snapshot(page);
    await field?.dispose();
    field = null;
    const observed = await snapshot(page, {entry:true, keyboard:!!hooks.keyboard, retainFocus:true});
    field = observed.field;
    return observed.scene;
  };
  try {
    for await (const line of rl) {
      review.checkCancelled();
      assert(++n <= 125 && line.length < 1_500_000, 'Policy protocol limit');
      const req = JSON.parse(line);
      if (req.operation === 'capture') {
        current = await capture();
        reply(current);
      } else if (req.operation === 'pending_wait' && hooks.pendingWait) {
        await hooks.pendingWait(req.duration_ms);
        const next = await capture();
        const changed = JSON.stringify(next) !== JSON.stringify(current);
        current = next;
        reply({changed, scene:current});
      } else if (req.operation === 'key' && hooks.keyboard) {
        const accepted = await hooks.key(req.chord, field, current);
        const next = await capture();
        const changed = JSON.stringify(next) !== JSON.stringify(current);
        current = next;
        reply({accepted, changed, scene:current});
      } else if (req.operation === 'type_text' || (hooks.selectAll && req.operation === 'key' && req.chord === 'Control+A')) {
        const op = req.operation === 'key' ? 'select' : 'insert';
        const edited = hooks.fieldLabels ? await hooks.insert(req.text, field, current)
          : await editFocusedField(page, hooks.typed && field, op, req.text, hooks.selectAll ? current : null);
        if (edited.changed && op === 'insert') await hooks.typed?.(edited.value);
        current = await capture();
        reply({accepted:edited.accepted, changed:edited.changed, scene:current});
      } else if (req.operation === 'click' || req.operation === 'scroll') {
        assert(!hooks.keyboard, 'Keyboard episodes accept only native key input');
        assert(Number.isFinite(req.x) && Number.isFinite(req.y) && current
          && req.x >= 0 && req.y >= 0 && req.x < current.width && req.y < current.height);
        let moved = false;
        if (req.operation === 'click') {
          await hooks.beforeClick?.(req);
          await page.mouse.click(req.x,req.y);
          clicksSent++;
          await hooks.clicked?.(current, {x:req.x, y:req.y});
        } else {
          assert(hooks.allowScroll && [req.dx, req.dy].every(d => Number.isFinite(d) && Math.abs(d) <= 1500)
            && (req.dx || req.dy), 'Unsupported wheel command');
          moved = await wheel(page, req);
        }
        const next = await capture();
        const changed = JSON.stringify(next) !== JSON.stringify(current);
        current = next;
        reply({changed, moved, scene:next});
      } else if (req.operation === 'evaluate') {
        reply(await hooks.evaluate(req, current));
      } else if (req.operation === 'finish') {
        assert.equal(req.scan_strategy, strategy, 'Policy reported a different scan strategy');
        result = req.result;
        if (env.PERCEPT_DRAFT_READER) {
          assert.equal(result.draft_reader, env.PERCEPT_DRAFT_READER, 'Policy ran a different draft reader');
        }
        child.stdin.end();
        break;
      } else throw new Error('Unknown policy transport request');
    }
    assert.equal(await exited, 0, 'Policy runner exited without success: '+childError);
    assert(result, 'Policy trace was not returned');
    if (review.report.search_condition) {
      await require('./heldback_distractor.cjs').finish(page, review.report.search_condition, clicksSent);
    }
    fs.writeFileSync(path.join(review.out,'policy-trace.json'), JSON.stringify(result,null,2)+'\n', {flag:'wx'});
    return {...result.external, profile:mode, scan_strategy:strategy,
      ...(env.PERCEPT_DRAFT_READER ? {draft_reader:result.draft_reader} : {}),
      evaluation:result.evaluation, metrics:result.metrics};
  } finally {
    clearTimeout(timer);
    rl.close();
    if (child.exitCode === null) child.kill();
    await exited;
    await field?.dispose();
  }
}

const DISCOVERY_INVENTORY = [
  {name:'Marwyn, the Nurturer', free:1, incoming:0, canLead:true, colours:['G'], role:'Ramp'},
  {name:'Llanowar Elves', free:1, incoming:0, canLead:false, colours:['G'], role:'Ramp'},
];
const DRAFT_ROLE_TARGETS = [['Ramp',10], ['Card advantage',12], ['Targeted disruption',12], ['Mass disruption',6]];
const normalizedName = name => name.trim().replace(/\s+/gu, ' ').toLowerCase();
const inventoryFace = ({name, free, incoming}) => ({name, free, incoming, card:null});

function discoveryInventory(cards = DISCOVERY_INVENTORY) {
  const leaders = cards.filter(card => card.canLead && card.free > 0);
  const eligible = leader => cards.filter(card => card !== leader && card.free > 0
    && card.colours.every(colour => leader.colours.includes(colour)));
  const categoriesFor = cards => DRAFT_ROLE_TARGETS.map(([label,target]) => {
    const available = cards.filter(card => card.role === label).map(inventoryFace);
    const count = available.length;
    return {label, target, count, in_coverage:true, short: count < target, cards:available};
  });
  const search = query => leaders.filter(card => normalizedName(card.name).includes(normalizedName(query)))
    .map(leader => {
      const cards = eligible(leader);
      const categories = categoriesFor(cards);
      const covered = categories.reduce((sum, row) => sum + Math.min(row.count,row.target), 0);
      const of = categories.reduce((sum, row) => sum + row.target, 0);
      return {name:leader.name, names:[leader.name], faces:[inventoryFace(leader)], colours:leader.colours,
        kind:'single', cards:cards.length, lands:0, categories, covered, of, share:covered/of,
        short:categories.filter(row => row.short).map(row => row.label)};
    });
  const detail = name => {
    const leader = leaders.find(card => normalizedName(card.name) === normalizedName(name));
    if (leader) return {names:[leader.name], faces:[inventoryFace(leader)], categories:categoriesFor(eligible(leader))};
    return null;
  };
  const draft = request => {
    const leader = leaders.find(card => normalizedName(card.name) === normalizedName(request.name || ''));
    if (!leader || request.partner) return null;
    const cards = eligible(leader);
    const picks = cards.map(card => ({name:card.name, quantity:card.free, reason:'Provides ramp'}));
    const picked = picks.reduce((sum,row) => sum + row.quantity, 0);
    const target = 99, open_lands = 38;
    return {commanders:[inventoryFace(leader)], picks, picked, target, open_slots:target-picked,
      open_lands, open_spells:target-picked-open_lands, roles:categoriesFor([leader,...cards]),
      mana_sources:leader.colours.map(colour => ({colour, count:0})), incoming:[]};
  };
  return {search,detail,draft};
}

async function installDiscoveryFixture(page, report, extraLeader) {
  const cards = extraLeader ? [...DISCOVERY_INVENTORY, extraLeader] : DISCOVERY_INVENTORY;
  const inventory = discoveryInventory(cards);
  const [leader, pick] = DISCOVERY_INVENTORY;
  const candidates = [' mArWyN  ','wyn','the   Nur'].map(query => inventory.search(query));
  assert.deepEqual(inventory.search('').map(row => row.name), cards.filter(card => card.canLead).map(card => card.name));
  assert(candidates.every(rows => rows.length === 1 && rows[0].name === leader.name));
  assert.deepEqual(inventory.search('Llanowar'), []);
  assert.deepEqual(inventory.search('unmatched commander'), []);
  const [available] = inventory.detail(leader.name).categories[0].cards;
  assert.deepEqual(available, inventoryFace(pick));
  const draft = inventory.draft({name:leader.name});
  assert.deepEqual(draft.commanders, candidates[0][0].faces);
  assert.deepEqual(draft.picks.map(row => ({name:row.name, quantity:row.quantity})),
    [{name:available.name, quantity:available.free}]);
  assert.equal(draft.open_slots, 98);
  assert.equal(draft.open_lands + draft.open_spells, draft.open_slots);
  report.fixture = {inventory:cards, search:'case-insensitive normalized-name substring',
    commander:leader.name, pick:pick.name, expected_open_slots:draft.open_slots};
  report.milestones.inventory_responses_verified = true;
  const requests = report.commander_discovery_requests = [];
  await page.route(/\/api\/commanders\/candidates(?:\?.*)?$/, route => {
    assert.equal(route.request().method(), 'GET');
    const query = new URL(route.request().url()).searchParams.get('q') || '';
    const rows = inventory.search(query);
    requests.push({operation:'search', query, matches:rows.map(row => row.name)});
    return route.fulfill({json:{total:rows.length, candidates:rows}});
  });
  await page.route(/\/api\/commanders\/candidate(?:\?.*)?$/, route => {
    assert.equal(route.request().method(), 'GET');
    const params = new URL(route.request().url()).searchParams;
    const candidate = params.has('partner') ? null : inventory.detail(params.get('name') || '');
    requests.push({operation:'detail', candidate:candidate?.names[0] || null});
    return candidate ? route.fulfill({json:candidate}) : route.fulfill({status:404,json:{error:'Unknown commander'}});
  });
  await page.route('**/api/commanders/draft', route => {
    assert.equal(route.request().method(), 'POST');
    const draft = inventory.draft(route.request().postDataJSON());
    requests.push({operation:'draft', candidate:draft?.commanders[0].name || null});
    return draft ? route.fulfill({json:draft}) : route.fulfill({status:404,json:{error:'Unknown commander'}});
  });
  return {leader,pick,requests};
}

async function settleCommanderDialog(page) {
  await page.waitForFunction(titles => ![...document.querySelectorAll('dialog[open] [role=status]')]
    .some(el => titles.includes(el.textContent.trim())), COMMANDER_DRAFT_TITLES, {timeout:2500});
}

function marwynHooks(review, page, before, capture, undoLayout, discovery = null, recovery = null, routes = null) {
  let applied = false;
  let preview = false, undoActivated = false, createActivated = false;
  let buildTarget = false, openedOptions = false;
  const hooks = {
    recovery,
    async clicked(_before, point) {
      if (recovery) await recovery.afterClick();
      if (discovery) {
        await settleCommanderDialog(page);
        if (buildTarget) {
          openedOptions ||= await page.locator('dialog[open]').getByRole('button',
            {name:'Find commanders', exact:true}).isVisible();
        }
        if (!preview && discovery.requests.some(row => row.operation === 'draft' && row.candidate)) {
          const shot = await capture('preview');
          preview = true;
          const text = shot.text.flatMap(line => line.words.map(w => w.text)).join(' ');
          if (/\b98 open slots\b/.test(text)) review.report.milestones.open_slots_observed = 98;
        }
      }
      const state = await editorState(page);
      if (routes) await routes.clicked(point, applied && JSON.stringify(state) === JSON.stringify(before));
      if (!applied && state.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
        && state.lists.Deck?.[0]?.name === 'Llanowar Elves' && !state.dialog_open
        && (!discovery || (state.lists.Commander[0].qty === 1 && state.lists.Deck[0].qty === 1
          && Object.values(state.lists).flat().length === 2 && !state.saving))) {
        applied = true;
        review.report.undo_treatment = routes ? await routes.place(page) : await positionUndo(page, undoLayout);
        await capture('applied');
        if (recovery) {
          const sameDraft = async () => JSON.stringify(await editorState(page)) === JSON.stringify(state);
          await recovery.checkpoint(page, sameDraft, point);
        }
      }
    },
    async evaluate(req) {
      const after = await editorState(page);
      const restored = applied && JSON.stringify(before) === JSON.stringify(after)
        && (!discovery || undoActivated) && (!routes || routes.activation !== null);
      const answerCorrect = req.answers.slots === 98;
      const evidenceBacked = req.slots_supported === true;
      if (restored) await capture('restored');
      const discoveryChecks = discovery ? evaluateDiscovery(discovery,createActivated) : {};
      if (review.report.task === 'commander-entry') discoveryChecks.build_options_opened = openedOptions;
      return {applied, restored, answer_correct:answerCorrect, observed_answer_supported:evidenceBacked,
        ...discoveryChecks, verified_success:applied && restored && answerCorrect && evidenceBacked
          && Object.values(discoveryChecks).every(Boolean) && req.claimed_complete === true};
    }
  };
  if (discovery) {
    hooks.allowScroll = true;
    hooks.beforeClick = async ({x,y}) => {
      const target = await page.evaluate(({x,y}) => {
        const button = document.elementFromPoint(x,y)?.closest('button');
        if (button?.textContent === 'Build from my cards' &&
            (button.closest('.edit-start .actions') || button.previousElementSibling?.matches('.edit-head h1'))) {
          return 'build';
        }
        if (button?.matches('.bar-save')) return 'create';
        if (button?.matches('.bar-undo')) return 'undo';
        return null;
      }, {x,y});
      createActivated ||= target === 'create';
      undoActivated ||= applied && target === 'undo';
      buildTarget = target === 'build';
    };
    hooks.typed = async query => {
      discovery.requests.push({operation:'typed', query});
      await page.locator('dialog[open] .ccand-area > *').first().waitFor({state:'attached',timeout:2500});
    };
  }
  return hooks;
}

function evaluateDiscovery({leader, requests}, createActivated) {
  const typed = new Set();
  let searched = false, selected = false, requestedDraft = false;
  for (const row of requests) {
    if (row.operation === 'typed') typed.add(normalizedName(row.query));
    if (row.operation === 'search' && row.query && typed.has(normalizedName(row.query))
        && row.matches.includes(leader.name)) searched = true;
    if (row.operation === 'detail' && searched && row.candidate === leader.name) selected = true;
    if (row.operation === 'draft' && selected && row.candidate === leader.name) requestedDraft = true;
  }
  return {search_opportunity:requests.some(row => row.operation === 'search'),
    submitted_matching_search:searched, selected_commander:selected,
    requested_draft_for_selection:requestedDraft, create_not_activated:!createActivated};
}

function csvHooks(review, page, treatment) {
  let reachedImport = false;
  return {
    allowScroll:true,
    async clicked(before) {
      // A sheet can close before its replacement opens on popstate. Let that browser
      // handoff settle, but don't wait for a named task target or expose its state.
      if (before.scope === 'open dialog' && !await page.locator('dialog[open]').count()) {
        await page.locator('dialog[open]').first().waitFor({timeout:500})
          .catch(error => { if (error.name !== 'TimeoutError') throw error; });
      }
      reachedImport ||= await page.locator('dialog[open] details.col-import-help').count() === 1;
    },
    async evaluate(req, current) {
      const state = await treatment.status(page,req.csv_words);
      const {disclosureOpened, correctGuide, supported} = state;
      const templateVisible = correctGuide && state.templateVisible
        && current.controls.some(r => r.label === 'Download blank collection CSV' && !r.disabled);
      const setCode = req.answers.set_code === 'set code' && supported.set_code;
      const collector = req.answers.collector_number === 'collector number' && supported.collector_number;
      const template = req.answers.blank_template === true && supported.blank_template;
      if (correctGuide) {
        fs.writeFileSync(path.join(review.out,'csv-at-stop.json'),JSON.stringify(current,null,2)+'\n',{flag:'wx'});
      }
      return {guidance_opportunity:reachedImport || state.importSheetPresent,
        disclosure_opened:disclosureOpened, guidance_verified:correctGuide,
        set_code_supported:setCode, collector_number_supported:collector,
        template_visible:templateVisible, template_observation_supported:template,
        verified_success:correctGuide && setCode && collector && templateVisible && template && req.claimed_complete === true};
    }
  };
}

async function qualifyCsv(review, viewportWidth) {
  const treatment = require('./csv_treatment.cjs');
  const report = review.report;
  report.task = process.env.PERCEPT_TASK;
  const sheetStart = report.task === 'csv-guidance-sheet';
  report.layout = process.env.PERCEPT_LAYOUT || 'native';
  const fixtureLayout = process.env.PERCEPT_FIXTURE_LAYOUT || report.layout;
  const rendering = process.env.PERCEPT_RENDERING || 'default';
  report.mode = 'trusted scripted baseline; not a persona trial';
  report.page_errors = [];
  report.http_errors = [];
  const blocked = [], downloads = [];
  const empty = {space:'home',editable:true,total:0,page:1,pages:1,cards:[],
    sha256:'a'.repeat(64),warnings:[],filters:{},spaces:[{id:'home',name:'Home'}]};
  let collectionReads = 0;
  review.select('matt');
  const context = await review.context({width:viewportWidth,height:900,coarse:true,theme:'light',acceptDownloads:false});
  const page = await context.newPage();
  await treatment.install(page,fixtureLayout);
  review.observe(page,report.page_errors,report.http_errors);
  const fileChoosers = [];
  page.on('download', file => downloads.push(file.suggestedFilename()));
  page.on('filechooser', () => fileChoosers.push(true));
  page.on('request', request => {
    const endpoint = new URL(request.url()).pathname;
    if (!['GET','HEAD','OPTIONS'].includes(request.method()) &&
        !['/api/visit','/api/errors/report'].includes(endpoint)) blocked.push(endpoint);
  });
  await page.route('**/api/collection?*', route => {
    assert.equal(route.request().method(),'GET');
    collectionReads++;
    return route.fulfill({status:200,json:empty});
  });
  await page.goto(review.pageUrl('/#/collection','light'),{waitUntil:'domcontentloaded'});
  const add = page.getByRole('button',{name:'Add cards',exact:true});
  await add.waitFor();
  await page.getByText('No cards recorded yet.',{exact:false}).waitFor();
  await prepareRendering(page, rendering);
  const emptyText = await page.locator('#main').innerText();
  if (sheetStart) {
    const details = await treatment.openSheet(page);
    // Freeze the same protected, below-guide entry sheet before applying either placement.
    await details.evaluate(details => window.perceptCsvSources.placeTemplate(details, 'entry-template-below'));
    const start = await snapshot(page);
    saveStart(review, start);
    report.milestones = {sheet_start_verified:start.scope === 'open dialog'
      && await details.locator('summary').isVisible() && !await details.evaluate(details => details.open)};
    await details.evaluate((details, layout) => window.perceptCsvSources.placeTemplate(details, layout), fixtureLayout);
  } else {
    saveStart(review, await snapshot(page));
  }
  const mode = process.env.PERCEPT_POLICY;
  if (mode) {
    report.mode = 'live coordinate-only observation-policy trial';
    report.policy = await policyRun(review,page,mode,csvHooks(review,page,treatment));
    const sheet = page.locator('dialog[open]').last();
    if (await sheet.count()) {
      // Post-episode reset is never part of the actor's trace or proof.
      await sheet.getByRole('button',{name:/^(?:Cancel|Close)$/}).last().click({timeout:2500});
    }
  } else {
    if (!sheetStart) await treatment.openSheet(page);
    const sheet = page.locator('dialog[open]').last();
    assert.match(await sheet.innerText(), /name-only list[\s\S]+?set and number/);
    const disclosure = sheet.getByText('Where to export, or start a CSV',{exact:true});
    await disclosure.click();
    const template = sheet.getByRole('button',{name:'Download blank collection CSV',exact:true});
    await template.waitFor();
    assert((await treatment.status(page)).correctGuide);
    // Trusted qualification may scroll to capture; the download itself is never clicked.
    await template.scrollIntoViewIfNeeded();
    const captured = await snapshot(page);
    assert(captured.controls.some(r => r.label === 'Download blank collection CSV' && !r.disabled));
    fs.writeFileSync(path.join(review.out,'csv-template.json'),JSON.stringify(captured,null,2)+'\n',{flag:'wx'});
    await sheet.getByRole('button',{name:'Cancel',exact:true}).click();
    report.milestones = {...report.milestones, required_fields:['set code','collector number'],disclosure_opened:true,
      blank_template_visible:true};
  }
  await add.waitFor();
  await page.locator('dialog[open]').first().waitFor({state:'detached',timeout:2500});
  assert.equal(await page.locator('#main').innerText(),emptyText);
  // The episode is over. Open a new import sheet from the independently verified empty collection.
  const {rendering:measuredRendering, ...placement} = await treatment.prove(page,report.layout,rendering);
  report.treatment = {...placement, layout:report.layout};
  report.rendering = measuredRendering;
  assert.equal(await page.locator('#main').innerText(),emptyText);
  assert(collectionReads > 0);
  assert.deepEqual(blocked,[]);
  assert.deepEqual(downloads,[]);
  assert.deepEqual(fileChoosers,[]);
  assert.equal(report.page_errors.length,0);
  assert(!report.http_errors.some(row => row.category === 'unexpected_http_error'));
  report.milestones = {...report.milestones, empty_collection_verified:true,
    download_requested:false,file_picker_opened:false,no_persistent_write_requested:true};
}

async function openMarwynPreview(page, build, capture, name, phase) {
  await build.click();
  await page.getByRole('button', {name:'Find commanders', exact:true}).click();
  await page.getByRole('searchbox', {name:'Find a commander by name'}).fill('Marwyn');
  await page.locator('.pcov-pick').filter({hasText:name}).click();
  await page.getByRole('button', {name:'Build from cards free tonight', exact:true}).click();
  await page.getByText(/98 open slots/).waitFor();
  await page.getByText(/Provides ramp/).waitFor();
  const preview = await capture(phase);
  const lines = preview.text.map(line => line.words.map(w => w.text).join(' '));
  assert.match(lines.join(' '), /98 open slots/);
  return preview;
}

async function qualify(review) {
  const viewportWidth = Number(process.env.PERCEPT_VIEWPORT_WIDTH ?? 393);
  assert([375, 393].includes(viewportWidth), 'Unsupported DeckLab viewport width');
  if (['commander-keyboard','commander-field'].includes(process.env.PERCEPT_TASK)) {
    return require('./commander_keyboard_worker.cjs').qualify(review,
      {installDiscoveryFixture, editorState, snapshot, pressKey, editFocusedField, policyRun}, viewportWidth);
  }
  if (['csv-guidance', 'csv-template', 'csv-guidance-sheet'].includes(process.env.PERCEPT_TASK)) return qualifyCsv(review, viewportWidth);
  const task = process.env.PERCEPT_TASK;
  const entryComparison = task === 'commander-entry' || task === 'commander-sheet';
  const correction = task === 'commander-correction';
  const pending = task === 'commander-pending' ? require('./commander_pending.cjs') : null;
  const discovering = task === 'commander-discovery' || entryComparison || correction || !!pending;
  review.report.task = task || 'marwyn';
  const report = review.report;
  report.mode = 'trusted scripted baseline; not a persona trial';
  report.page_errors = [];
  report.http_errors = [];
  report.milestones = {};
  report.limits = ['Word-range midline sampling is not a full visibility proof',
    'Resolved contrast and assistive-technology experience are not measured',
    'Trusted setup and proof may use named locators; task clicks use supplied CSS coordinates'];
  review.select();
  const name = 'Marwyn, the Nurturer';
  const layout = process.env.PERCEPT_LAYOUT || 'native';
  const fixtureLayout = process.env.PERCEPT_FIXTURE_LAYOUT || layout;
  const applyLabelArm = process.env.PERCEPT_APPLY_LABEL;
  const countPlacement = process.env.PERCEPT_COUNT_PLACEMENT;
  const applyText = applyLabelArm === 'short' ? 'Apply' : 'Use this draft';
  const rendering = process.env.PERCEPT_RENDERING || 'default';
  report.layout = layout;
  const searchPlacement = discovering && !correction && !pending ? require('./commander_treatment.cjs') : null;
  const undoLayout = discovering ? 'native' : fixtureLayout;
  // The actor sees the projected scene. The original Undo and its handler remain in use.

  const face = {name, free:1, incoming:0, card:null};
  const pick = {name:'Llanowar Elves', quantity:1, reason:'Provides ramp'};
  const unexpectedWrites = [];
  const attemptedTelemetry = [];
  // DeckLab restores locally saved drafts on reload. The private oracle opens an
  // independently guarded context so an unfinished trial can retain its actual verdict.
  const openEditor = async (evidence, extraLeader) => {
    const context = await review.context({width:viewportWidth, height:852, coarse:true, theme:'light'});
    const page = await context.newPage();
    let readApplyLabel;
    review.observe(page, report.page_errors, report.http_errors);
    if (searchPlacement && !entryComparison) await searchPlacement.install(page,fixtureLayout);
    page.on('request', req => {
      const endpoint = new URL(req.url()).pathname;
      if (req.method() === 'POST' && ['/api/visit','/api/errors/report'].includes(endpoint)) {
        attemptedTelemetry.push(endpoint);
        return;  // independently corroborated by the fixture network report before qualification
      }
      const approved = ['GET', 'HEAD', 'OPTIONS'].includes(req.method()) ||
        (req.method() === 'POST' && ['/api/commanders/draft','/api/deck/check',
          '/api/deck/cuts','/api/deck/bracket-replacements','/api/goldfish/what-if'].includes(endpoint));
      if (!approved) unexpectedWrites.push({method:req.method(), endpoint});
    });
    const discovery = discovering ? await installDiscoveryFixture(page,evidence,extraLeader) : null;
    if (!discovery) {
      evidence.fixture = {commander:name, pick:pick.name, expected_open_slots:98};
      await page.route('**/api/commanders/candidates?*', route => {
        const found = new URL(route.request().url()).searchParams.get('q') === 'Marwyn';
        return route.fulfill({json:{total:found ? 1 : 0, candidates:found ? [{
          name, names:[name], faces:[face], kind:'single', cards:1, lands:0,
          categories:[], covered:1, of:40,
        }] : []}});
      });
      await page.route('**/api/commanders/candidate?*', route => route.fulfill({json:{categories:[]}}));
      await page.route('**/api/commanders/draft', route => {
        assert.equal(route.request().method(), 'POST');
        assert.equal(route.request().postDataJSON().name, name);
        return route.fulfill({json:{commanders:[face], picks:[pick], picked:1,
          target:99, open_slots:98, open_lands:38, open_spells:60, roles:[], mana_sources:[], incoming:[]}});
      });
    }
    const capture = async phase => {
      if (process.env.PERCEPT_DRAFT_WRAP && (phase === 'preview' || phase.endsWith('-preview'))) {
        const {applyDraftWrap} = require('./draft_wrap.cjs');
        if (countPlacement) {
          if (phase === 'preview' && rendering === 'default') {
            const untreated = await snapshot(page);
            fs.writeFileSync(path.join(review.out, 'untreated-preview.json'), JSON.stringify(untreated), {flag:'wx'});
          }
          readApplyLabel = await require('./apply_label.cjs').installApplyLabel(page, applyLabelArm);
          if (phase === 'preview') {
            const original = await snapshot(page);
            fs.writeFileSync(path.join(review.out, 'count-placement-original.json'), JSON.stringify(original), {flag:'wx'});
          }
          const placement = await require('./count_placement.cjs').placeCount(page, countPlacement, applyText, rendering);
          (report.count_placement ??= {})[phase] = placement;
          assert(placement.qualified, 'Draft status did not occupy the requested position beside Apply');
        }
        if (phase === 'preview') {
          const original = await snapshot(page);
          fs.writeFileSync(path.join(review.out, 'draft-wrap-original.json'), JSON.stringify(original), {flag:'wx'});
        }
        const measurement = await applyDraftWrap(page, process.env.PERCEPT_DRAFT_WRAP, rendering);
        (report.draft_wrap ??= {})[phase] = measurement;
        assert(measurement.qualified, 'Draft status line wrap did not match the requested treatment');
        if (applyLabelArm && !countPlacement) {
          readApplyLabel = await require('./apply_label.cjs').installApplyLabel(page, applyLabelArm);
        }
      }
      if (phase === 'preview' && !discovering) {
        report.rendering = await previewRendering(page, rendering, applyText);
        assert(report.rendering.qualified, `Could not verify ${rendering} text rendering`);
      }
      const data = await snapshot(page, {entry:discovering});
      assert.deepEqual([data.width, data.height, data.dpr], [viewportWidth, 852, 2],
        'Editor capture differs from the requested viewport');
      if (phase === 'applied' || phase === 'layout-proof-applied') {
        const control = data.controls.find(c => c.label === 'Undo' && !c.disabled);
        report.undo_box = control?.bounds || null;
        assert(control, 'Undo must remain visible after the layout treatment');
      }
      fs.writeFileSync(path.join(review.out, phase+'.json'), JSON.stringify(data,null,2)+'\n', {flag:'wx'});
      return data;
    };
    const clickCoordinate = async (shot, label) => {
      const matching = shot.controls.filter(c => c.label === label && !c.disabled);
      assert.equal(matching.length, 1, 'Expected a unique visible control for coordinate baseline');
      const b = matching[0].bounds;
      await page.mouse.click(b.x + b.width/2, b.y + b.height/2);
    };
    const applyAndRestore = async (preview, build, before, phasePrefix = '') => {
      await clickCoordinate(preview, 'Use this draft');
      await page.waitForFunction(() => editor.lists.Commander?.[0]?.name === 'Marwyn, the Nurturer'
        && editor.lists.Deck?.[0]?.name === 'Llanowar Elves' && !document.querySelector('dialog[open]'));
      const measured = await positionUndo(page, undoLayout);
      report.undo_treatment = measured;
      const applied = await capture(`${phasePrefix}applied`);
      await clickCoordinate(applied, 'Undo');
      await build.waitFor();
      assert.deepEqual(await editorState(page), before);
      await capture(`${phasePrefix}restored`);
      return measured;
    };
    await page.goto(review.pageUrl('#/new?kind=commander'));
    await prepareRendering(page, rendering);
    const build = page.getByRole('button', {name:'Build from my cards', exact:true});
    await build.waitFor();
    if (countPlacement) {
      // Loading the kept-draft record redraws Quick Edit's save menu. Settle the
      // empty fixture's record before either the policy or an Undo probe starts.
      await page.waitForFunction(() => editor.kept && !editor.kept.loading && !editor.kept.draft);
    }
    return {page, build, capture, applyAndRestore, discovery, readApplyLabel:() => readApplyLabel()};
  };
  try {
    const {page, build, capture, applyAndRestore, discovery, readApplyLabel} = await openEditor(report, pending?.extraLeader);
    const before = await editorState(page);
    const openProofEditor = async () => {
      await page.context().close();
      const evidence = {milestones:{}};
      const proof = await openEditor(evidence);
      assert.deepEqual(await editorState(proof.page), before);
      if (proof.discovery) report.private_proof_requests = proof.discovery.requests;
      return proof;
    };
    const mode = process.env.PERCEPT_POLICY;
    if (pending) {
      await pending.run(review, {page, build, discovery, before, layout, fixtureLayout, mode,
        openEditor, editorState, snapshot, saveStart, policyRun});
    } else if (correction) {
      await require('./commander_correction.cjs').run(review, {page, build, discovery, before, layout,
        fixtureLayout, rendering, mode, openEditor, editorState, snapshot, saveStart, policyRun});
    } else if (discovery) {
      assert(mode, 'Commander discovery requires a policy');
      assert(!before.saving && !before.dialog_open && Object.values(before.lists).every(list => list.length === 0));
      const emptyEditor = await capture('empty-editor');
      let livePlacement;
      if (entryComparison) {
        livePlacement = await searchPlacement.placeEntry(page, fixtureLayout);
      }
      if (task === 'commander-sheet') {
        await searchPlacement.openSheet(page);
        saveStart(review, await capture('search-sheet'));
        report.milestones.search_sheet_open_verified = true;
      } else {
        saveStart(review, emptyEditor);
      }
      report.milestones.empty_editor_verified = true;
      report.mode = 'live observation-policy trial with point and focused text input';
      report.policy = await policyRun(review,page,mode,marwynHooks(review,page,before,capture,undoLayout,discovery));
      const proof = await openProofEditor();
      const {rendering:measuredRendering, ...placement} = entryComparison
        ? await searchPlacement.proveEntry(proof.page,layout,fixtureLayout,rendering,livePlacement)
        : await searchPlacement.prove(proof.page,layout,rendering);
      report.rendering = measuredRendering;
      report.treatment = {...placement, layout};
      assert.deepEqual(await editorState(proof.page),before);
    } else {
      const preview = await openMarwynPreview(page, build, capture, name, 'preview');
      saveStart(review, preview);
      report.milestones.open_slots_observed = 98;
      if (task === 'status-contrast') {
        const {measure} = require('./status_contrast.cjs');
        report.mode = 'trusted capture of the preview for the offline status reader';
        report.limits = ['The status contrast measurement covers opaque text on a uniform backing.',
          'The policy reads the static preview after the disposable fixture closes.'];
        report.treatment = await measure(page, review.out, snapshot, layout, preview);
        const current = await editorState(page);
        assert.deepEqual(current, {...before, dialog_open:true});
        report.milestones.original_editor_preserved = true;
      } else if (task === 'undo-routes') {
        const {UndoRoutes, proveRoutes} = require('./decklab_undo_routes.cjs');
        const inert = process.env.PERCEPT_INERT_SECONDARY === '1';
        const routes = new UndoRoutes(fixtureLayout, inert);
        report.mode = 'live coordinate-only observation-policy trial';
        try {
          report.policy = await policyRun(review,page,mode,
            marwynHooks(review,page,before,capture,undoLayout,null,null,routes));
          if (applyLabelArm) report.apply_label = await readApplyLabel();
        } finally {
          assert(await routes.dispose(), 'Secondary Undo remained attached after the policy trial');
        }
        await page.context().close();
        const openProof = async () => {
          const proof = await openEditor({milestones:{}});
          assert.deepEqual(await editorState(proof.page), before);
          return proof;
        };
        const openPreview = (proof, phase) => openMarwynPreview(proof.page, proof.build, proof.capture, name, phase);
        const result = await proveRoutes({layout, actualLayout:fixtureLayout, inert, before, openProof,
          openPreview, editorState, trial:routes, applyText, observeApply:!!applyLabelArm});
        Object.assign(report, result);
        report.milestones.route_probes_verified = report.treatment.restored;
      } else if (mode) {
        report.mode = 'live coordinate-only observation-policy trial';
        let recovery = null;
        if (process.env.PERCEPT_RECOVERY_CONDITION) {
          const {RecoveryInterruption} = require('./recovery_interruption.cjs');
          recovery = new RecoveryInterruption(process.env.PERCEPT_RECOVERY_CONDITION, {
            omitPlacement:process.env.PERCEPT_OMIT_RESUME_PLACEMENT === '1',
          });
          await recovery.watchApply(page.getByRole('button', {name:'Use this draft', exact:true}));
          report.recovery_condition = recovery.proof;
        }
        report.policy = await policyRun(review,page,mode,marwynHooks(review,page,before,capture,undoLayout,null,recovery));
        const policyMeasurement = report.undo_treatment;
        const proof = await openProofEditor();
        const proofPreview = await openMarwynPreview(proof.page, proof.build, proof.capture, name, 'layout-proof-preview');
        const measured = await proof.applyAndRestore(proofPreview, proof.build, before, 'layout-proof-');
        report.treatment = undoPlacementProof(measured, layout);
        if (policyMeasurement) report.undo_treatment = policyMeasurement;
        report.undo_treatment_source = policyMeasurement ? 'policy-run' : 'post-policy-private-proof';
      } else {
        report.treatment = undoPlacementProof(await applyAndRestore(preview, build, before), layout);
        report.milestones.applied_privately_verified = true;
        report.milestones.original_editor_restored = true;
      }
    }
    assert.deepEqual(unexpectedWrites, []);
    const suppressed = report.network.blocked.filter(row => row.category === 'expected_fixture_telemetry')
      .map(row => row.url).sort();
    assert.deepEqual(suppressed, attemptedTelemetry.sort());
    report.milestones.telemetry_suppressed_in_browser = suppressed.length;
    report.milestones.no_persistent_write_requested = true;
    assert.equal(report.page_errors.length, 0);
    assert(!report.http_errors.some(row => row.category === 'unexpected_http_error'));
  } finally {
    report.unexpected_write_requests = unexpectedWrites;
  }
}

module.exports = {snapshot, pressKey, editFocusedField, wheel, PAGE_CONTROLS};
if (require.main === module) require('./common.js').run('percept-qualification', qualify);
