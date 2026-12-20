import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { decodePng, pixelDiffStats, sampleBackgroundContrast } from './png_util.mjs';

const KEY_DEFS = {
  Tab: { key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 },
  Escape: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 },
  Enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' },
  Space: { key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: ' ' },
  ArrowDown: { key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 },
  ArrowUp: { key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38 },
  ArrowLeft: { key: 'ArrowLeft', code: 'ArrowLeft', windowsVirtualKeyCode: 37 },
  ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 },
  Home: { key: 'Home', code: 'Home', windowsVirtualKeyCode: 36 },
  End: { key: 'End', code: 'End', windowsVirtualKeyCode: 35 },
};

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

function findBrowser(explicitPath) {
  const candidates = [];
  if (explicitPath) candidates.push(explicitPath);
  if (process.env.PERCEPT_BROWSER) candidates.push(process.env.PERCEPT_BROWSER);
  candidates.push(
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/usr/bin/microsoft-edge',
  );
  const localAppData = process.env.LOCALAPPDATA;
  if (localAppData) {
    const msPw = join(localAppData, 'ms-playwright');
    if (existsSync(msPw)) {
      for (const entry of readdirSync(msPw).sort().reverse()) {
        if (entry.startsWith('chromium-')) {
          candidates.push(join(msPw, entry, 'chrome-win64', 'chrome.exe'));
          candidates.push(join(msPw, entry, 'chrome-win', 'chrome.exe'));
        }
      }
    }
  }
  const found = candidates.find(p => p && existsSync(p));
  if (!found) {
    throw new Error('No Chromium/Chrome/Edge executable found. Set PERCEPT_BROWSER or pass --browser.');
  }
  return found;
}

async function removeDirWithRetry(dirPath) {
  for (let attempt = 0; attempt < 12; attempt++) {
    try {
      rmSync(dirPath, { recursive: true, force: true });
      if (!existsSync(dirPath)) return;
    } catch {
      // Transient Windows file lock after browser exit.
    }
    await sleep(150);
  }
}

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.closed = false;

    this.ready = new Promise((resolveReady, rejectReady) => {
      const timer = setTimeout(() => rejectReady(new Error('CDP WebSocket open timeout')), 15000);
      this.ws.addEventListener('open', () => {
        clearTimeout(timer);
        resolveReady();
      });
      this.ws.addEventListener('error', err => {
        clearTimeout(timer);
        rejectReady(new Error(`CDP WebSocket error: ${err?.message || 'unknown'}`));
      });
    });

    this.ws.addEventListener('message', event => {
      const msg = JSON.parse(String(event.data));
      if (msg.id) {
        const entry = this.pending.get(msg.id);
        if (!entry) return;
        this.pending.delete(msg.id);
        clearTimeout(entry.timer);
        if (msg.error) entry.reject(new Error(`${entry.method}: ${msg.error.message}`));
        else entry.resolve(msg.result ?? {});
      } else if (msg.method) {
        const key = `${msg.sessionId || ''}:${msg.method}`;
        const handlers = this.listeners.get(key);
        if (handlers) {
          for (const handler of handlers) handler(msg.params ?? {});
        }
      }
    });

    this.ws.addEventListener('close', () => {
      this.closed = true;
      for (const entry of this.pending.values()) {
        clearTimeout(entry.timer);
        entry.reject(new Error('CDP connection closed'));
      }
      this.pending.clear();
    });
  }

  on(method, handler, sessionId = '') {
    const key = `${sessionId}:${method}`;
    let list = this.listeners.get(key);
    if (!list) {
      list = [];
      this.listeners.set(key, list);
    }
    list.push(handler);
  }

  offSession(sessionId) {
    const prefix = `${sessionId}:`;
    for (const key of [...this.listeners.keys()]) {
      if (key.startsWith(prefix)) this.listeners.delete(key);
    }
  }

  send(method, params = {}, sessionId = undefined, timeoutMs = 20000) {
    if (this.closed) return Promise.reject(new Error(`CDP already closed before ${method}`));
    const id = this.nextId++;
    const payload = sessionId ? { id, method, params, sessionId } : { id, method, params };
    return new Promise((resolveCmd, rejectCmd) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        rejectCmd(new Error(`CDP timeout after ${timeoutMs}ms: ${method}`));
      }, timeoutMs);
      this.pending.set(id, { method, resolve: resolveCmd, reject: rejectCmd, timer });
      this.ws.send(JSON.stringify(payload));
    });
  }

  close() {
    try {
      this.ws.close();
    } catch {
      // ignore
    }
  }
}

async function launchBrowser(executable) {
  const userDataDir = mkdtempSync(join(tmpdir(), 'percept-stress-'));
  const args = [
    '--headless=new',
    '--disable-gpu',
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-background-networking',
    '--disable-renderer-backgrounding',
    '--disable-dev-shm-usage',
    '--mute-audio',
    '--remote-debugging-port=0',
    `--user-data-dir=${userDataDir}`,
    'about:blank',
  ];
  const proc = spawn(executable, args, {
    stdio: ['ignore', 'ignore', 'pipe'],
    windowsHide: true,
  });

  let wsUrl;
  let stderrBuf = '';
  try {
    wsUrl = await new Promise((resolveUrl, rejectUrl) => {
      const timer = setTimeout(() => rejectUrl(new Error(`Browser failed to expose CDP endpoint.\n${stderrBuf.slice(-1000)}`)), 20000);
      proc.on('exit', code => {
        clearTimeout(timer);
        rejectUrl(new Error(`Browser exited early with code ${code}.\n${stderrBuf.slice(-1000)}`));
      });
      proc.on('error', err => {
        clearTimeout(timer);
        rejectUrl(err);
      });
      proc.stderr.setEncoding('utf8').on('data', chunk => {
        stderrBuf += chunk;
        const match = stderrBuf.match(/DevTools listening on (ws:\/\/[^\s]+)/);
        if (match) {
          clearTimeout(timer);
          resolveUrl(match[1]);
        }
      });
    });
  } catch (err) {
    try { proc.kill('SIGKILL'); } catch { /* ignore */ }
    await removeDirWithRetry(userDataDir);
    throw err;
  }

  const close = async () => {
    const exited = new Promise(resolveExit => {
      if (proc.exitCode !== null) return resolveExit();
      proc.once('exit', resolveExit);
    });
    try { proc.kill(); } catch { /* ignore */ }
    const killTimer = sleep(2500).then(() => {
      if (proc.exitCode === null) {
        try { proc.kill('SIGKILL'); } catch { /* ignore */ }
      }
    });
    await Promise.race([exited, killTimer]);
    await exited.catch(() => {});
    await removeDirWithRetry(userDataDir);
  };

  return { wsUrl, close, proc };
}

async function evalJs(cdp, sessionId, expression, awaitPromise = true) {
  const res = await cdp.send(
    'Runtime.evaluate',
    { expression, awaitPromise, returnByValue: true },
    sessionId,
  );
  if (res.exceptionDetails) {
    const desc = res.exceptionDetails.exception?.description || res.exceptionDetails.text || 'JS error';
    throw new Error(desc);
  }
  return res.result?.value;
}

async function waitForPageLoad(cdp, sessionId, timeoutMs = 15000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    try {
      const state = await evalJs(cdp, sessionId, 'document.readyState', false);
      if (state === 'complete') return;
    } catch {
      // Page still transitioning.
    }
    await sleep(50);
  }
}

async function settlePaint(cdp, sessionId) {
  await evalJs(
    cdp,
    sessionId,
    '(async () => { if (document.fonts?.ready) await document.fonts.ready; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); })()',
  );
}

async function dispatchKey(cdp, sessionId, keyName, modifiers = 0) {
  const def = KEY_DEFS[keyName] || { key: keyName, code: keyName, windowsVirtualKeyCode: keyName.length === 1 ? keyName.toUpperCase().charCodeAt(0) : 0 };
  await cdp.send('Input.dispatchKeyEvent', {
    type: 'rawKeyDown',
    modifiers,
    key: def.key,
    code: def.code,
    windowsVirtualKeyCode: def.windowsVirtualKeyCode,
    nativeVirtualKeyCode: def.windowsVirtualKeyCode,
    ...(def.text ? { text: def.text, unmodifiedText: def.text } : {}),
  }, sessionId);
  if (def.text) {
    await cdp.send('Input.dispatchKeyEvent', {
      type: 'char',
      modifiers,
      key: def.key,
      code: def.code,
      text: def.text,
      unmodifiedText: def.text,
    }, sessionId);
  }
  await cdp.send('Input.dispatchKeyEvent', {
    type: 'keyUp',
    modifiers,
    key: def.key,
    code: def.code,
    windowsVirtualKeyCode: def.windowsVirtualKeyCode,
    nativeVirtualKeyCode: def.windowsVirtualKeyCode,
  }, sessionId);
}

async function dispatchClick(cdp, sessionId, x, y, useTouch = false) {
  if (useTouch) {
    await cdp.send('Input.dispatchTouchEvent', {
      type: 'touchStart',
      touchPoints: [{ x, y }],
    }, sessionId);
    await cdp.send('Input.dispatchTouchEvent', {
      type: 'touchEnd',
      touchPoints: [],
    }, sessionId);
  } else {
    await cdp.send('Input.dispatchMouseEvent', {
      type: 'mouseMoved', x, y, button: 'none', clickCount: 0,
    }, sessionId);
    await cdp.send('Input.dispatchMouseEvent', {
      type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1,
    }, sessionId);
    await cdp.send('Input.dispatchMouseEvent', {
      type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1,
    }, sessionId);
  }
}

async function waitForCondition(cdp, sessionId, spec, timeoutMs = 10000) {
  const end = Date.now() + timeoutMs;
  const isSelector = typeof spec === 'object' && spec !== null && spec.selector;
  const expr = isSelector
    ? `(() => { const el = document.querySelector(${JSON.stringify(spec.selector)}); if (!el) return false; if (${JSON.stringify(spec.state === 'hidden')}) return !el.checkVisibility({opacityProperty:true, visibilityProperty:true}); return el.checkVisibility({opacityProperty:true, visibilityProperty:true}); })()`
    : typeof spec === 'string' && spec.trim()
      ? (spec.trim().startsWith('js:') ? spec.trim().slice(3) : `(() => { const el = document.querySelector(${JSON.stringify(spec)}); return Boolean(el && el.checkVisibility({opacityProperty:true, visibilityProperty:true})); })()`)
      : 'true';

  while (Date.now() < end) {
    try {
      const ok = await evalJs(cdp, sessionId, expr, true);
      if (ok) return true;
    } catch {
      // Retry until timeout.
    }
    await sleep(60);
  }
  return false;
}

async function elementCenter(cdp, sessionId, selector, scrollIfNeeded = false) {
  const scrolled = await evalJs(cdp, sessionId, `(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return null;
    let didScroll = false;
    if (${scrollIfNeeded ? 'true' : 'false'}) {
      const r0 = el.getBoundingClientRect();
      if (r0.bottom <= 0 || r0.top >= innerHeight || r0.right <= 0 || r0.left >= innerWidth) {
        el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
        didScroll = true;
      }
    }
    return didScroll;
  })()`);
  if (scrolled === null) return null;
  if (scrolled) await settlePaint(cdp, sessionId);
  return evalJs(cdp, sessionId, `(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2, rect: { x: r.x, y: r.y, width: r.width, height: r.height } };
  })()`);
}

async function runMechanicalAudit(cdp, sessionId, options) {
  const payload = JSON.stringify(options);
  return evalJs(cdp, sessionId, `((opts) => {
    const CONTROLS = 'button, a[href], input:not([type=hidden]), select, textarea, summary, [role=button], [role=link], [role=tab], [role=menuitem], [role=menuitemcheckbox], [role=menuitemradio], [role=checkbox], [role=radio], [role=switch], [contenteditable=true]';
    const vw = innerWidth;
    const vh = innerHeight;
    const modal = [...document.querySelectorAll('dialog[open]')].at(-1);
    const scope = modal || document.body;
    const findings = [];
    const textCandidates = [];
    const fontSamples = {};

    const toBox = r => ({ x: Math.round(r.x * 10) / 10, y: Math.round(r.y * 10) / 10, width: Math.round(r.width * 10) / 10, height: Math.round(r.height * 10) / 10 });
    const round1 = n => Math.round(n * 10) / 10;
    const isHiddenTree = el => Boolean(el.closest('[inert], [aria-hidden=true], script, style, noscript, template'));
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
      for (let cur = el; cur && cur !== document.body && cur !== document.documentElement; cur = cur.parentElement) {
        if (isSrOnlyBox(cur)) return true;
      }
      return false;
    };
    const hasOwnText = el => [...el.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0);
    const cleanText = s => (s || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
    const elName = el => {
      const tag = el.tagName.toLowerCase();
      const id = el.id ? '#' + el.id : '';
      const cls = (!id && typeof el.className === 'string' && el.className.trim())
        ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.')
        : '';
      const txt = cleanText(el.getAttribute('aria-label') || el.textContent || el.getAttribute('placeholder') || el.title || '').slice(0, 32);
      return tag + id + cls + (txt ? ' "' + txt + '"' : '');
    };
    const cssPath = el => {
      if (el.id) return '#' + el.id;
      const parts = [];
      let cur = el;
      for (let i = 0; cur && cur !== document.body && i < 4; i++, cur = cur.parentElement) {
        let seg = cur.tagName.toLowerCase();
        if (cur.id) { parts.unshift('#' + cur.id); break; }
        const idx = cur.parentElement ? [...cur.parentElement.children].filter(c => c.tagName === cur.tagName).indexOf(cur) : 0;
        if (idx > 0) seg += ':nth-of-type(' + (idx + 1) + ')';
        parts.unshift(seg);
      }
      return parts.join(' > ');
    };
    const parseColor = str => {
      const m = String(str || '').match(/^rgba?\\((\\d+(?:\\.\\d+)?),\\s*(\\d+(?:\\.\\d+)?),\\s*(\\d+(?:\\.\\d+)?)(?:,\\s*(\\d+(?:\\.\\d+)?))?\\)$/);
      if (!m) return null;
      return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
    };
    const effectiveOpacity = el => {
      let op = 1;
      for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) {
        const val = parseFloat(getComputedStyle(cur).opacity);
        if (Number.isFinite(val)) op *= val;
      }
      return op;
    };
    const isIconOnly = text => {
      const t = text.replace(/\\s+/g, '');
      if (!t || t.length > 2) return false;
      return !/[A-Za-z0-9]/.test(t);
    };
    const inAllowedScrollStrip = el => {
      const strips = opts.allow_horizontal_scroll || [];
      for (const sel of strips) {
        const strip = el.parentElement?.closest(sel);
        if (!strip) continue;
        const sr = strip.getBoundingClientRect();
        if (sr.left >= -2 && sr.right <= vw + 2) return true;
      }
      return false;
    };
    const inExceptSmall = el => (opts.except_small_targets || []).some(sel => el.matches(sel));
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
      for (let cur = el.parentElement; cur && cur !== document.documentElement; cur = cur.parentElement) {
        if (cur.matches(':modal')) break;
        const cs = getComputedStyle(cur);
        const clipsX = cs.overflowX === 'hidden' || cs.overflowX === 'clip' || cs.overflowX === 'auto' || cs.overflowX === 'scroll';
        const clipsY = cs.overflowY === 'hidden' || cs.overflowY === 'clip' || cs.overflowY === 'auto' || cs.overflowY === 'scroll';
        if (clipsX || clipsY) {
          const cr = cur.getBoundingClientRect();
          if (clipsX) {
            left = Math.max(left, cr.left + cur.clientLeft);
            right = Math.min(right, cr.left + cur.clientLeft + cur.clientWidth);
          }
          if (clipsY) {
            top = Math.max(top, cr.top + cur.clientTop);
            bottom = Math.min(bottom, cr.top + cur.clientTop + cur.clientHeight);
          }
        }
      }
      if (right - left <= 1 || bottom - top <= 1) return null;
      return { left, top, right, bottom, width: right - left, height: bottom - top };
    };
    const fixedStickyRoot = el => {
      let top = null;
      for (let cur = el; cur && cur !== document.body && cur !== document.documentElement; cur = cur.parentElement) {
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
        const hit = document.elementFromPoint(x, y);
        return Boolean(hit && (el.contains(hit) || hit.contains(el)));
      });
    };
    const isHitThrough = (el, r) => {
      const cx = Math.max(0, Math.min(vw - 1, r.left + r.width / 2));
      const cy = Math.max(0, Math.min(vh - 1, r.top + r.height / 2));
      if (cx < 0 || cy < 0 || cx >= vw || cy >= vh) return false;
      const topEl = document.elementFromPoint(cx, cy);
      return Boolean(topEl && (el.contains(topEl) || topEl.contains(el)));
    };
    const sameHitLayer = (a, b, va, vb) => {
      if (fixedStickyRoot(a) !== fixedStickyRoot(b)) return false;
      const ix0 = Math.max(va.left, vb.left);
      const iy0 = Math.max(va.top, vb.top);
      const ix1 = Math.min(va.right, vb.right);
      const iy1 = Math.min(va.bottom, vb.bottom);
      const mx = (ix0 + ix1) / 2;
      const my = (iy0 + iy1) / 2;
      if (mx < 0 || my < 0 || mx >= vw || my >= vh) return false;
      const hit = document.elementFromPoint(mx, my);
      if (!hit || (!a.contains(hit) && !b.contains(hit))) return false;
      return isControlExposed(a, va) && isControlExposed(b, vb);
    };
    const isClippedByAncestor = (el, rect) => {
      let clipL = -Infinity, clipT = -Infinity, clipR = Infinity, clipB = Infinity;
      let hasClip = false;
      for (let cur = el.parentElement; cur && cur !== document.documentElement; cur = cur.parentElement) {
        if (cur.matches(':modal')) break;
        const cs = getComputedStyle(cur);
        const cx = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
        const cy = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
        if (cx || cy) {
          const cr = cur.getBoundingClientRect();
          if (cx) {
            clipL = Math.max(clipL, cr.left + cur.clientLeft);
            clipR = Math.min(clipR, cr.left + cur.clientLeft + cur.clientWidth);
            hasClip = true;
          }
          if (cy) {
            clipT = Math.max(clipT, cr.top + cur.clientTop);
            clipB = Math.min(clipB, cr.top + cur.clientTop + cur.clientHeight);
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

    // Collect visible controls in active scope
    const allControls = [...new Set([
      ...(scope.matches?.(CONTROLS) ? [scope] : []),
      ...scope.querySelectorAll(CONTROLS),
    ])].filter(el => isVisibleEl(el) && !isSrOnly(el));

    // Also detect open modal overflow/offscreen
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

    // 2. Clipped / truncated text + small text + font samples + contrast candidates
    const clippedSeen = new Set();
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_ELEMENT);
    let node = scope;
    while (node) {
      if (node.nodeType === 1 && !node.matches('script, style, noscript, template, svg, svg *') && isVisibleEl(node) && !isSrOnly(node)) {
        const cs = getComputedStyle(node);
        const own = hasOwnText(node);
        const rawText = own ? [...node.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(' ') : '';
        const text = cleanText(rawText);

        // Check self clipping/truncation
        const clipsX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
        const clipsY = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
        const isFormInput = node.matches('input, textarea, select');
        if (!isFormInput && (clipsX || clipsY) && node.textContent.trim().length > 0) {
          const overX = clipsX && node.scrollWidth > node.clientWidth + 2 && node.clientWidth > 0;
          const overY = clipsY && node.scrollHeight > node.clientHeight + 2 && node.clientHeight > 0;
          const r = node.getBoundingClientRect();
          const onScreen = r.bottom > 0 && r.top < vh && r.right > 0 && r.left < vw;
          const ancestorClipped = [...clippedSeen].some(anc => anc.contains(node));
          if (onScreen && (overX || overY) && !ancestorClipped && !inAllowedScrollStrip(node)) {
            const isEllipsis = overX && !overY && cs.textOverflow === 'ellipsis' && cs.whiteSpace === 'nowrap';
            // Skip container-level clips where descendant isn't actually direct clipped text if an ellipsis/overflow is on a large card wrapper with only whitespace
            const hasDirectOverflow = own || (node.querySelector('span, a, button, label, p, h1, h2, h3, h4, strong, em') !== null);
            if (hasDirectOverflow) {
              // Confirm at least one word range actually exceeds this box or ancestor clips
              const overPx = Math.max(overX ? node.scrollWidth - node.clientWidth : 0, overY ? node.scrollHeight - node.clientHeight : 0);
              const kind = isEllipsis ? 'truncated_label' : 'clipped_text';
              findings.push({
                kind,
                severity: isEllipsis ? 'warn' : 'fail',
                element: elName(node),
                message: (isEllipsis ? 'Text truncated with ellipsis: ' : 'Text clipped by overflow container: ')
                  + '"' + cleanText(node.textContent).slice(0, 40) + '" (+' + Math.round(overPx) + ' px)',
                value: Math.round(overPx),
                threshold: 2,
                box: toBox(r),
              });
              clippedSeen.add(node);
            }
          }
        }

        // Direct-text checks: ancestor word range clipping, small_text, font_samples, contrast
        if (own && text.length > 0 && !isIconOnly(text)) {
          const range = document.createRange();
          const textNode = [...node.childNodes].find(n => n.nodeType === 3 && n.textContent.trim().length > 0);
          if (textNode) {
            range.selectNodeContents(textNode);
            const rects = [...range.getClientRects()].filter(rr => rr.width > 1 && rr.height > 1);
            if (rects.length > 0) {
              const firstRect = rects[0];
              const onScreen = firstRect.bottom > 0 && firstRect.top < vh && firstRect.right > 0 && firstRect.left < vw;
              const nodeRect = node.getBoundingClientRect();

              // Range escaping horizontal/vertical ancestor clip
              if (onScreen && !inAllowedScrollStrip(node) && ![...clippedSeen].some(anc => anc.contains(node))) {
                const clip = isClippedByAncestor(node, nodeRect);
                if (clip && !node.closest('input, textarea, select') && cs.textOverflow !== 'ellipsis') {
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

              // Contrast candidates (on-screen, not opacity-0, not disabled unless requested)
              const effOp = effectiveOpacity(node);
              const disabled = Boolean(node.closest(':disabled, [aria-disabled=true]'));
              const fg = parseColor(cs.color);
              if (onScreen && effOp > 0.05 && fg && (!opts.skip_disabled_contrast || !disabled)) {
                const isInteractive = Boolean(node.closest('button, a, label, summary, [role=button], [role=tab], [role=menuitem]'));
                const isHeading = /^H[1-6]$/.test(node.tagName);
                const isAlert = Boolean(node.closest('[role=alert], .error, .warn'));
                const priority = isInteractive ? 0 : isHeading ? 1 : isAlert ? 2 : 3;
                const weight = parseFloat(cs.fontWeight) || 400;
                const isLarge = fontSize >= 18.66 || (fontSize >= 14 && weight >= 700);
                // Measure one word box if available for clean background perimeter
                const wordMatch = textNode.textContent.match(/\\S+/);
                let sampleBox = firstRect;
                if (wordMatch) {
                  const wr = document.createRange();
                  wr.setStart(textNode, wordMatch.index);
                  wr.setEnd(textNode, wordMatch.index + wordMatch[0].length);
                  const wRects = [...wr.getClientRects()].filter(rr => rr.width > 1 && rr.height > 1);
                  if (wRects.length) sampleBox = wRects[0];
                }
                const fullyInViewport = sampleBox.left >= 0 && sampleBox.top >= 0 && sampleBox.right <= vw && sampleBox.bottom <= vh;
                if (fullyInViewport && isHitThrough(node, sampleBox)) {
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
                    box: toBox(sampleBox),
                  });
                }
              }
            }
          }
        }
      }
      node = walker.nextNode();
    }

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

    // 4. Control overlap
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
    const cappedContrast = textCandidates.slice(0, 120);

    return {
      viewport: { width: vw, height: vh },
      scope: modal ? ('dialog#' + (modal.id || 'modal')) : 'body',
      overflow_px: Math.max(0, overflowPx),
      controls_count: allControls.length,
      findings,
      font_samples: fontSamples,
      contrast_candidates: cappedContrast,
    };
  })(${payload})`);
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
      return { info, findings };
    }
  }

  const measure = () => evalJs(cdp, sessionId, `(() => {
    const el = document.querySelector(${JSON.stringify(actionSpec.selector)});
    if (!el || (typeof el.checkVisibility === 'function' && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true }))) return null;
    const r = el.getBoundingClientRect();
    const absTop = r.top + scrollY;
    const cx = r.x + r.width / 2;
    const cy = r.y + r.height / 2;
    const inView = r.right > 0 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight;
    const hit = inView ? document.elementFromPoint(cx, cy) : null;
    const hitDesc = hit ? (hit.tagName.toLowerCase() + (hit.id ? '#' + hit.id : '') + (hit.className && typeof hit.className === 'string' ? '.' + hit.className.trim().split(/\\s+/)[0] : '')) : null;
    return {
      rect: { x: Math.round(r.x * 10) / 10, y: Math.round(r.y * 10) / 10, width: Math.round(r.width * 10) / 10, height: Math.round(r.height * 10) / 10 },
      cx, cy, absTop, scrollY, innerHeight, inView,
      font_css_px: Math.round(parseFloat(getComputedStyle(el).fontSize) * 10) / 10,
      centre_hit: Boolean(hit && (el.contains(hit) || hit.contains(el))),
      hit_desc: hitDesc,
    };
  })()`);

  let target = await measure();
  if (!target) {
    findings.push({
      kind: 'action_verify_failed',
      severity: 'fail',
      element: actionSpec.selector,
      message: `Target element "${actionSpec.selector}" was not found or not visible`,
      box: null,
    });
    return { info, findings };
  }

  info.found = true;
  info.above_fold = target.inView;
  info.scroll_screens = Math.round((target.absTop / Math.max(1, target.innerHeight)) * 10) / 10;
  info.font_css_px = target.font_css_px;
  info.box = target.rect;

  if (!target.inView) {
    if (actionSpec.allow_scroll !== false) {
      const beforeScroll = target.scrollY;
      target = await evalJs(cdp, sessionId, `(() => {
        const el = document.querySelector(${JSON.stringify(actionSpec.selector)});
        el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
        return null;
      })()`).then(() => settlePaint(cdp, sessionId)).then(() => measure());
      info.scrolled_px = Math.round(Math.abs((target?.scrollY ?? beforeScroll) - beforeScroll));
    } else {
      findings.push({
        kind: 'target_below_fold',
        severity: 'fail',
        element: actionSpec.selector,
        message: `Target is outside the initial viewport (${info.scroll_screens} screens down)`,
        value: info.scroll_screens,
        threshold: 1,
        box: target.rect,
      });
    }
  }

  if (!target || !target.inView) {
    info.verified = false;
    findings.push({
      kind: 'action_verify_failed',
      severity: 'fail',
      element: actionSpec.selector,
      message: 'Target remained outside viewport even after scrolling',
      box: target?.rect || null,
    });
    return { info, findings };
  }

  info.centre_hit = target.centre_hit;
  if (!target.centre_hit) {
    findings.push({
      kind: 'click_intercepted',
      severity: 'fail',
      element: actionSpec.selector,
      message: `Click at target center (${Math.round(target.cx)}, ${Math.round(target.cy)}) is intercepted by ${target.hit_desc || 'nothing'}`,
      box: target.rect,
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
      });
    }
  } else {
    info.verified = true;
  }

  return { info, findings };
}

async function captureClipPng(cdp, sessionId, rect, vw, vh) {
  const pad = 8;
  const x = Math.max(0, Math.floor(rect.x - pad));
  const y = Math.max(0, Math.floor(rect.y - pad));
  const right = Math.min(vw, Math.ceil(rect.x + rect.width + pad));
  const bottom = Math.min(vh, Math.ceil(rect.y + rect.height + pad));
  const width = right - x;
  const height = bottom - y;
  if (width <= 2 || height <= 2) return null;
  const shot = await cdp.send('Page.captureScreenshot', {
    format: 'png',
    clip: { x, y, width, height, scale: 1 },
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

  const targetSel = kbSpec.target;
  const maxTabs = kbSpec.max_tabs ?? 50;

  if (targetSel) {
    // Move focus to start_selector or clear focus to start traversal cleanly.
    if (kbSpec.start_selector) {
      await evalJs(cdp, sessionId, `(() => {
        const el = document.querySelector(${JSON.stringify(kbSpec.start_selector)});
        if (el) el.focus();
      })()`);
    } else {
      await evalJs(cdp, sessionId, '(() => { if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur(); document.body.focus(); })()');
    }

    let matched = false;
    let reachedAt = null;
    for (let i = 1; i <= maxTabs; i++) {
      await dispatchKey(cdp, sessionId, 'Tab');
      await sleep(25);
      const state = await evalJs(cdp, sessionId, `(() => {
        const active = document.activeElement;
        if (!active || active === document.body) return { isTarget: false, isBody: true };
        const isTarget = active.matches(${JSON.stringify(targetSel)});
        if (!isTarget) return { isTarget: false, isBody: false };
        const r = active.getBoundingClientRect();
        const cx = r.x + r.width / 2;
        const cy = r.y + r.height / 2;
        const inView = r.right > 0 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight;
        const hit = inView ? document.elementFromPoint(cx, cy) : null;
        return {
          isTarget: true,
          rect: { x: r.x, y: r.y, width: r.width, height: r.height },
          occluded: Boolean(inView && (!hit || (!active.contains(hit) && !hit.contains(active)))),
          hitDesc: hit ? (hit.tagName.toLowerCase() + (hit.id ? '#' + hit.id : '')) : null,
        };
      })()`);

      if (state?.isTarget) {
        matched = true;
        reachedAt = i;
        info.tabs_to_target = i;
        info.focused_occluded = state.occluded;
        if (state.occluded) {
          findings.push({
            kind: 'focused_occluded',
            severity: 'fail',
            element: targetSel,
            message: `Focused target is covered by ${state.hitDesc || 'another element'}`,
            box: { x: Math.round(state.rect.x), y: Math.round(state.rect.y), width: Math.round(state.rect.width), height: Math.round(state.rect.height) },
          });
        }

        // Focus ring visual check via focused vs unfocused clipped PNG diff
        await settlePaint(cdp, sessionId);
        const focusedPng = await captureClipPng(cdp, sessionId, state.rect, vw, vh);
        await evalJs(cdp, sessionId, 'document.activeElement?.blur()');
        await settlePaint(cdp, sessionId);
        const unfocusedPng = await captureClipPng(cdp, sessionId, state.rect, vw, vh);
        await evalJs(cdp, sessionId, `document.querySelector(${JSON.stringify(targetSel)})?.focus()`);
        await settlePaint(cdp, sessionId);

        if (focusedPng && unfocusedPng) {
          const diff = pixelDiffStats(focusedPng, unfocusedPng, 15);
          info.focus_visible = diff.changedFraction >= 0.005 && diff.maxChannelDelta >= 15;
          info.focus_diff_fraction = Math.round(diff.changedFraction * 10000) / 10000;
          if (!info.focus_visible) {
            findings.push({
              kind: 'missing_visible_focus',
              severity: 'fail',
              element: targetSel,
              message: `No visible focus indicator detected (changed pixels: ${(diff.changedFraction * 100).toFixed(2)}%, max delta: ${diff.maxChannelDelta})`,
              value: Math.round(diff.changedFraction * 10000) / 100,
              threshold: 0.5,
              box: { x: Math.round(state.rect.x), y: Math.round(state.rect.y), width: Math.round(state.rect.width), height: Math.round(state.rect.height) },
            });
          }
        }
        break;
      }
    }

    if (!matched) {
      findings.push({
        kind: 'keyboard_unreachable',
        severity: 'fail',
        element: targetSel,
        message: `Target "${targetSel}" was not reached within ${maxTabs} Tab presses`,
        value: maxTabs,
        threshold: maxTabs,
        box: null,
      });
    }
  }

  // Escape / close_key focus restoration check
  if (kbSpec.close_key && kbSpec.return_focus_to) {
    if (kbSpec.open_action_selector) {
      const center = await elementCenter(cdp, sessionId, kbSpec.open_action_selector, true);
      if (center) {
        await evalJs(cdp, sessionId, `document.querySelector(${JSON.stringify(kbSpec.open_action_selector)})?.focus()`);
        await dispatchClick(cdp, sessionId, center.x, center.y, false);
        await sleep(120);
        await settlePaint(cdp, sessionId);
        if (kbSpec.opened_verify) {
          await waitForCondition(cdp, sessionId, kbSpec.opened_verify, 3500);
        }
      }
    }
    await dispatchKey(cdp, sessionId, kbSpec.close_key);
    await sleep(120);
    await settlePaint(cdp, sessionId);

    if (kbSpec.closed_verify) {
      info.closed_ok = await waitForCondition(cdp, sessionId, kbSpec.closed_verify, 2500);
      if (!info.closed_ok) {
        findings.push({
          kind: 'focus_not_restored',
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
      const desc = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/)[0] : '');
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

  return { info, findings };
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
  const deviceKind = mobile ? 'mobile' : 'desktop';
  const origin = new URL(job.base_url).origin;

  const result = {
    scenario_id: scenario.id,
    scenario_title: scenario.title || scenario.id,
    profile_id: profile.id,
    profile_label: profile.label || profile.id,
    viewport: { width: vw, height: vh, dpr, zoom, root_font_scale: profile.root_font_scale ?? 100, mobile, touch },
    status: 'pass',
    error: null,
    duration_ms: 0,
    scope: null,
    overflow_px: 0,
    controls_count: 0,
    contrast_checked: 0,
    findings: [],
    font_samples: {},
    action: null,
    keyboard: null,
    screenshot: null,
  };

  let browserContextId = null;
  let targetId = null;
  let sessionId = null;
  let stepLabel = 'init';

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

    const pageErrors = [];
    const httpErrors = [];

    cdp.on('Runtime.exceptionThrown', params => {
      const desc = params.exceptionDetails?.exception?.description || params.exceptionDetails?.text || 'Uncaught exception';
      pageErrors.push(desc.slice(0, 300));
    }, sessionId);
    cdp.on('Network.responseReceived', params => {
      const url = params.response?.url || '';
      const status = params.response?.status || 0;
      if (status >= 400 && url.startsWith(origin) && !url.endsWith('/favicon.ico')) {
        httpErrors.push(`HTTP ${status} ${url}`);
      }
    }, sessionId);

    await cdp.send('Page.enable', {}, sessionId);
    await cdp.send('Runtime.enable', {}, sessionId);
    await cdp.send('Network.enable', {}, sessionId);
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
      features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
    }, sessionId);

    const fontScale = profile.root_font_scale ?? 100;
    if (fontScale !== 100) {
      await cdp.send('Page.addScriptToEvaluateOnNewDocument', {
        source: `(() => {
          const apply = () => document.documentElement.style.setProperty('font-size', '${fontScale}%', 'important');
          if (document.documentElement) apply();
          else document.addEventListener('DOMContentLoaded', apply, { once: true });
        })();`,
      }, sessionId);
    }

    stepLabel = 'navigate';
    const fullUrl = new URL(scenario.url || '/', job.base_url).toString();
    await cdp.send('Page.navigate', { url: fullUrl }, sessionId);
    await waitForPageLoad(cdp, sessionId, 20000);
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
        const center = await elementCenter(cdp, sessionId, step.selector, true);
        if (!center) throw new Error(`setup ${step.op} target missing: ${step.selector}`);
        await dispatchClick(cdp, sessionId, center.x, center.y, step.op === 'tap' || touch);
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
        await dispatchKey(cdp, sessionId, step.value);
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

    // Optional action check BEFORE mechanical audit if scenario asks to audit an opened state?
    // Default order: audit current screen (with screenshot + contrast), then run action check, then keyboard check.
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
    result.findings.push(...audit.findings);

    // Evaluate pixel-sampled contrast on candidates
    let contrastChecked = 0;
    for (const cand of audit.contrast_candidates || []) {
      const sample = sampleBackgroundContrast(decodedPng, cand.box, dpr, cand.fgRgba);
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

    // Target reachability & real-input verification
    if (scenario.action) {
      const actionRes = await runActionCheck(cdp, sessionId, scenario.action, profile);
      result.action = actionRes.info;
      result.findings.push(...actionRes.findings);
    }

    // Keyboard checks (desktop / non-touch only)
    if (scenario.keyboard && !touch) {
      const kbRes = await runKeyboardCheck(cdp, sessionId, scenario.keyboard, vw, vh);
      result.keyboard = kbRes.info;
      result.findings.push(...kbRes.findings);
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

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const job = JSON.parse(readFileSync(resolve(args.job), 'utf8'));
  const browserPath = findBrowser(job.browser);

  let browser = await launchBrowser(browserPath);
  let cdp = new CdpClient(browser.wsUrl);
  const cells = [];
  let browserVersion = null;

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
        if (cell.status === 'error' && String(cell.error || '').includes('CDP timeout')) {
          cdp.close();
          await browser.close();
          browser = await launchBrowser(browserPath);
          cdp = new CdpClient(browser.wsUrl);
          await cdp.ready;
        }
      }
    }
  } finally {
    cdp.close();
    await browser.close();
  }

  writeFileSync(
    resolve(args.out),
    JSON.stringify({ browser_path: browserPath, browser_version: browserVersion, cells }, null, 2) + '\n',
    'utf8',
  );
}

main().catch(err => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
