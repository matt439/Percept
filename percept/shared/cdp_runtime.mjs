import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { delimiter, dirname, join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

const MAX_STDERR_TAIL = 8192;

export const KEY_DEFS = {
  Tab: { key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 },
  Escape: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 },
  Enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' },
  Space: { key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: ' ' },
  ' ': { key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: ' ' },
  Backspace: { key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 },
  Delete: { key: 'Delete', code: 'Delete', windowsVirtualKeyCode: 46 },
  ArrowDown: { key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 },
  ArrowUp: { key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38 },
  ArrowLeft: { key: 'ArrowLeft', code: 'ArrowLeft', windowsVirtualKeyCode: 37 },
  ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 },
  Home: { key: 'Home', code: 'Home', windowsVirtualKeyCode: 36 },
  End: { key: 'End', code: 'End', windowsVirtualKeyCode: 35 },
  PageUp: { key: 'PageUp', code: 'PageUp', windowsVirtualKeyCode: 33 },
  PageDown: { key: 'PageDown', code: 'PageDown', windowsVirtualKeyCode: 34 },
  Insert: { key: 'Insert', code: 'Insert', windowsVirtualKeyCode: 45 },
};

const KEY_ALIASES = new Map([
  ['tab', 'Tab'],
  ['esc', 'Escape'],
  ['escape', 'Escape'],
  ['enter', 'Enter'],
  ['return', 'Enter'],
  ['space', 'Space'],
  ['spacebar', 'Space'],
  [' ', 'Space'],
  ['backspace', 'Backspace'],
  ['bksp', 'Backspace'],
  ['del', 'Delete'],
  ['delete', 'Delete'],
  ['arrowdown', 'ArrowDown'],
  ['down', 'ArrowDown'],
  ['arrowup', 'ArrowUp'],
  ['up', 'ArrowUp'],
  ['arrowleft', 'ArrowLeft'],
  ['left', 'ArrowLeft'],
  ['arrowright', 'ArrowRight'],
  ['right', 'ArrowRight'],
  ['home', 'Home'],
  ['end', 'End'],
  ['pageup', 'PageUp'],
  ['pgup', 'PageUp'],
  ['pagedown', 'PageDown'],
  ['pgdn', 'PageDown'],
  ['insert', 'Insert'],
]);

const MOD_BITS_LOWER = new Map([
  ['alt', 1],
  ['option', 1],
  ['control', 2],
  ['ctrl', 2],
  ['meta', 4],
  ['cmd', 4],
  ['command', 4],
  ['shift', 8],
]);

const PUNCTUATION_KEYS = {
  '-': { code: 'Minus', vk: 189 },
  '_': { code: 'Minus', vk: 189 },
  '=': { code: 'Equal', vk: 187 },
  '+': { code: 'Equal', vk: 187 },
  '[': { code: 'BracketLeft', vk: 219 },
  '{': { code: 'BracketLeft', vk: 219 },
  ']': { code: 'BracketRight', vk: 221 },
  '}': { code: 'BracketRight', vk: 221 },
  '\\': { code: 'Backslash', vk: 220 },
  '|': { code: 'Backslash', vk: 220 },
  ';': { code: 'Semicolon', vk: 186 },
  ':': { code: 'Semicolon', vk: 186 },
  "'": { code: 'Quote', vk: 222 },
  '"': { code: 'Quote', vk: 222 },
  ',': { code: 'Comma', vk: 188 },
  '<': { code: 'Comma', vk: 188 },
  '.': { code: 'Period', vk: 190 },
  '>': { code: 'Period', vk: 190 },
  '/': { code: 'Slash', vk: 191 },
  '?': { code: 'Slash', vk: 191 },
  '`': { code: 'Backquote', vk: 192 },
  '~': { code: 'Backquote', vk: 192 },
};

function numericDesc(a, b) {
  return b.localeCompare(a, undefined, { numeric: true, sensitivity: 'base' });
}

function collectPlaywrightCandidates(baseDir, candidates) {
  if (!baseDir || !existsSync(baseDir)) return;
  let entries;
  try {
    entries = readdirSync(baseDir).sort(numericDesc);
  } catch {
    return;
  }
  for (const entry of entries) {
    if (!entry.startsWith('chromium-')) continue;
    if (process.platform === 'win32') {
      candidates.push(join(baseDir, entry, 'chrome-win64', 'chrome.exe'));
      candidates.push(join(baseDir, entry, 'chrome-win', 'chrome.exe'));
    } else if (process.platform === 'darwin') {
      candidates.push(join(baseDir, entry, 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'));
      candidates.push(join(baseDir, entry, 'chrome-mac-arm64', 'Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing'));
      candidates.push(join(baseDir, entry, 'chrome-mac-x64', 'Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing'));
    } else {
      candidates.push(join(baseDir, entry, 'chrome-linux', 'chrome'));
      candidates.push(join(baseDir, entry, 'chrome-linux64', 'chrome'));
    }
  }
}

export function findBrowser(explicitPath) {
  const candidates = [];
  if (explicitPath) candidates.push(explicitPath);
  if (process.env.PERCEPT_BROWSER) candidates.push(process.env.PERCEPT_BROWSER);

  if (process.platform === 'win32') {
    const pf = process.env.PROGRAMFILES || 'C:/Program Files';
    const pfx86 = process.env['PROGRAMFILES(X86)'] || 'C:/Program Files (x86)';
    const localAppData = process.env.LOCALAPPDATA;
    candidates.push(
      join(pf, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      join(pfx86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
      ...(localAppData ? [join(localAppData, 'Google', 'Chrome', 'Application', 'chrome.exe')] : []),
      join(pf, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
      join(pfx86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
      ...(localAppData ? [join(localAppData, 'Microsoft', 'Edge', 'Application', 'msedge.exe')] : []),
    );
    if (localAppData) collectPlaywrightCandidates(join(localAppData, 'ms-playwright'), candidates);
  } else if (process.platform === 'darwin') {
    const home = homedir();
    candidates.push(
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Chromium.app/Contents/MacOS/Chromium',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      join(home, 'Applications', 'Google Chrome.app', 'Contents', 'MacOS', 'Google Chrome'),
    );
    collectPlaywrightCandidates(join(home, 'Library', 'Caches', 'ms-playwright'), candidates);
  } else {
    const home = homedir();
    candidates.push(
      '/usr/bin/google-chrome',
      '/usr/bin/google-chrome-stable',
      '/usr/bin/chromium',
      '/usr/bin/chromium-browser',
      '/usr/bin/microsoft-edge',
      '/usr/local/bin/google-chrome',
      '/usr/local/bin/chromium',
      '/snap/bin/chromium',
    );
    collectPlaywrightCandidates(join(home, '.cache', 'ms-playwright'), candidates);
  }

  // PATH lookup fallback
  const pathEnv = process.env.PATH || '';
  const names = process.platform === 'win32'
    ? ['chrome.exe', 'msedge.exe', 'chromium.exe']
    : ['google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge'];
  for (const dir of pathEnv.split(delimiter).filter(Boolean)) {
    for (const name of names) {
      candidates.push(join(dir, name));
    }
  }

  const found = candidates.find(p => p && existsSync(p));
  if (!found) {
    throw new Error(
      'No Chromium/Chrome/Edge executable found. Set PERCEPT_BROWSER, configure job.browser, or pass --browser to the runner CLI.',
    );
  }
  return found;
}

export function atomicWriteJsonSync(filePath, data) {
  const dir = dirname(filePath);
  mkdirSync(dir, { recursive: true });
  const tmpPath = join(dir, `.${process.pid}.${Date.now()}.${Math.random().toString(16).slice(2)}.tmp`);
  try {
    writeFileSync(tmpPath, JSON.stringify(data, null, 2) + '\n', 'utf8');
    renameSync(tmpPath, filePath);
  } catch (err) {
    try { rmSync(tmpPath, { force: true }); } catch { /* ignore */ }
    throw err;
  }
}

export async function removeDirWithRetry(dirPath) {
  for (let attempt = 0; attempt < 12; attempt++) {
    try {
      rmSync(dirPath, { recursive: true, force: true });
      if (!existsSync(dirPath)) return true;
    } catch {
      // Transient Windows file lock after browser exit.
    }
    await sleep(150);
  }
  if (existsSync(dirPath)) {
    console.error(`Warning: failed to remove temporary browser profile directory: ${dirPath}`);
    return false;
  }
  return true;
}

export async function terminateChildTree(proc) {
  if (!proc || proc.exitCode !== null || proc.signalCode !== null) return;
  if (process.platform === 'win32') {
    await new Promise(resolveKill => {
      const killer = spawn('taskkill', ['/T', '/F', '/PID', String(proc.pid)], {
        stdio: 'ignore',
        windowsHide: true,
      });
      const t = setTimeout(() => {
        try { killer.kill('SIGKILL'); } catch { /* ignore */ }
        resolveKill();
      }, 10000);
      killer.on('exit', () => { clearTimeout(t); resolveKill(); });
      killer.on('error', () => { clearTimeout(t); resolveKill(); });
    });
    return;
  }
  try {
    process.kill(-proc.pid, 'SIGKILL');
  } catch {
    try { proc.kill('SIGKILL'); } catch { /* ignore */ }
  }
}

export function isSameOrigin(url, origin) {
  if (!url || !origin) return false;
  try {
    return new URL(url).origin === origin;
  } catch {
    return false;
  }
}

export class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.closeHandlers = [];
    this.closed = false;

    this.ready = new Promise((resolveReady, rejectReady) => {
      let settled = false;
      const done = (fn, arg) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        fn(arg);
      };
      const timer = setTimeout(() => done(rejectReady, new Error('CDP WebSocket open timeout')), 15000);
      this.ws.addEventListener('open', () => done(resolveReady));
      this.ws.addEventListener('error', err => done(rejectReady, new Error(`CDP WebSocket error: ${err?.message || 'unknown'}`)));
      this.ws.addEventListener('close', () => done(rejectReady, new Error('CDP WebSocket closed before open')));
    });

    this.ws.addEventListener('message', event => {
      let msg;
      try {
        msg = JSON.parse(String(event.data));
      } catch (err) {
        console.error('CDP JSON parse error:', err?.message || err);
        return;
      }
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
          for (const handler of [...handlers]) {
            try {
              handler(msg.params ?? {});
            } catch (err) {
              console.error(`CDP event listener error (${msg.method}):`, err?.message || err);
            }
          }
        }
      }
    });

    this.ws.addEventListener('close', () => {
      this._markClosed('CDP connection closed');
    });
  }

  _markClosed(reason) {
    if (this.closed) return;
    this.closed = true;
    for (const entry of this.pending.values()) {
      clearTimeout(entry.timer);
      entry.reject(new Error(reason));
    }
    this.pending.clear();
    for (const fn of [...this.closeHandlers]) {
      try { fn(); } catch { /* ignore */ }
    }
  }

  onClose(handler) {
    if (this.closed) {
      try { handler(); } catch { /* ignore */ }
      return;
    }
    this.closeHandlers.push(handler);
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
    if (this.closed || this.ws.readyState !== WebSocket.OPEN) {
      return Promise.reject(new Error(`CDP already closed before ${method}`));
    }
    const id = this.nextId++;
    const payload = sessionId ? { id, method, params, sessionId } : { id, method, params };
    return new Promise((resolveCmd, rejectCmd) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        rejectCmd(new Error(`CDP timeout after ${timeoutMs}ms: ${method}`));
      }, timeoutMs);
      this.pending.set(id, { method, resolve: resolveCmd, reject: rejectCmd, timer });
      try {
        this.ws.send(JSON.stringify(payload));
      } catch (err) {
        clearTimeout(timer);
        this.pending.delete(id);
        rejectCmd(err instanceof Error ? err : new Error(String(err)));
      }
    });
  }

  close() {
    this._markClosed('CDP client closed');
    try {
      this.ws.close();
    } catch {
      // ignore
    }
  }
}

export async function launchBrowser(executable, { prefix = 'percept-', onExit } = {}) {
  const userDataDir = mkdtempSync(join(tmpdir(), prefix));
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
    detached: process.platform !== 'win32',
  });

  let wsUrl;
  let stderrTail = '';
  let exposed = false;
  try {
    wsUrl = await new Promise((resolveUrl, rejectUrl) => {
      const timer = setTimeout(() => rejectUrl(new Error(`Browser failed to expose CDP endpoint.\n${stderrTail.slice(-1000)}`)), 20000);
      const onStartExit = (code, sig) => {
        clearTimeout(timer);
        rejectUrl(new Error(`Browser exited early (code=${code}, signal=${sig}).\n${stderrTail.slice(-1000)}`));
      };
      const onStartErr = err => {
        clearTimeout(timer);
        rejectUrl(err);
      };
      proc.once('exit', onStartExit);
      proc.once('error', onStartErr);
      proc.stderr.setEncoding('utf8').on('data', chunk => {
        if (exposed) return; // keep stderr drained without retaining memory
        stderrTail = (stderrTail + chunk).slice(-MAX_STDERR_TAIL);
        const match = stderrTail.match(/DevTools listening on (ws:\/\/[^\s]+)/);
        if (match) {
          exposed = true;
          clearTimeout(timer);
          proc.off('exit', onStartExit);
          proc.off('error', onStartErr);
          resolveUrl(match[1]);
        }
      });
    });
  } catch (err) {
    await terminateChildTree(proc);
    if (proc.exitCode === null && proc.signalCode === null) {
      await Promise.race([new Promise(r => proc.once('exit', r)), sleep(1500)]);
    }
    await removeDirWithRetry(userDataDir);
    throw err;
  }

  if (typeof onExit === 'function') {
    proc.once('exit', (code, signal) => onExit(code, signal));
  }

  let closePromise = null;
  const close = (cdp = null) => {
    if (closePromise) return closePromise;
    closePromise = (async () => {
      const hasExited = () => proc.exitCode !== null || proc.signalCode !== null;
      const exited = new Promise(resolveExit => {
        if (hasExited()) return resolveExit();
        proc.once('exit', resolveExit);
      });

      if (!hasExited() && cdp && !cdp.closed) {
        await cdp.send('Browser.close', {}, undefined, 1500).catch(() => {});
      }
      if (!hasExited()) {
        try {
          if (process.platform !== 'win32') process.kill(-proc.pid, 'SIGTERM');
          else proc.kill();
        } catch { /* ignore */ }
      }

      if (!hasExited()) {
        const ac = new AbortController();
        const raceResult = await Promise.race([
          exited.then(() => 'exited'),
          sleep(2000, 'timeout', { signal: ac.signal }).catch(() => 'aborted'),
        ]);
        ac.abort();
        if (raceResult !== 'exited' && !hasExited()) {
          await terminateChildTree(proc);
          await Promise.race([exited, sleep(3000)]);
        }
      }
      await removeDirWithRetry(userDataDir);
    })();
    return closePromise;
  };

  return { wsUrl, close, proc, userDataDir };
}

export async function evalJs(cdp, sessionId, expression, awaitPromise = true) {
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

export async function waitForPageLoad(cdp, sessionId, timeoutMs = 15000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    try {
      const state = await evalJs(cdp, sessionId, 'document.readyState', false);
      if (state === 'complete') return true;
    } catch {
      // Page still transitioning.
    }
    await sleep(50);
  }
  return false;
}

export async function settlePaint(cdp, sessionId) {
  await evalJs(
    cdp,
    sessionId,
    '(async () => { if (document.fonts?.ready) await document.fonts.ready; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); })()',
  );
}

export async function waitForCondition(cdp, sessionId, spec, timeoutMs = 10000) {
  const end = Date.now() + timeoutMs;
  const isSelectorObj = typeof spec === 'object' && spec !== null && typeof spec.selector === 'string';
  const expr = isSelectorObj
    ? `(() => { const el = document.querySelector(${JSON.stringify(spec.selector)}); if (!el) return ${spec.state === 'hidden' ? 'true' : 'false'}; const vis = typeof el.checkVisibility === 'function' ? el.checkVisibility({opacityProperty:true, visibilityProperty:true}) : true; return ${spec.state === 'hidden' ? '!vis' : 'vis'}; })()`
    : typeof spec === 'string' && spec.trim()
      ? (spec.trim().startsWith('js:')
        ? spec.trim().slice(3)
        : `(() => { const el = document.querySelector(${JSON.stringify(spec)}); return Boolean(el && (typeof el.checkVisibility !== 'function' || el.checkVisibility({opacityProperty:true, visibilityProperty:true}))); })()`)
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

export function keyDefFor(rawKey, extraModifiers = 0) {
  const str = String(rawKey ?? '');
  if (!str) return { valid: false, error: 'Empty key specification' };

  let modifiers = extraModifiers;
  let mainKey = '';

  if (str === '+') {
    mainKey = '+';
  } else if (str.endsWith('++')) {
    const prefix = str.slice(0, -2);
    const modTokens = prefix.split('+').map(p => p.trim()).filter(Boolean);
    for (const mod of modTokens) {
      const bit = MOD_BITS_LOWER.get(mod.toLowerCase());
      if (!bit) return { valid: false, error: `Unknown modifier: ${mod}` };
      modifiers |= bit;
    }
    mainKey = '+';
  } else {
    const parts = str.split('+').map(p => p.trim());
    if (parts.some(p => p === '')) {
      return { valid: false, error: `Malformed key chord: ${rawKey}` };
    }
    mainKey = parts.pop() || '';
    for (const mod of parts) {
      const bit = MOD_BITS_LOWER.get(mod.toLowerCase());
      if (!bit) return { valid: false, error: `Unknown modifier: ${mod}` };
      modifiers |= bit;
    }
  }

  const suppressText = (modifiers & (1 | 2 | 4)) !== 0; // Alt, Control, Meta

  const canonical = KEY_ALIASES.get(mainKey.toLowerCase());
  if (canonical && KEY_DEFS[canonical]) {
    const base = KEY_DEFS[canonical];
    return {
      valid: true,
      key: base.key,
      code: base.code,
      windowsVirtualKeyCode: base.windowsVirtualKeyCode,
      text: suppressText ? undefined : base.text,
      modifiers,
    };
  }

  if (mainKey.length === 1) {
    const upper = mainKey.toUpperCase();
    const isLetter = /^[A-Z]$/.test(upper);
    const isDigit = /^[0-9]$/.test(upper);
    let code = mainKey;
    let vk = upper.charCodeAt(0);
    let keyVal = mainKey;
    if (isLetter) {
      code = `Key${upper}`;
      vk = upper.charCodeAt(0);
      keyVal = (modifiers & 8) ? upper : mainKey;
    } else if (isDigit) {
      code = `Digit${upper}`;
      vk = upper.charCodeAt(0);
    } else if (PUNCTUATION_KEYS[mainKey]) {
      code = PUNCTUATION_KEYS[mainKey].code;
      vk = PUNCTUATION_KEYS[mainKey].vk;
    }
    return {
      valid: true,
      key: keyVal,
      code,
      windowsVirtualKeyCode: vk,
      text: suppressText ? undefined : keyVal,
      modifiers,
    };
  }

  // Function keys F1..F24
  const fnMatch = /^F([1-9]|1[0-9]|2[0-4])$/i.exec(mainKey);
  if (fnMatch) {
    const n = Number(fnMatch[1]);
    const keyName = `F${n}`;
    return {
      valid: true,
      key: keyName,
      code: keyName,
      windowsVirtualKeyCode: 111 + n,
      text: undefined,
      modifiers,
    };
  }

  return { valid: false, error: `Unknown key name: ${mainKey}` };
}

export async function dispatchKeyChord(cdp, sessionId, rawKey, { extraModifiers = 0, commands = undefined } = {}) {
  const def = keyDefFor(rawKey, extraModifiers);
  if (!def.valid) {
    throw new Error(def.error);
  }
  await cdp.send('Input.dispatchKeyEvent', {
    type: 'rawKeyDown',
    modifiers: def.modifiers,
    key: def.key,
    code: def.code,
    windowsVirtualKeyCode: def.windowsVirtualKeyCode,
    nativeVirtualKeyCode: def.windowsVirtualKeyCode,
    ...(def.text ? { text: def.text, unmodifiedText: def.text } : {}),
    ...(commands ? { commands } : {}),
  }, sessionId);
  if (def.text) {
    await cdp.send('Input.dispatchKeyEvent', {
      type: 'char',
      modifiers: def.modifiers,
      key: def.key,
      code: def.code,
      text: def.text,
      unmodifiedText: def.text,
    }, sessionId);
  }
  await cdp.send('Input.dispatchKeyEvent', {
    type: 'keyUp',
    modifiers: def.modifiers,
    key: def.key,
    code: def.code,
    windowsVirtualKeyCode: def.windowsVirtualKeyCode,
    nativeVirtualKeyCode: def.windowsVirtualKeyCode,
  }, sessionId);
}

export async function dispatchClick(cdp, sessionId, x, y, useTouch = false) {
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
