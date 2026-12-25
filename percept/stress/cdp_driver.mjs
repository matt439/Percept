import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import {
  atomicWriteJsonSync,
  CdpClient,
  dispatchClick,
  dispatchKeyChord,
  evalJs,
  findBrowser,
  isSameOrigin,
  launchBrowser,
  settlePaint,
  waitForCondition,
  waitForPageLoad,
} from '../shared/cdp_runtime.mjs';
import { decodePng, pixelDiffStats, sampleBackgroundContrast } from './png_util.mjs';

const MAX_CONSECUTIVE_RELAUNCH = 3;

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--job') args.job = argv[++i];
    else if (argv[i] === '--out') args.out = argv[++i];
  }
  if (!args.job || !args.out) {
    throw new Error('Usage: node cdp_driver.mjs --job <job.json> --out <result.json>');
  }
  return args;
}

/**
 * In-page helper: compute the unobstructed viewport band after subtracting visible fixed/sticky
 * top/bottom edge bars and scroll-padding-top/bottom, then hit-test the target center.
 */
function measureTargetInPage(selector) {
  const el = document.querySelector(selector);
  if (!el) return null;
  if (typeof el.checkVisibility === 'function' && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) {
    return null;
  }
  const vw = innerWidth;
  const vh = innerHeight;

  // Compute safe vertical band by scanning visible fixed/sticky top & bottom edge bars
  const rootCs = getComputedStyle(document.documentElement);
  let safeTop = parseFloat(rootCs.scrollPaddingTop) || 0;
  let safeBottom = vh - (parseFloat(rootCs.scrollPaddingBottom) || 0);
  if (!Number.isFinite(safeTop)) safeTop = 0;
  if (!Number.isFinite(safeBottom)) safeBottom = vh;

  const isEdgeOverlay = node => {
    if (!node || node === el || node.contains(el) || el.contains(node)) return false;
    const cs = getComputedStyle(node);
    if (cs.position !== 'fixed' && cs.position !== 'sticky') return false;
    if (cs.pointerEvents === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.05) return false;
    const br = node.getBoundingClientRect();
    if (br.width < vw * 0.45 || br.height <= 0 || br.height >= vh * 0.45) return false;
    if (br.right <= 0 || br.left >= vw) return false;
    return true;
  };

  for (const node of document.querySelectorAll('body *')) {
    if (!isEdgeOverlay(node)) continue;
    const br = node.getBoundingClientRect();
    if (br.top <= 4 && br.bottom > safeTop && br.bottom < vh * 0.5) {
      safeTop = Math.max(safeTop, br.bottom);
    } else if (br.bottom >= vh - 4 && br.top < safeBottom && br.top > vh * 0.5) {
      safeBottom = Math.min(safeBottom, br.top);
    }
  }
  // Guard degenerate case where overlays consume nearly the whole viewport
  if (safeBottom - safeTop < 24) {
    safeTop = 0;
    safeBottom = vh;
  }

  const r = el.getBoundingClientRect();
  const absTop = r.top + scrollY;
  const cx = r.x + r.width / 2;
  const cy = r.y + r.height / 2;
  const inViewport = cx >= 0 && cx < vw && cy >= 0 && cy < vh;
  const inSafeBand = inViewport && cy >= safeTop && cy < safeBottom;
  const inView = r.right > 0 && r.left < vw && r.bottom > 0 && r.top < vh;
  const hit = inViewport ? document.elementFromPoint(cx, cy) : null;
  const hitDesc = hit
    ? (hit.tagName.toLowerCase()
      + (hit.id ? '#' + hit.id : '')
      + (hit.className && typeof hit.className === 'string' && hit.className.trim()
        ? '.' + hit.className.trim().split(/\s+/)[0]
        : ''))
    : null;
  return {
    rect: { x: Math.round(r.x * 10) / 10, y: Math.round(r.y * 10) / 10, width: Math.round(r.width * 10) / 10, height: Math.round(r.height * 10) / 10 },
    cx,
    cy,
    absTop,
    scrollX,
    scrollY,
    innerWidth: vw,
    innerHeight: vh,
    safeTop: Math.round(safeTop),
    safeBottom: Math.round(safeBottom),
    inView,
    inViewport,
    inSafeBand,
    font_css_px: Math.round(parseFloat(getComputedStyle(el).fontSize) * 10) / 10,
    centre_hit: Boolean(hit && (el.contains(hit) || hit.contains(el))),
    hit_desc: hitDesc,
  };
}

function adjustScrollForTargetInPage(selector, targetYFraction) {
  const el = document.querySelector(selector);
  if (!el) return { moved: false };
  const findScrollableAncestor = node => {
    for (let cur = node.parentElement; cur && cur !== document.body && cur !== document.documentElement; cur = cur.parentElement) {
      const cs = getComputedStyle(cur);
      if ((cs.overflowY === 'auto' || cs.overflowY === 'scroll') && cur.scrollHeight > cur.clientHeight + 2) {
        return cur;
      }
    }
    return null;
  };
  const rootCs = getComputedStyle(document.documentElement);
  let safeTop = parseFloat(rootCs.scrollPaddingTop) || 0;
  let safeBottom = innerHeight - (parseFloat(rootCs.scrollPaddingBottom) || 0);
  if (!Number.isFinite(safeTop)) safeTop = 0;
  if (!Number.isFinite(safeBottom)) safeBottom = innerHeight;

  for (const node of document.querySelectorAll('body *')) {
    if (node === el || node.contains(el) || el.contains(node)) continue;
    const cs = getComputedStyle(node);
    if (cs.position !== 'fixed' && cs.position !== 'sticky') continue;
    if (cs.pointerEvents === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.05) continue;
    const br = node.getBoundingClientRect();
    if (br.width < innerWidth * 0.45 || br.height <= 0 || br.height >= innerHeight * 0.45) continue;
    if (br.top <= 4 && br.bottom > safeTop && br.bottom < innerHeight * 0.5) safeTop = Math.max(safeTop, br.bottom);
    else if (br.bottom >= innerHeight - 4 && br.top < safeBottom && br.top > innerHeight * 0.5) safeBottom = Math.min(safeBottom, br.top);
  }
  if (safeBottom - safeTop < 24) {
    safeTop = 0;
    safeBottom = innerHeight;
  }

  const r = el.getBoundingClientRect();
  const cy = r.y + r.height / 2;
  const desiredY = safeTop + (safeBottom - safeTop) * targetYFraction;
  const deltaY = Math.round(cy - desiredY);
  if (Math.abs(deltaY) < 2) return { moved: false, deltaY: 0 };

  const beforeWinY = scrollY;
  window.scrollBy({ top: deltaY, behavior: 'instant' });
  let moved = Math.abs(scrollY - beforeWinY) >= 1;
  if (!moved) {
    const scroller = findScrollableAncestor(el);
    if (scroller) {
      const beforeElY = scroller.scrollTop;
      scroller.scrollTop += deltaY;
      moved = Math.abs(scroller.scrollTop - beforeElY) >= 1;
    }
  }
  return { moved, deltaY };
}

/**
 * Scroll target into the unobstructed viewport band (accounting for fixed/sticky edge bars),
 * retrying safe-band offsets when hit-testing shows interception.
 */
async function scrollIntoUnobstructedView(cdp, sessionId, selector, { allowScroll = true } = {}) {
  const measure = () => evalJs(cdp, sessionId, `(${measureTargetInPage.toString()})(${JSON.stringify(selector)})`);
  let target = await measure();
  if (!target) return { target: null, initial: null, scrolledPx: 0, didScroll: false };

  const initial = target;
  let scrolledPx = 0;
  let didScroll = false;

  if (!allowScroll) {
    return { target, initial, scrolledPx, didScroll };
  }

  if (!target.inSafeBand || !target.centre_hit) {
    const beforeScrollY = target.scrollY;
    await evalJs(cdp, sessionId, `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (el) el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
    })()`);
    await settlePaint(cdp, sessionId);
    target = await measure();
    if (target) {
      const delta = Math.abs(target.scrollY - beforeScrollY);
      scrolledPx += delta;
      if (delta >= 1 || Math.abs(target.cy - initial.cy) >= 1) didScroll = true;
    }

    // If still covered by sticky/fixed chrome (or outside safe band), try upper, center, and lower safe-band offsets.
    const fractions = [0.5, 0.28, 0.72];
    for (const frac of fractions) {
      if (!target || (target.inSafeBand && target.centre_hit)) break;
      const beforeY = target.scrollY;
      const adj = await evalJs(
        cdp,
        sessionId,
        `(${adjustScrollForTargetInPage.toString()})(${JSON.stringify(selector)}, ${frac})`,
      );
      if (!adj?.moved) continue;
      didScroll = true;
      await settlePaint(cdp, sessionId);
      target = await measure();
      if (target) scrolledPx += Math.abs(target.scrollY - beforeY);
    }
  }

  return { target, initial, scrolledPx: Math.round(scrolledPx), didScroll };
}

/**
 * Self-contained DOM & layout audit executed in page context.
 * Written as a real JS function (not a template string) for syntax checking and maintainability.
 */
function mechanicalAuditInPage(opts) {
  const CONTROLS = 'button, a[href], input:not([type=hidden]), select, textarea, summary, [role=button], [role=link], [role=tab], [role=menuitem], [role=menuitemcheckbox], [role=menuitemradio], [role=checkbox], [role=radio], [role=switch], [contenteditable=true]';
  const vw = innerWidth;
  const vh = innerHeight;

  const queryAllDeep = (root, selector) => {
    const out = [];
    const visit = r => {
      if (!r || !r.querySelectorAll) return;
      for (const el of r.querySelectorAll(selector)) out.push(el);
      for (const el of r.querySelectorAll('*')) {
        if (el.shadowRoot) visit(el.shadowRoot);
      }
    };
    visit(root);
    return out;
  };

  // Prefer true modal dialogs (:modal or [role=dialog][aria-modal=true])
  const modalCandidates = queryAllDeep(document, 'dialog[open]:modal, [role="dialog"][aria-modal="true"]');
  const modal = modalCandidates.filter(el => {
    if (el.closest('[inert], [aria-hidden=true]')) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  }).at(-1) || null;
  const scope = modal || document.body;

  const findings = [];
  const textCandidates = [];
  const fontSamples = {};
  let contrastUnparsed = 0;

  const toBox = r => ({ x: Math.round(r.x * 10) / 10, y: Math.round(r.y * 10) / 10, width: Math.round(r.width * 10) / 10, height: Math.round(r.height * 10) / 10 });
  const round1 = n => Math.round(n * 10) / 10;
  const getParent = node => node.parentElement || (node.getRootNode && node.getRootNode().host) || null;
  const isHiddenTree = el => {
    for (let cur = el; cur && cur.nodeType === 1; cur = getParent(cur)) {
      if (cur.matches('[inert], [aria-hidden=true], script, style, noscript, template')) return true;
    }
    return false;
  };
  const isVisibleEl = el => {
    if (!el || isHiddenTree(el)) return false;
    if (typeof el.checkVisibility === 'function' && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const isSrOnlyBox = el => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (cs.clip === 'rect(0px, 0px, 0px, 0px)' || cs.clipPath === 'inset(50%)' || cs.clipPath === 'inset(100%)') {
      return true;
    }
    if ((cs.overflowX === 'hidden' || cs.overflowX === 'clip') && (cs.overflowY === 'hidden' || cs.overflowY === 'clip')
        && (r.width <= 2 || r.height <= 2)) {
      return true;
    }
    return false;
  };
  const isSrOnly = el => {
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) return true;
    for (let cur = el; cur && cur !== document.body && cur !== document.documentElement; cur = getParent(cur)) {
      if (isSrOnlyBox(cur)) return true;
    }
    return false;
  };
  const hasOwnText = el => [...el.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0);
  const cleanText = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const elName = el => {
    const tag = el.tagName.toLowerCase();
    const id = el.id ? '#' + el.id : '';
    const cls = (!id && typeof el.className === 'string' && el.className.trim())
      ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.')
      : '';
    const txt = cleanText(el.getAttribute('aria-label') || el.textContent || el.getAttribute('placeholder') || el.title || '').slice(0, 32);
    return tag + id + cls + (txt ? ' "' + txt + '"' : '');
  };
  const cssPath = el => {
    if (el.id) return '#' + el.id;
    const parts = [];
    for (let cur = el; cur && cur !== document.body && cur !== document.documentElement; cur = getParent(cur)) {
      let seg = cur.tagName.toLowerCase();
      if (cur.id) { parts.unshift('#' + cur.id); break; }
      const p = cur.parentElement;
      if (p) {
        const siblings = [...p.children].filter(c => c.tagName === cur.tagName);
        if (siblings.length > 1) {
          const idx = siblings.indexOf(cur);
          seg += ':nth-of-type(' + (idx + 1) + ')';
        }
      }
      parts.unshift(seg);
    }
    return parts.join(' > ') || el.tagName.toLowerCase();
  };

  // Color parsing with CSS Color 4 fallback via 1x1 canvas (oklch, oklab, lab, lch, color(...), color-mix)
  const colorCanvas = document.createElement('canvas');
  colorCanvas.width = 1;
  colorCanvas.height = 1;
  const colorCtx = colorCanvas.getContext('2d', { willReadFrequently: true });
  const parseColor = str => {
    const s = String(str || '').trim();
    if (!s) return null;
    const m = s.match(/^rgba?\((\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?)(?:,\s*(\d+(?:\.\d+)?))?\)$/);
    if (m) {
      return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
    }
    if (s === 'transparent') return [0, 0, 0, 0];
    if (!colorCtx) return null;
    try {
      colorCtx.clearRect(0, 0, 1, 1);
      colorCtx.fillStyle = 'rgba(0, 0, 0, 0)';
      colorCtx.fillStyle = s;
      // Check if fillStyle was rejected (browser leaves sentinel value if invalid).
      if (colorCtx.fillStyle === 'rgba(0, 0, 0, 0)' && s.toLowerCase() !== 'rgba(0, 0, 0, 0)') {
        return null;
      }
      colorCtx.fillRect(0, 0, 1, 1);
      const px = colorCtx.getImageData(0, 0, 1, 1).data;
      return [px[0], px[1], px[2], px[3] / 255];
    } catch {
      return null;
    }
  };

  const opacityCache = new WeakMap();
  const effectiveOpacity = el => {
    if (!el || el.nodeType !== 1) return 1;
    if (opacityCache.has(el)) return opacityCache.get(el);
    const val = parseFloat(getComputedStyle(el).opacity);
    const own = Number.isFinite(val) ? val : 1;
    const total = own * effectiveOpacity(getParent(el));
    opacityCache.set(el, total);
    return total;
  };
  const hasFilterOrBlend = el => {
    for (let cur = el; cur && cur.nodeType === 1; cur = getParent(cur)) {
      const cs = getComputedStyle(cur);
      if (cs.filter && cs.filter !== 'none') return true;
      if (cs.mixBlendMode && cs.mixBlendMode !== 'normal') return true;
    }
    return false;
  };
  const isIconOnly = text => {
    const t = text.replace(/\s+/g, '');
    if (!t || t.length > 2) return false;
    return !/\p{L}|\p{N}/u.test(t);
  };
  const inAllowedScrollStrip = el => {
    const strips = opts.allow_horizontal_scroll || [];
    for (const sel of strips) {
      let strip = null;
      for (let cur = getParent(el); cur; cur = getParent(cur)) {
        if (cur.matches && cur.matches(sel)) { strip = cur; break; }
      }
      if (!strip) continue;
      const sr = strip.getBoundingClientRect();
      if (sr.left >= -2 && sr.right <= vw + 2) return true;
    }
    return false;
  };
  const inExceptSmall = el => (opts.except_small_targets || []).some(sel => el.matches(sel));

  // CSS containing-block helper for clip checks
  const isFixedContainingBlock = cur => {
    const cs = getComputedStyle(cur);
    if (cs.transform && cs.transform !== 'none') return true;
    if (cs.filter && cs.filter !== 'none') return true;
    if (cs.perspective && cs.perspective !== 'none') return true;
    if (cs.backdropFilter && cs.backdropFilter !== 'none') return true;
    if (cs.contain && /(layout|paint|strict|content)/.test(cs.contain)) return true;
    return false;
  };
  const collectClipAncestors = el => {
    const list = [];
    let pos = getComputedStyle(el).position;
    let skipUntilCb = pos === 'fixed' || pos === 'absolute';
    for (let cur = getParent(el); cur; cur = getParent(cur)) {
      if (cur.matches && cur.matches(':modal')) break;
      const cs = getComputedStyle(cur);
      if (skipUntilCb) {
        if (pos === 'fixed') {
          if (!isFixedContainingBlock(cur)) continue;
          skipUntilCb = false;
        } else if (pos === 'absolute') {
          if (cs.position === 'static' && !isFixedContainingBlock(cur)) continue;
          skipUntilCb = false;
        }
      }
      list.push(cur);
      pos = cs.position;
      skipUntilCb = pos === 'fixed' || pos === 'absolute';
    }
    return list;
  };
  const clipInnerRect = cur => {
    const cr = cur.getBoundingClientRect();
    const scaleX = cur.offsetWidth > 0 ? cr.width / cur.offsetWidth : 1;
    const scaleY = cur.offsetHeight > 0 ? cr.height / cur.offsetHeight : 1;
    return {
      left: cr.left + cur.clientLeft * scaleX,
      top: cr.top + cur.clientTop * scaleY,
      right: cr.left + (cur.clientLeft + cur.clientWidth) * scaleX,
      bottom: cr.top + (cur.clientTop + cur.clientHeight) * scaleY,
    };
  };

  const pressBox = el => {
    const r = el.getBoundingClientRect();
    let left = r.left, top = r.top, right = r.right, bottom = r.bottom;
    const cs = getComputedStyle(el);
    if (cs.position !== 'static') {
      const padL = r.left + parseFloat(cs.borderLeftWidth);
      const padT = r.top + parseFloat(cs.borderTopWidth);
      const padR = r.right - parseFloat(cs.borderRightWidth);
      const padB = r.bottom - parseFloat(cs.borderBottomWidth);
      for (const pseudo of ['::before', '::after']) {
        const p = getComputedStyle(el, pseudo);
        if (p.content === 'none' || p.content === 'normal' || p.display === 'none'
            || p.position !== 'absolute' || p.pointerEvents === 'none') continue;
        const vals = [p.left, p.top, p.right, p.bottom].map(v => v.endsWith('px') ? parseFloat(v) : NaN);
        if (vals.some(Number.isNaN)) continue;
        left = Math.min(left, padL + vals[0]);
        top = Math.min(top, padT + vals[1]);
        right = Math.max(right, padR - vals[2]);
        bottom = Math.max(bottom, padB - vals[3]);
      }
    }
    if (el.matches('input[type=checkbox], input[type=radio]')) {
      for (const lab of el.labels || []) {
        if (lab.closest('[inert]')) continue;
        if (getComputedStyle(lab).display === 'contents') {
          for (const child of lab.children) {
            if (!isVisibleEl(child)) continue;
            const cr = child.getBoundingClientRect();
            left = Math.min(left, cr.left); top = Math.min(top, cr.top);
            right = Math.max(right, cr.right); bottom = Math.max(bottom, cr.bottom);
          }
        } else if (isVisibleEl(lab)) {
          const lr = lab.getBoundingClientRect();
          left = Math.min(left, lr.left); top = Math.min(top, lr.top);
          right = Math.max(right, lr.right); bottom = Math.max(bottom, lr.bottom);
        }
      }
    }
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  };

  const visibleBox = el => {
    const r = el.getBoundingClientRect();
    let left = Math.max(0, r.left), top = Math.max(0, r.top);
    let right = Math.min(vw, r.right), bottom = Math.min(vh, r.bottom);
    for (const cur of collectClipAncestors(el)) {
      const cs = getComputedStyle(cur);
      const clipsX = cs.overflowX === 'hidden' || cs.overflowX === 'clip' || cs.overflowX === 'auto' || cs.overflowX === 'scroll';
      const clipsY = cs.overflowY === 'hidden' || cs.overflowY === 'clip' || cs.overflowY === 'auto' || cs.overflowY === 'scroll';
      if (clipsX || clipsY) {
        const inner = clipInnerRect(cur);
        if (clipsX) {
          left = Math.max(left, inner.left);
          right = Math.min(right, inner.right);
        }
        if (clipsY) {
          top = Math.max(top, inner.top);
          bottom = Math.min(bottom, inner.bottom);
        }
      }
    }
    if (right - left <= 1 || bottom - top <= 1) return null;
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  };

  const fixedStickyRoot = el => {
    let top = null;
    for (let cur = el; cur && cur !== document.body && cur !== document.documentElement; cur = getParent(cur)) {
      const pos = getComputedStyle(cur).position;
      if (pos === 'fixed' || pos === 'sticky') top = cur;
    }
    return top;
  };
  const isControlExposed = (el, vb) => {
    const insetX = Math.min(4, vb.width / 4);
    const insetY = Math.min(4, vb.height / 4);
    const pts = [
      [vb.left + vb.width / 2, vb.top + vb.height / 2],
      [vb.left + insetX, vb.top + insetY],
      [vb.right - insetX, vb.top + insetY],
      [vb.left + insetX, vb.bottom - insetY],
      [vb.right - insetX, vb.bottom - insetY],
    ];
    return pts.some(([x, y]) => {
      if (x < 0 || y < 0 || x >= vw || y >= vh) return false;
      const hit = document.elementFromPoint(x, y);
      return Boolean(hit && (el.contains(hit) || hit.contains(el)));
    });
  };
  const isHitThrough = (el, r) => {
    const cx = r.left + r.width / 2;
    const cy = r.top + r.height / 2;
    const pts = [
      [cx, cy],
      [r.left + Math.min(3, r.width * 0.25), cy],
      [r.right - Math.min(3, r.width * 0.25), cy],
    ];
    return pts.some(([x, y]) => {
      if (x < 0 || y < 0 || x >= vw || y >= vh) return false;
      const topEl = document.elementFromPoint(x, y);
      return Boolean(topEl && (el.contains(topEl) || topEl.contains(el)));
    });
  };
  const sameHitLayer = (a, b, va, vb) => {
    const rootA = fixedStickyRoot(a);
    const rootB = fixedStickyRoot(b);
    // Exempt fixed/sticky vs normal-flow pairs only; still flag two distinct colliding fixed/sticky controls.
    if ((rootA === null) !== (rootB === null)) return false;
    const ix0 = Math.max(va.left, vb.left);
    const iy0 = Math.max(va.top, vb.top);
    const ix1 = Math.min(va.right, vb.right);
    const iy1 = Math.min(va.bottom, vb.bottom);
    const probes = [
      [(ix0 + ix1) / 2, (iy0 + iy1) / 2],
      [ix0 + (ix1 - ix0) * 0.25, iy0 + (iy1 - iy0) * 0.25],
      [ix0 + (ix1 - ix0) * 0.75, iy0 + (iy1 - iy0) * 0.25],
      [ix0 + (ix1 - ix0) * 0.25, iy0 + (iy1 - iy0) * 0.75],
      [ix0 + (ix1 - ix0) * 0.75, iy0 + (iy1 - iy0) * 0.75],
    ];
    const hitInLayer = probes.some(([mx, my]) => {
      if (mx < 0 || my < 0 || mx >= vw || my >= vh) return false;
      const hit = document.elementFromPoint(mx, my);
      return Boolean(hit && (a.contains(hit) || b.contains(hit)));
    });
    if (!hitInLayer) return false;
    return isControlExposed(a, va) && isControlExposed(b, vb);
  };
  const isClippedByAncestor = (el, rect) => {
    let clipL = -Infinity, clipT = -Infinity, clipR = Infinity, clipB = Infinity;
    let hasClip = false;
    for (const cur of collectClipAncestors(el)) {
      const cs = getComputedStyle(cur);
      const cx = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
      const cy = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
      if (cx || cy) {
        const inner = clipInnerRect(cur);
        if (cx) {
          clipL = Math.max(clipL, inner.left);
          clipR = Math.min(clipR, inner.right);
          hasClip = true;
        }
        if (cy) {
          clipT = Math.max(clipT, inner.top);
          clipB = Math.min(clipB, inner.bottom);
          hasClip = true;
        }
      }
    }
    if (!hasClip) return null;
    const dxL = clipL - rect.left;
    const dxR = rect.right - clipR;
    const dyT = clipT - rect.top;
    const dyB = rect.bottom - clipB;
    if (dxL > 2 || dxR > 2 || dyT > 2 || dyB > 2) {
      return { dxL: Math.max(0, dxL), dxR: Math.max(0, dxR), dyT: Math.max(0, dyT), dyB: Math.max(0, dyB) };
    }
    return null;
  };
  const hasClippedAncestor = (node, clippedSeen) => {
    for (let cur = getParent(node); cur; cur = getParent(cur)) {
      if (clippedSeen.has(cur)) return true;
    }
    return false;
  };
  const unionRects = rects => {
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    for (const rr of rects) {
      if (rr.left < left) left = rr.left;
      if (rr.top < top) top = rr.top;
      if (rr.right > right) right = rr.right;
      if (rr.bottom > bottom) bottom = rr.bottom;
    }
    return { left, top, right, bottom, x: left, y: top, width: right - left, height: bottom - top };
  };

  // 1. Horizontal overflow
  const overflowPx = Math.round(document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (overflowPx > 1) {
    findings.push({
      kind: 'horizontal_overflow',
      severity: 'fail',
      element: 'document',
      message: 'Document overflows horizontally by ' + overflowPx + ' px (' + document.documentElement.scrollWidth + ' > ' + document.documentElement.clientWidth + ')',
      value: overflowPx,
      threshold: 1,
      box: { x: 0, y: 0, width: vw, height: Math.min(vh, 32) },
    });
  }

  // Collect visible controls in active scope (piercing open shadow roots)
  const allControls = [...new Set([
    ...(scope.matches?.(CONTROLS) ? [scope] : []),
    ...queryAllDeep(scope, CONTROLS),
  ])].filter(el => isVisibleEl(el) && !isSrOnly(el));

  if (modal && isVisibleEl(modal)) {
    const mr = modal.getBoundingClientRect();
    if (mr.left < -1 || mr.right > vw + 1 || mr.top < -1 || mr.bottom > vh + 1) {
      findings.push({
        kind: 'offscreen_controls',
        severity: 'fail',
        element: elName(modal),
        message: 'Open dialog extends outside viewport (' + round1(mr.left) + ',' + round1(mr.top) + ' to ' + round1(mr.right) + ',' + round1(mr.bottom) + ' in ' + vw + 'x' + vh + ')',
        value: round1(Math.max(-mr.left, mr.right - vw, -mr.top, mr.bottom - vh)),
        threshold: 1,
        box: toBox(mr),
      });
    }
  }

  // 2. Clipped / truncated text + small text + font samples + contrast candidates (including open Shadow DOM)
  const clippedSeen = new Set();
  const visitTree = root => {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    let node = root.nodeType === 1 ? root : walker.nextNode();
    while (node) {
      if (node.nodeType === 1 && !node.matches('script, style, noscript, template, svg, svg *') && isVisibleEl(node) && !isSrOnly(node)) {
        const cs = getComputedStyle(node);
        const ownTextNodes = [...node.childNodes].filter(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0);
        const own = ownTextNodes.length > 0;
        const text = own ? cleanText(ownTextNodes.map(n => n.textContent).join(' ')) : '';

        // Check self clipping/truncation
        const clipsX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
        const clipsY = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
        const isFormInput = node.matches('input, textarea, select');
        if (!isFormInput && (clipsX || clipsY) && node.textContent.trim().length > 0) {
          const overX = clipsX && node.scrollWidth > node.clientWidth + 2 && node.clientWidth > 0;
          const overY = clipsY && node.scrollHeight > node.clientHeight + 2 && node.clientHeight > 0;
          const r = node.getBoundingClientRect();
          const onScreen = r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
          if (onScreen && (overX || overY) && !hasClippedAncestor(node, clippedSeen) && !inAllowedScrollStrip(node)) {
            const lineClampVal = parseInt(cs.webkitLineClamp || cs.lineClamp || cs.getPropertyValue('-webkit-line-clamp') || '', 10);
            const isLineClamp = Number.isFinite(lineClampVal) && lineClampVal > 0;
            const isEllipsis = (overX && !overY && cs.textOverflow === 'ellipsis' && cs.whiteSpace === 'nowrap') || isLineClamp;
            const hasDirectOverflow = own || (node.querySelector('span, a, button, label, p, h1, h2, h3, h4, strong, em') !== null);
            if (hasDirectOverflow) {
              const overPx = Math.max(overX ? node.scrollWidth - node.clientWidth : 0, overY ? node.scrollHeight - node.clientHeight : 0);
              const kind = isEllipsis ? 'truncated_label' : 'clipped_text';
              findings.push({
                kind,
                severity: isEllipsis ? 'warn' : 'fail',
                element: elName(node),
                message: (isLineClamp ? 'Text clamped with line-clamp: ' : isEllipsis ? 'Text truncated with ellipsis: ' : 'Text clipped by overflow container: ')
                  + '"' + cleanText(node.textContent).slice(0, 40) + '" (+' + Math.round(overPx) + ' px)',
                value: Math.round(overPx),
                threshold: 2,
                box: toBox(r),
              });
              clippedSeen.add(node);
            }
          }
        }

        // Direct-text checks across ALL non-empty direct text nodes
        if (own && text.length > 0 && !isIconOnly(text)) {
          const allTextRects = [];
          const wordBoxes = [];
          for (const tn of ownTextNodes) {
            const range = document.createRange();
            range.selectNodeContents(tn);
            const rects = [...range.getClientRects()].filter(rr => rr.width > 1 && rr.height > 1);
            allTextRects.push(...rects);
            const wm = tn.textContent.match(/\S+/);
            if (wm) {
              const wr = document.createRange();
              wr.setStart(tn, wm.index);
              wr.setEnd(tn, wm.index + wm[0].length);
              const wRects = [...wr.getClientRects()].filter(rr => rr.width > 1 && rr.height > 1);
              if (wRects.length) wordBoxes.push({ rect: wRects[0], text: wm[0] });
            }
          }

          if (allTextRects.length > 0) {
            const firstRect = allTextRects[0];
            const rangeUnion = unionRects(allTextRects);
            const onScreen = rangeUnion.bottom > 0 && rangeUnion.top < vh && rangeUnion.right > 0 && rangeUnion.left < vw;

            // Range escaping horizontal/vertical ancestor clip (test union text range rect, not border box)
            if (onScreen && !inAllowedScrollStrip(node) && !hasClippedAncestor(node, clippedSeen)) {
              const lineClampSelf = parseInt(cs.webkitLineClamp || cs.lineClamp || cs.getPropertyValue('-webkit-line-clamp') || '', 10);
              const clip = isClippedByAncestor(node, rangeUnion);
              if (clip && !node.closest('input, textarea, select') && cs.textOverflow !== 'ellipsis' && !(Number.isFinite(lineClampSelf) && lineClampSelf > 0)) {
                const maxClip = Math.round(Math.max(clip.dxL, clip.dxR, clip.dyT, clip.dyB));
                findings.push({
                  kind: 'clipped_text',
                  severity: 'fail',
                  element: elName(node),
                  message: 'Text "' + text.slice(0, 40) + '" extends past clipping ancestor by ' + maxClip + ' px',
                  value: maxClip,
                  threshold: 2,
                  box: toBox(firstRect),
                });
                clippedSeen.add(node);
              }
            }

            const fontSize = parseFloat(cs.fontSize);
            const fontKey = cssPath(node);
            if (Number.isFinite(fontSize) && Object.keys(fontSamples).length < 150) {
              fontSamples[fontKey] = Math.round(fontSize * 100) / 100;
            }

            // Small text check
            const minFont = opts.min_font_px;
            if (Number.isFinite(fontSize) && fontSize < minFont - 0.1) {
              findings.push({
                kind: 'small_text',
                severity: 'warn',
                element: elName(node),
                message: 'Text "' + text.slice(0, 32) + '" is ' + round1(fontSize) + ' px (below ' + minFont + ' px)',
                value: round1(fontSize),
                threshold: minFont,
                box: toBox(firstRect),
              });
            }

            // Contrast candidates
            const effOp = effectiveOpacity(node);
            const disabled = Boolean(node.closest(':disabled, [aria-disabled=true]'));
            const bgClipText = (cs.backgroundClip === 'text' || cs.webkitBackgroundClip === 'text');
            const rawFgStr = (cs.webkitTextFillColor && cs.webkitTextFillColor !== cs.color) ? cs.webkitTextFillColor : cs.color;
            const fg = parseColor(rawFgStr);
            if (onScreen && !bgClipText && !hasFilterOrBlend(node) && (!opts.skip_disabled_contrast || !disabled)) {
              if (!fg) {
                contrastUnparsed++;
              } else if (fg[3] * effOp > 0.05) {
                const isInteractive = Boolean(node.closest('button, a, label, summary, [role=button], [role=tab], [role=menuitem]'));
                const isHeading = /^H[1-6]$/.test(node.tagName);
                const isAlert = Boolean(node.closest('[role=alert], .error, .warn'));
                const priority = isInteractive ? 0 : isHeading ? 1 : isAlert ? 2 : 3;
                const weight = parseFloat(cs.fontWeight) || 400;
                // WCAG 2.1 AA large text: >= 24 CSS px (18pt) normal, or >= 18.667 CSS px (14pt) bold.
                const isLarge = fontSize >= 24 || (fontSize >= (14 * 96) / 72 && weight >= 700);
                const vb = visibleBox(node);
                const baseSample = wordBoxes.length ? wordBoxes[0].rect : firstRect;
                const sampleBox = vb ? {
                  left: Math.max(baseSample.left, vb.left),
                  top: Math.max(baseSample.top, vb.top),
                  right: Math.min(baseSample.right, vb.right),
                  bottom: Math.min(baseSample.bottom, vb.bottom),
                } : baseSample;
                const sampleW = sampleBox.right - sampleBox.left;
                const sampleH = sampleBox.bottom - sampleBox.top;
                const validBox = sampleW > 1 && sampleH > 1
                  && sampleBox.left >= 0 && sampleBox.top >= 0
                  && sampleBox.right <= vw && sampleBox.bottom <= vh;
                if (validBox) {
                  const boxObj = { x: sampleBox.left, y: sampleBox.top, left: sampleBox.left, top: sampleBox.top, right: sampleBox.right, bottom: sampleBox.bottom, width: sampleW, height: sampleH };
                  if (isHitThrough(node, boxObj)) {
                    textCandidates.push({
                      priority,
                      element: elName(node),
                      text: text.slice(0, 40),
                      fontSize: round1(fontSize),
                      fontWeight: weight,
                      isLarge,
                      threshold: isLarge ? 3.0 : 4.5,
                      severity: (isInteractive || isHeading || isAlert) ? 'fail' : 'warn',
                      fgRgba: [fg[0], fg[1], fg[2], fg[3] * effOp],
                      box: toBox(boxObj),
                    });
                  }
                }
              }
            }
          }
        }

        if (node.shadowRoot) visitTree(node.shadowRoot);
      }
      node = walker.nextNode();
    }
  };
  visitTree(scope);

  // 3. Offscreen controls & small targets
  const minTarget = opts.mobile ? (opts.min_target_mobile ?? 44) : (opts.min_target_desktop ?? 24);
  for (const el of allControls) {
    const r = el.getBoundingClientRect();
    if ((r.left < -1 || r.right > vw + 1) && !inAllowedScrollStrip(el)) {
      const overhang = Math.round(Math.max(-r.left, r.right - vw));
      findings.push({
        kind: 'offscreen_controls',
        severity: 'fail',
        element: elName(el),
        message: 'Control extends ' + overhang + ' px outside viewport width (' + vw + ' px)',
        value: overhang,
        threshold: 1,
        box: toBox(r),
      });
    }

    if (!inExceptSmall(el)) {
      const isInlineProseLink = !opts.mobile && el.tagName === 'A' && Boolean(el.closest('p, li, dd'));
      if (!isInlineProseLink) {
        const pb = pressBox(el);
        if (pb.width < minTarget - 0.5 || pb.height < minTarget - 0.5) {
          findings.push({
            kind: 'small_targets',
            severity: opts.mobile ? 'fail' : 'warn',
            element: elName(el),
            message: 'Target size ' + Math.round(pb.width) + 'x' + Math.round(pb.height) + ' px (below ' + minTarget + ' px)',
            value: Math.round(Math.min(pb.width, pb.height)),
            threshold: minTarget,
            box: toBox({ x: pb.left, y: pb.top, width: pb.width, height: pb.height }),
          });
        }
      }
    }
  }

  // 4. Control overlap (viewport-visible controls)
  const enabledControls = allControls
    .filter(el => !el.matches(':disabled, [aria-disabled=true]'))
    .map(el => ({ el, vb: visibleBox(el) }))
    .filter(item => item.vb !== null);
  for (let i = 0; i < enabledControls.length; i++) {
    const { el: a, vb: ar } = enabledControls[i];
    for (let j = i + 1; j < enabledControls.length; j++) {
      const { el: b, vb: br } = enabledControls[j];
      if (a.contains(b) || b.contains(a)) continue;
      const ox = Math.min(ar.right, br.right) - Math.max(ar.left, br.left);
      const oy = Math.min(ar.bottom, br.bottom) - Math.max(ar.top, br.top);
      if (ox > 2 && oy > 2 && sameHitLayer(a, b, ar, br)) {
        findings.push({
          kind: 'control_overlap',
          severity: 'fail',
          element: elName(a) + ' ∩ ' + elName(b),
          message: 'Interactive controls overlap by ' + Math.round(ox) + 'x' + Math.round(oy) + ' px',
          value: Math.round(Math.min(ox, oy)),
          threshold: 2,
          box: toBox({
            x: Math.max(ar.left, br.left),
            y: Math.max(ar.top, br.top),
            width: ox,
            height: oy,
          }),
        });
      }
    }
  }

  // Sort and cap contrast candidates
  textCandidates.sort((a, b) => a.priority - b.priority);
  const totalCandidates = textCandidates.length;
  const maxContrast = 120;
  const cappedContrast = textCandidates.slice(0, maxContrast);

  return {
    viewport: { width: vw, height: vh },
    scope: modal ? ('dialog#' + (modal.id || 'modal')) : 'body',
    overflow_px: Math.max(0, overflowPx),
    controls_count: allControls.length,
    findings,
    font_samples: fontSamples,
    contrast_candidates: cappedContrast,
    contrast_candidates_total: totalCandidates,
    contrast_truncated: totalCandidates > maxContrast,
    contrast_unparsed: contrastUnparsed,
  };
}

async function runMechanicalAudit(cdp, sessionId, options) {
  const payload = JSON.stringify(options);
  return evalJs(cdp, sessionId, `(${mechanicalAuditInPage.toString()})(${payload})`);
}

async function runActionCheck(cdp, sessionId, actionSpec, profile) {
  const findings = [];
  const info = {
    selector: actionSpec.selector,
    found: false,
    above_fold: null,
    scroll_screens: null,
    scrolled_px: 0,
    centre_hit: null,
    verified: null,
  };

  if (actionSpec.verify) {
    const preMet = await waitForCondition(cdp, sessionId, actionSpec.verify, 200);
    if (preMet && actionSpec.expect_change !== false) {
      findings.push({
        kind: 'action_verify_failed',
        severity: 'fail',
        element: actionSpec.selector,
        message: 'Post-action condition was already satisfied before clicking target',
        box: null,
      });
      info.verified = false;
      return { info, findings, scrolled: false };
    }
  }

  const allowScroll = actionSpec.allow_scroll !== false;
  const { target, initial, scrolledPx, didScroll } = await scrollIntoUnobstructedView(
    cdp,
    sessionId,
    actionSpec.selector,
    { allowScroll },
  );

  if (!initial || !target) {
    findings.push({
      kind: 'action_verify_failed',
      severity: 'fail',
      element: actionSpec.selector,
      message: `Target element "${actionSpec.selector}" was not found or not visible`,
      box: null,
    });
    return { info, findings, scrolled: didScroll };
  }

  info.found = true;
  info.above_fold = initial.inView;
  info.scroll_screens = Math.round((initial.absTop / Math.max(1, initial.innerHeight)) * 10) / 10;
  info.font_css_px = initial.font_css_px;
  info.scrolled_px = scrolledPx;
  info.box = target.rect;

  if (!initial.inView && !allowScroll) {
    findings.push({
      kind: 'target_below_fold',
      severity: 'fail',
      element: actionSpec.selector,
      message: `Target is outside the initial viewport (${info.scroll_screens} screens down)`,
      value: info.scroll_screens,
      threshold: 1,
      box: initial.rect,
    });
  }

  if (!target.inViewport) {
    info.verified = false;
    findings.push({
      kind: 'action_verify_failed',
      severity: 'fail',
      element: actionSpec.selector,
      message: 'Target remained outside viewport even after scrolling',
      box: target.rect,
      ...(didScroll ? { post_scroll: true } : {}),
    });
    return { info, findings, scrolled: didScroll };
  }

  info.centre_hit = target.centre_hit;
  if (!target.centre_hit) {
    findings.push({
      kind: 'click_intercepted',
      severity: 'fail',
      element: actionSpec.selector,
      message: `Click at target center (${Math.round(target.cx)}, ${Math.round(target.cy)}) is intercepted by ${target.hit_desc || 'nothing'}`,
      box: target.rect,
      ...(didScroll ? { post_scroll: true } : {}),
    });
  }

  await dispatchClick(cdp, sessionId, target.cx, target.cy, Boolean(profile.touch));
  await sleep(120);
  await settlePaint(cdp, sessionId);

  if (actionSpec.verify) {
    const ok = await waitForCondition(cdp, sessionId, actionSpec.verify, actionSpec.verify_timeout_ms ?? 3500);
    info.verified = ok;
    if (!ok) {
      findings.push({
        kind: 'action_verify_failed',
        severity: 'fail',
        element: actionSpec.selector,
        message: 'Clicking target did not satisfy expected post-action condition',
        box: target.rect,
        ...(didScroll ? { post_scroll: true } : {}),
      });
    }
  } else {
    info.verified = true;
  }

  return { info, findings, scrolled: didScroll };
}

/**
 * Capture a clipped PNG around a viewport-relative rect.
 * Note: In headless Chromium without captureBeyondViewport, Page.captureScreenshot clip
 * coordinates are document-relative (viewport rect + scrollX/scrollY).
 */
async function captureClipPng(cdp, sessionId, rect, vw, vh, scrollX = 0, scrollY = 0, pad = 8) {
  const vx0 = Math.max(0, Math.floor(rect.x - pad));
  const vy0 = Math.max(0, Math.floor(rect.y - pad));
  const vRight = Math.min(vw, Math.ceil(rect.x + rect.width + pad));
  const vBottom = Math.min(vh, Math.ceil(rect.y + rect.height + pad));
  const width = vRight - vx0;
  const height = vBottom - vy0;
  if (width <= 2 || height <= 2) return null;
  const shot = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    clip: { x: vx0 + scrollX, y: vy0 + scrollY, width, height, scale: 1 },
  }, sessionId);
  return decodePng(Buffer.from(shot.data, 'base64'));
}

async function runKeyboardCheck(cdp, sessionId, kbSpec, vw, vh) {
  const findings = [];
  const info = {
    tabs_to_target: null,
    focus_visible: null,
    focused_occluded: null,
    focus_restored: null,
    closed_ok: null,
  };
  let scrolled = false;

  const targetSel = kbSpec.target;
  const maxTabs = kbSpec.max_tabs ?? 50;

  if (targetSel) {
    if (kbSpec.start_selector) {
      await evalJs(cdp, sessionId, `(() => {
        const el = document.querySelector(${JSON.stringify(kbSpec.start_selector)});
        if (el) el.focus();
      })()`);
    } else {
      await evalJs(cdp, sessionId, '(() => { if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur(); document.body.focus(); })()');
    }

    await evalJs(cdp, sessionId, 'window.__perceptKbSeen = new WeakSet(); window.__perceptKbTarget = null;', false);
    let matched = false;
    let cycleDetected = false;
    try {
      for (let i = 1; i <= maxTabs; i++) {
        await dispatchKeyChord(cdp, sessionId, 'Tab');
        await sleep(25);
        const state = await evalJs(cdp, sessionId, `(() => {
          const active = document.activeElement;
          if (!active || active === document.body) return { isTarget: false, isBody: true, cycled: false };
          const cycled = Boolean(window.__perceptKbSeen && window.__perceptKbSeen.has(active));
          if (window.__perceptKbSeen) window.__perceptKbSeen.add(active);
          const isTarget = active.matches(${JSON.stringify(targetSel)});
          if (!isTarget) return { isTarget: false, isBody: false, cycled };
          window.__perceptKbTarget = active;
          const r = active.getBoundingClientRect();
          const cs = getComputedStyle(active);
          const ow = parseFloat(cs.outlineWidth) || 0;
          const oo = Math.max(0, parseFloat(cs.outlineOffset) || 0);
          const pad = Math.max(8, Math.min(24, Math.ceil(ow + oo + 4)));
          const cx = r.x + r.width / 2;
          const cy = r.y + r.height / 2;
          const inViewport = cx >= 0 && cx < innerWidth && cy >= 0 && cy < innerHeight;
          const hit = inViewport ? document.elementFromPoint(cx, cy) : null;
          return {
            isTarget: true,
            cycled,
            pad,
            scrollX,
            scrollY,
            rect: { x: r.x, y: r.y, width: r.width, height: r.height },
            occluded: Boolean(inViewport && (!hit || (!active.contains(hit) && !hit.contains(active)))),
            hitDesc: hit ? (hit.tagName.toLowerCase() + (hit.id ? '#' + hit.id : '')) : null,
          };
        })()`);

        if (state?.isTarget) {
          matched = true;
          info.tabs_to_target = i;
          info.focused_occluded = state.occluded;
          if (state.scrollY > 0 || state.scrollX > 0) scrolled = true;
          if (state.occluded) {
            findings.push({
              kind: 'focused_occluded',
              severity: 'fail',
              element: targetSel,
              message: `Focused target is covered by ${state.hitDesc || 'another element'}`,
              box: { x: Math.round(state.rect.x), y: Math.round(state.rect.y), width: Math.round(state.rect.width), height: Math.round(state.rect.height) },
              ...(scrolled ? { post_scroll: true } : {}),
            });
          }

          // Hide blinking carets during focus-diff captures to prevent false positives.
          await evalJs(cdp, sessionId, `(() => {
            if (!document.getElementById('__percept-no-caret')) {
              const st = document.createElement('style');
              st.id = '__percept-no-caret';
              st.textContent = '*{caret-color:transparent !important;}';
              document.head.appendChild(st);
            }
          })()`, false);
          try {
            await settlePaint(cdp, sessionId);
            const focusedRect = await evalJs(cdp, sessionId, `(() => {
              const el = window.__perceptKbTarget;
              if (!el) return null;
              const r = el.getBoundingClientRect();
              return { x: r.x, y: r.y, width: r.width, height: r.height, scrollX, scrollY };
            })()`, false) || { ...state.rect, scrollX: state.scrollX, scrollY: state.scrollY };
            const focusedPng = await captureClipPng(cdp, sessionId, focusedRect, vw, vh, focusedRect.scrollX, focusedRect.scrollY, state.pad);
            await evalJs(cdp, sessionId, 'window.__perceptKbTarget?.blur()', false);
            await settlePaint(cdp, sessionId);
            const unfocusedPng = await captureClipPng(cdp, sessionId, focusedRect, vw, vh, focusedRect.scrollX, focusedRect.scrollY, state.pad);
            await evalJs(cdp, sessionId, 'window.__perceptKbTarget?.focus()', false);
            await settlePaint(cdp, sessionId);

            if (focusedPng && unfocusedPng) {
              const diff = pixelDiffStats(focusedPng, unfocusedPng, 15);
              if (diff.dimensionMismatch) {
                info.focus_visible = null;
              } else {
                const perimeterMinPx = Math.max(12, Math.round((focusedRect.width + focusedRect.height) * 0.4));
                const enoughChange = diff.changedFraction >= 0.005 || diff.changedPixels >= perimeterMinPx;
                info.focus_visible = enoughChange && diff.maxChannelDelta >= 15;
                info.focus_diff_fraction = Math.round(diff.changedFraction * 10000) / 10000;
                if (!info.focus_visible) {
                  findings.push({
                    kind: 'missing_visible_focus',
                    severity: 'fail',
                    element: targetSel,
                    message: `No visible focus indicator detected (changed pixels: ${diff.changedPixels}, ${(diff.changedFraction * 100).toFixed(2)}%, max delta: ${diff.maxChannelDelta})`,
                    value: Math.round(diff.changedFraction * 10000) / 100,
                    threshold: 0.5,
                    box: { x: Math.round(focusedRect.x), y: Math.round(focusedRect.y), width: Math.round(focusedRect.width), height: Math.round(focusedRect.height) },
                    ...(scrolled ? { post_scroll: true } : {}),
                  });
                }
              }
            }
          } finally {
            await evalJs(cdp, sessionId, "document.getElementById('__percept-no-caret')?.remove()", false).catch(() => {});
          }
          break;
        }
        if (state?.cycled) {
          cycleDetected = true;
          break;
        }
      }
    } finally {
      await evalJs(cdp, sessionId, 'delete window.__perceptKbSeen; delete window.__perceptKbTarget;', false).catch(() => {});
    }

    if (!matched) {
      findings.push({
        kind: 'keyboard_unreachable',
        severity: 'fail',
        element: targetSel,
        message: cycleDetected
          ? `Tab traversal cycled before reaching target "${targetSel}"`
          : `Target "${targetSel}" was not reached within ${maxTabs} Tab presses`,
        value: maxTabs,
        threshold: maxTabs,
        box: null,
      });
    }
  }

  // Escape / close_key focus restoration check
  if (kbSpec.close_key && kbSpec.return_focus_to) {
    if (kbSpec.open_action_selector) {
      const { target: openTarget, didScroll } = await scrollIntoUnobstructedView(
        cdp,
        sessionId,
        kbSpec.open_action_selector,
        { allowScroll: true },
      );
      if (didScroll) scrolled = true;
      if (openTarget && openTarget.inViewport) {
        if (!openTarget.centre_hit) {
          findings.push({
            kind: 'click_intercepted',
            severity: 'fail',
            element: kbSpec.open_action_selector,
            message: `Click on open_action_selector intercepted by ${openTarget.hit_desc || 'nothing'}`,
            box: openTarget.rect,
            ...(scrolled ? { post_scroll: true } : {}),
          });
        }
        await dispatchClick(cdp, sessionId, openTarget.cx, openTarget.cy, false);
        await sleep(120);
        await settlePaint(cdp, sessionId);
        if (kbSpec.opened_verify) {
          const openedOk = await waitForCondition(cdp, sessionId, kbSpec.opened_verify, 3500);
          if (!openedOk) {
            findings.push({
              kind: 'action_verify_failed',
              severity: 'fail',
              element: kbSpec.open_action_selector,
              message: 'Clicking open_action_selector did not satisfy opened_verify condition',
              box: openTarget.rect,
              ...(scrolled ? { post_scroll: true } : {}),
            });
          }
        }
      }
    }
    await dispatchKeyChord(cdp, sessionId, kbSpec.close_key);
    await sleep(120);
    await settlePaint(cdp, sessionId);

    if (kbSpec.closed_verify) {
      info.closed_ok = await waitForCondition(cdp, sessionId, kbSpec.closed_verify, 2500);
      if (!info.closed_ok) {
        findings.push({
          kind: 'action_verify_failed',
          severity: 'fail',
          element: kbSpec.return_focus_to,
          message: `Pressing ${kbSpec.close_key} did not satisfy closed_verify condition`,
          box: null,
        });
      }
    }

    const active = await evalJs(cdp, sessionId, `(() => {
      const el = document.activeElement;
      if (!el) return { matched: false, desc: 'null' };
      const matched = el.matches(${JSON.stringify(kbSpec.return_focus_to)});
      const desc = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\\s+/)[0] : '');
      return { matched, desc };
    })()`);
    info.focus_restored = Boolean(active?.matched);
    info.focus_returned_to = active?.desc || null;
    if (!active?.matched) {
      findings.push({
        kind: 'focus_not_restored',
        severity: 'fail',
        element: kbSpec.return_focus_to,
        message: `After ${kbSpec.close_key}, focus went to "${active?.desc || 'unknown'}" instead of "${kbSpec.return_focus_to}"`,
        box: null,
      });
    }
  }

  return { info, findings, scrolled };
}

async function runCell(cdp, job, scenario, profile) {
  const startMs = Date.now();
  const zoom = profile.zoom ?? 1;
  const baseDpr = profile.dpr ?? 1;
  const dpr = baseDpr * zoom;
  const vw = Math.round(profile.width / zoom);
  const vh = Math.round(profile.height / zoom);
  const mobile = Boolean(profile.mobile);
  const touch = Boolean(profile.touch);
  const reducedMotion = profile.reduced_motion || 'reduce';
  const deviceKind = mobile ? 'mobile' : 'desktop';
  const origin = new URL(job.base_url).origin;

  const result = {
    scenario_id: scenario.id,
    scenario_title: scenario.title || scenario.id,
    profile_id: profile.id,
    profile_label: profile.label || profile.id,
    viewport: {
      width: vw,
      height: vh,
      dpr,
      zoom,
      root_font_scale: profile.root_font_scale ?? 100,
      mobile,
      touch,
      reduced_motion: reducedMotion,
    },
    status: 'pass',
    error: null,
    duration_ms: 0,
    scope: null,
    overflow_px: 0,
    controls_count: 0,
    contrast_checked: 0,
    contrast_candidates_total: 0,
    contrast_truncated: false,
    contrast_unparsed: 0,
    findings: [],
    font_samples: {},
    action: null,
    keyboard: null,
    screenshot: null,
    screenshot_after: null,
  };

  let browserContextId = null;
  let targetId = null;
  let sessionId = null;
  let stepLabel = 'init';
  const pageErrors = [];
  const httpErrors = [];

  try {
    const ctx = await cdp.send('Target.createBrowserContext', { disposeOnDetach: false });
    browserContextId = ctx.browserContextId;
    const target = await cdp.send('Target.createTarget', {
      url: 'about:blank',
      browserContextId,
      width: vw,
      height: vh,
    });
    targetId = target.targetId;
    const attached = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
    sessionId = attached.sessionId;

    cdp.on('Runtime.exceptionThrown', params => {
      const desc = params.exceptionDetails?.exception?.description || params.exceptionDetails?.text || 'Uncaught exception';
      pageErrors.push(String(desc).slice(0, 300));
    }, sessionId);
    cdp.on('Log.entryAdded', params => {
      const entry = params.entry;
      if (entry?.level === 'error' && entry.text) {
        const src = entry.url || '';
        if (src.endsWith('/favicon.ico')) return;
        pageErrors.push(String(entry.text).slice(0, 300));
      }
    }, sessionId);
    cdp.on('Network.responseReceived', params => {
      const url = params.response?.url || '';
      const status = params.response?.status || 0;
      if (status >= 400 && isSameOrigin(url, origin) && !new URL(url).pathname.endsWith('/favicon.ico')) {
        httpErrors.push(`HTTP ${status} ${url}`);
      }
    }, sessionId);
    cdp.on('Network.loadingFailed', params => {
      if (params.canceled) return;
      const errText = params.errorText || 'Network loading failed';
      if (errText === 'net::ERR_ABORTED') return;
      httpErrors.push(`FAILED ${errText}`);
    }, sessionId);

    await cdp.send('Page.enable', {}, sessionId);
    await cdp.send('Runtime.enable', {}, sessionId);
    await cdp.send('Network.enable', {}, sessionId);
    await cdp.send('Log.enable', {}, sessionId).catch(() => {});
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true }, sessionId);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: vw,
      height: vh,
      deviceScaleFactor: dpr,
      mobile,
    }, sessionId);
    await cdp.send('Emulation.setTouchEmulationEnabled', {
      enabled: touch,
      maxTouchPoints: touch ? 5 : 1,
    }, sessionId);
    await cdp.send('Emulation.setEmulatedMedia', {
      features: [{ name: 'prefers-reduced-motion', value: reducedMotion }],
    }, sessionId);

    const fontScale = Number(profile.root_font_scale ?? 100);
    if (!Number.isFinite(fontScale) || fontScale <= 0) {
      throw new Error(`Invalid root_font_scale: ${profile.root_font_scale}`);
    }
    if (fontScale !== 100) {
      await cdp.send('Page.addScriptToEvaluateOnNewDocument', {
        source: `(() => {
          const factor = ${fontScale} / 100;
          const apply = () => {
            const root = document.documentElement;
            if (!root) return;
            const prev = root.style.getPropertyValue('font-size');
            root.style.removeProperty('font-size');
            const base = parseFloat(getComputedStyle(root).fontSize) || 16;
            const scaled = Math.round(base * factor * 100) / 100;
            root.style.setProperty('font-size', scaled + 'px', 'important');
            void prev;
          };
          if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', apply, { once: true });
          } else {
            apply();
          }
        })();`,
      }, sessionId);
    }

    stepLabel = 'navigate';
    const fullUrl = new URL(scenario.url || '/', job.base_url).toString();
    await cdp.send('Page.navigate', { url: fullUrl }, sessionId);
    const loaded = await waitForPageLoad(cdp, sessionId, 20000);
    if (!loaded) {
      result.findings.push({
        kind: 'page_error',
        severity: 'warn',
        element: 'document',
        message: 'Page did not reach readyState="complete" within 20s',
        box: null,
      });
    }
    await settlePaint(cdp, sessionId);

    // Run setup steps
    for (let si = 0; si < (scenario.setup || []).length; si++) {
      const step = scenario.setup[si];
      stepLabel = `setup[${si}]:${step.op}`;
      if (step.device && step.device !== deviceKind) continue;
      if (step.op === 'wait') {
        await sleep(step.ms ?? 200);
      } else if (step.op === 'wait_for') {
        const ok = await waitForCondition(cdp, sessionId, step.value || step.selector, step.timeout_ms ?? 10000);
        if (!ok) throw new Error(`setup wait_for timed out: ${JSON.stringify(step.value || step.selector)}`);
      } else if (step.op === 'eval') {
        await evalJs(cdp, sessionId, step.value, true);
      } else if (step.op === 'click' || step.op === 'tap') {
        const { target } = await scrollIntoUnobstructedView(cdp, sessionId, step.selector, { allowScroll: true });
        if (!target) throw new Error(`setup ${step.op} target missing: ${step.selector}`);
        if (!target.inViewport) {
          throw new Error(`setup ${step.op} target remained outside viewport: ${step.selector}`);
        }
        if (!target.centre_hit) {
          result.findings.push({
            kind: 'click_intercepted',
            severity: 'warn',
            element: step.selector,
            message: `Setup ${step.op} center (${Math.round(target.cx)}, ${Math.round(target.cy)}) was intercepted by ${target.hit_desc || 'nothing'}`,
            box: target.rect,
          });
        }
        await dispatchClick(cdp, sessionId, target.cx, target.cy, step.op === 'tap' || touch);
        await sleep(100);
      } else if (step.op === 'fill') {
        await evalJs(cdp, sessionId, `(() => {
          const el = document.querySelector(${JSON.stringify(step.selector)});
          if (!el) throw new Error('fill target missing');
          el.focus();
          el.value = ${JSON.stringify(step.value)};
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        })()`);
      } else if (step.op === 'press') {
        await dispatchKeyChord(cdp, sessionId, step.value);
        await sleep(80);
      } else {
        throw new Error(`Unknown setup op: ${step.op}`);
      }
      await settlePaint(cdp, sessionId);
    }

    if (scenario.ready) {
      const readyOk = await waitForCondition(cdp, sessionId, scenario.ready, scenario.ready_timeout_ms ?? 10000);
      if (!readyOk) throw new Error(`scenario.ready timed out: ${JSON.stringify(scenario.ready)}`);
    }
    await settlePaint(cdp, sessionId);

    // Audit current screen (screenshot + mechanical checks + pixel-sampled contrast)
    const auditShot = await cdp.send('Page.captureScreenshot', { format: 'png' }, sessionId);
    const auditPngBuf = Buffer.from(auditShot.data, 'base64');
    const decodedPng = decodePng(auditPngBuf);

    const minFontPx = mobile ? (scenario.min_font_mobile ?? 13) : (scenario.min_font_desktop ?? 12);
    const audit = await runMechanicalAudit(cdp, sessionId, {
      mobile,
      min_font_px: minFontPx,
      min_target_mobile: scenario.min_target_mobile ?? 44,
      min_target_desktop: scenario.min_target_desktop ?? 24,
      allow_horizontal_scroll: scenario.allow_horizontal_scroll || [],
      except_small_targets: scenario.except_small_targets || [],
      skip_disabled_contrast: scenario.skip_disabled_contrast !== false,
    });

    result.scope = audit.scope;
    result.overflow_px = audit.overflow_px;
    result.controls_count = audit.controls_count;
    result.font_samples = audit.font_samples;
    result.contrast_candidates_total = audit.contrast_candidates_total || 0;
    result.contrast_truncated = Boolean(audit.contrast_truncated);
    result.contrast_unparsed = audit.contrast_unparsed || 0;
    result.findings.push(...audit.findings);

    // Use actual PNG-to-viewport scale (handles fractional zoom & pages lacking <meta name="viewport">).
    const scaleX = audit.viewport.width > 0 ? decodedPng.width / audit.viewport.width : dpr;
    const scaleY = audit.viewport.height > 0 ? decodedPng.height / audit.viewport.height : dpr;
    let contrastChecked = 0;
    for (const cand of audit.contrast_candidates || []) {
      const sample = sampleBackgroundContrast(decodedPng, cand.box, { scaleX, scaleY }, cand.fgRgba);
      if (!sample) continue;
      contrastChecked++;
      const ratio = Math.round(sample.contrast * 100) / 100;
      if (ratio < cand.threshold) {
        result.findings.push({
          kind: 'low_contrast',
          severity: cand.severity,
          element: cand.element,
          message: `Contrast ${ratio}:1 below ${cand.threshold}:1 for "${cand.text}" (fg rgb(${sample.fgEffectiveRgb.join(',')}) on bg rgb(${sample.bgRgb.join(',')}))`,
          value: ratio,
          threshold: cand.threshold,
          fg: sample.fgEffectiveRgb,
          bg: sample.bgRgb,
          box: cand.box,
        });
      }
    }
    result.contrast_checked = contrastChecked;

    let anyScrolled = false;
    if (scenario.action) {
      const actionRes = await runActionCheck(cdp, sessionId, scenario.action, profile);
      result.action = actionRes.info;
      result.findings.push(...actionRes.findings);
      if (actionRes.scrolled) anyScrolled = true;
    }

    if (scenario.keyboard && (!touch || scenario.keyboard.allow_touch === true)) {
      const kbRes = await runKeyboardCheck(cdp, sessionId, scenario.keyboard, vw, vh);
      result.keyboard = kbRes.info;
      result.findings.push(...kbRes.findings);
      if (kbRes.scrolled) anyScrolled = true;
    }

    for (const err of pageErrors) {
      result.findings.push({
        kind: 'page_error',
        severity: 'fail',
        element: 'page',
        message: `Uncaught page error: ${err}`,
        box: null,
      });
    }
    for (const err of httpErrors) {
      result.findings.push({
        kind: 'page_error',
        severity: 'fail',
        element: 'network',
        message: `Same-origin HTTP error: ${err}`,
        box: null,
      });
    }

    const hasFail = result.findings.some(f => f.severity === 'fail');
    const hasWarn = result.findings.some(f => f.severity === 'warn');
    result.status = hasFail ? 'fail' : hasWarn ? 'warn' : 'pass';

    const saveShot = job.screenshots === 'all' || (job.screenshots === 'fail' && (hasFail || hasWarn));
    if (saveShot && job.screenshot_dir) {
      mkdirSync(job.screenshot_dir, { recursive: true });
      const filename = `${scenario.id}__${profile.id}.png`;
      writeFileSync(join(job.screenshot_dir, filename), auditPngBuf);
      result.screenshot = `screenshots/${filename}`;

      if (anyScrolled && result.findings.some(f => f.post_scroll)) {
        try {
          const afterShot = await cdp.send('Page.captureScreenshot', { format: 'png' }, sessionId);
          const afterName = `${scenario.id}__${profile.id}__after.png`;
          writeFileSync(join(job.screenshot_dir, afterName), Buffer.from(afterShot.data, 'base64'));
          result.screenshot_after = `screenshots/${afterName}`;
        } catch {
          // Non-fatal if page closed after action check.
        }
      }
    }
  } catch (err) {
    result.status = 'error';
    result.error = `[${stepLabel}] ${String(err?.message || err)}`.slice(0, 800);
    result.findings.push({
      kind: 'setup_error',
      severity: 'fail',
      element: 'driver',
      message: result.error,
      box: null,
    });
    for (const pe of pageErrors) {
      result.findings.push({
        kind: 'page_error',
        severity: 'fail',
        element: 'page',
        message: `Uncaught page error: ${pe}`,
        box: null,
      });
    }
    for (const he of httpErrors) {
      result.findings.push({
        kind: 'page_error',
        severity: 'fail',
        element: 'network',
        message: `Same-origin HTTP error: ${he}`,
        box: null,
      });
    }
  } finally {
    if (sessionId) {
      cdp.offSession(sessionId);
      await cdp.send('Target.detachFromTarget', { sessionId }, undefined, 2000).catch(() => {});
    }
    if (targetId) {
      await cdp.send('Target.closeTarget', { targetId }, undefined, 2000).catch(() => {});
    }
    if (browserContextId) {
      await cdp.send('Target.disposeBrowserContext', { browserContextId }, undefined, 2000).catch(() => {});
    }
    result.duration_ms = Date.now() - startMs;
  }

  return result;
}

function shouldRelaunch(cell, cdp) {
  if (cdp.closed) return true;
  if (cell.status !== 'error') return false;
  const msg = String(cell.error || '');
  return msg.includes('CDP timeout')
    || msg.includes('CDP connection closed')
    || msg.includes('CDP already closed')
    || msg.includes('CDP client closed');
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const job = JSON.parse(readFileSync(resolve(args.job), 'utf8'));
  const browserPath = findBrowser(job.browser);

  let browser = await launchBrowser(browserPath, { prefix: 'percept-stress-' });
  let cdp = new CdpClient(browser.wsUrl);
  const cells = [];
  let browserVersion = null;
  let shuttingDown = false;
  let relaunchCount = 0;

  const cleanup = async () => {
    if (shuttingDown) return;
    shuttingDown = true;
    cdp.close();
    await browser.close(cdp);
  };
  const onSignal = sig => {
    cleanup().finally(() => process.exit(sig === 'SIGINT' ? 130 : 143));
  };
  process.once('SIGINT', onSignal);
  process.once('SIGTERM', onSignal);

  try {
    await cdp.ready;
    const version = await cdp.send('Browser.getVersion');
    browserVersion = version.product || null;

    for (const scenario of job.scenarios) {
      for (const profile of job.profiles) {
        const device = profile.mobile ? 'mobile' : 'desktop';
        if (scenario.devices && !scenario.devices.includes(device)) continue;
        if (scenario.profiles && !scenario.profiles.includes(profile.id)) continue;
        const cell = await runCell(cdp, job, scenario, profile);
        cells.push(cell);
        if (shouldRelaunch(cell, cdp) && relaunchCount < MAX_CONSECUTIVE_RELAUNCH) {
          relaunchCount++;
          cdp.close();
          await browser.close(cdp);
          browser = await launchBrowser(browserPath, { prefix: 'percept-stress-' });
          cdp = new CdpClient(browser.wsUrl);
          await cdp.ready;
        } else if (cell.status !== 'error') {
          relaunchCount = 0;
        }
      }
    }
  } finally {
    process.off('SIGINT', onSignal);
    process.off('SIGTERM', onSignal);
    await cleanup();
  }

  atomicWriteJsonSync(resolve(args.out), {
    browser_path: browserPath,
    browser_version: browserVersion,
    cells,
  });
}

main().catch(err => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
