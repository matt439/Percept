import { spawn } from 'node:child_process';
import {
  accessSync,
  chmodSync,
  constants,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  renameSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { delimiter, dirname, join } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

const MAX_STDERR_TAIL = 8192;
const SLEEP_BUF = new Int32Array(new SharedArrayBuffer(4));

function syncSleepMs(ms) {
  try {
    Atomics.wait(SLEEP_BUF, 0, 0, ms);
  } catch {
    const end = Date.now() + ms;
    while (Date.now() < end) { /* fallback spin */ }
  }
}

export function toWellFormedStr(val, maxLen = undefined) {
  const raw = String(val ?? '');
  const sliced = typeof maxLen === 'number' ? raw.slice(0, maxLen) : raw;
  return typeof sliced.toWellFormed === 'function' ? sliced.toWellFormed() : sliced;
}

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
  '!': { code: 'Digit1', vk: 49 },
  '@': { code: 'Digit2', vk: 50 },
  '#': { code: 'Digit3', vk: 51 },
  '$': { code: 'Digit4', vk: 52 },
  '%': { code: 'Digit5', vk: 53 },
  '^': { code: 'Digit6', vk: 54 },
  '&': { code: 'Digit7', vk: 55 },
  '*': { code: 'Digit8', vk: 56 },
  '(': { code: 'Digit9', vk: 57 },
  ')': { code: 'Digit0', vk: 48 },
};

function numericDesc(a, b) {
  return b.localeCompare(a, undefined, { numeric: true, sensitivity: 'base' });
}

function isExecutableFile(p) {
  if (!p) return false;
  try {
    const st = statSync(p);
    if (!st.isFile()) return false;
    if (process.platform !== 'win32') {
      accessSync(p, constants.X_OK);
    }
    return true;
  } catch {
    return false;
  }
}

function stripQuotes(s) {
  const t = String(s || '').trim();
  if (t.length >= 2 && t.startsWith('"') && t.endsWith('"')) return t.slice(1, -1);
  return t;
}

function resolveOnPath(name) {
  const pathEnv = process.env.PATH || '';
  for (const rawDir of pathEnv.split(delimiter)) {
    const dir = stripQuotes(rawDir);
    if (!dir) continue;
    const cand = join(dir, name);
    if (isExecutableFile(cand)) return cand;
  }
  return null;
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

function resolveExplicitBrowser(raw, sourceLabel) {
  const cleaned = stripQuotes(raw);
  if (!cleaned) return null;
  if (isExecutableFile(cleaned)) return cleaned;
  if (!cleaned.includes('/') && !cleaned.includes('\\')) {
    const fromPath = resolveOnPath(cleaned);
    if (fromPath) return fromPath;
  }
  throw new Error(
    `Configured browser executable from ${sourceLabel} is missing or not executable: ${cleaned}`,
  );
}

export function findBrowser(explicitPath) {
  if (explicitPath !== undefined && explicitPath !== null && String(explicitPath).trim() !== '') {
    return resolveExplicitBrowser(explicitPath, '--browser / job.browser');
  }
  if (process.env.PERCEPT_BROWSER && process.env.PERCEPT_BROWSER.trim() !== '') {
    return resolveExplicitBrowser(process.env.PERCEPT_BROWSER, 'PERCEPT_BROWSER');
  }

  const candidates = [];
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
  for (const rawDir of pathEnv.split(delimiter)) {
    const dir = stripQuotes(rawDir);
    if (!dir) continue;
    for (const name of names) {
      candidates.push(join(dir, name));
    }
  }

  const found = candidates.find(p => isExecutableFile(p));
  if (!found) {
    throw new Error(
      'No Chromium/Chrome/Edge executable found. Set PERCEPT_BROWSER, configure job.browser, or pass --browser to the runner CLI.',
    );
  }
  return found;
}

export function atomicWriteJsonSync(filePath, data, { mode = undefined } = {}) {
  const dir = dirname(filePath);
  mkdirSync(dir, { recursive: true });
  const tmpPath = join(dir, `.${process.pid}.${Date.now()}.${Math.random().toString(16).slice(2)}.tmp`);
  try {
    const content = JSON.stringify(data, null, 2) + '\n';
    writeFileSync(tmpPath, content, mode !== undefined ? { encoding: 'utf8', mode } : 'utf8');
    if (mode !== undefined && process.platform !== 'win32') {
      try { chmodSync(tmpPath, mode); } catch { /* ignore */ }
    }
    let lastErr = null;
    for (let attempt = 0; attempt < 5; attempt++) {
      try {
        renameSync(tmpPath, filePath);
        return;
      } catch (err) {
        lastErr = err;
        if (err && (err.code === 'EPERM' || err.code === 'EACCES' || err.code === 'EBUSY')) {
          syncSleepMs(50);
          continue;
        }
        throw err;
      }
    }
    throw lastErr;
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

export async function terminateChildTree(proc, { isGroupLeader = true } = {}) {
  if (!proc || !proc.pid || proc.exitCode !== null || proc.signalCode !== null) return;
  if (process.platform === 'win32') {
    const failed = await new Promise(resolveKill => {
      let settled = false;
      const done = val => { if (!settled) { settled = true; clearTimeout(t); resolveKill(val); } };
      const killer = spawn('taskkill', ['/T', '/F', '/PID', String(proc.pid)], {
        stdio: 'ignore',
        windowsHide: true,
      });
      const t = setTimeout(() => {
        try { killer.kill('SIGKILL'); } catch { /* ignore */ }
        done(true);
      }, 10000);
      killer.on('exit', code => done(code !== 0));
      killer.on('error', () => done(true));
    });
    if (failed && proc.exitCode === null && proc.signalCode === null) {
      try { proc.kill(); } catch { /* ignore */ }
    }
    return;
  }
  if (isGroupLeader) {
    try {
      process.kill(-proc.pid, 'SIGKILL');
      return;
    } catch {
      // Fallback below
    }
  }
  try { proc.kill('SIGKILL'); } catch { /* ignore */ }
}

export function isSameOrigin(url, origin) {
  if (!url || !origin || origin === 'null') return false;
  try {
    const parsedOrigin = new URL(url).origin;
    return parsedOrigin !== 'null' && parsedOrigin === origin;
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
      const timer = setTimeout(() => {
        const err = new Error('CDP WebSocket open timeout');
        this.close();
        done(rejectReady, err);
      }, 15000);
      this.ws.addEventListener('open', () => done(resolveReady));
      this.ws.addEventListener('error', err => {
        const detail = err?.error?.message
          || (err?.error ? String(err.error) : '')
          || err?.message
          || 'unknown';
        done(rejectReady, new Error(`CDP WebSocket error: ${detail}`));
      });
      this.ws.addEventListener('close', () => done(rejectReady, new Error('CDP WebSocket closed before open')));
    });
    // Prevent unhandled rejection if close() is invoked before caller awaits ready.
    this.ready.catch(() => {});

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
        if (msg.error) {
          const extra = msg.error.data !== undefined ? ` (${msg.error.data})` : '';
          entry.reject(new Error(`${entry.method}: ${msg.error.message}${extra}`));
        } else {
          entry.resolve(msg.result ?? {});
        }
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
    const handlers = [...this.closeHandlers];
    this.closeHandlers.length = 0;
    this.listeners.clear();
    for (const fn of handlers) {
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
    if (this.closed) return;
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

async function waitForExit(proc, exitedPromise, timeoutMs) {
  if (proc.exitCode !== null || proc.signalCode !== null) return true;
  const ac = new AbortController();
  const result = await Promise.race([
    exitedPromise.then(() => 'exited'),
    sleep(timeoutMs, 'timeout', { signal: ac.signal }).catch(() => 'aborted'),
  ]);
  ac.abort();
  return result === 'exited' || proc.exitCode !== null || proc.signalCode !== null;
}

export async function launchBrowser(executable, { prefix = 'percept-', onExit, detached } = {}) {
  const userDataDir = mkdtempSync(join(tmpdir(), prefix));
  const useDetached = detached !== undefined
    ? Boolean(detached)
    : (process.platform !== 'win32' && process.env.PERCEPT_MANAGED_SESSION !== '1');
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

  let proc = null;
  let wsUrl;
  let stderrTail = '';
  let exposed = false;
  try {
    proc = spawn(executable, args, {
      stdio: ['ignore', 'ignore', 'pipe'],
      windowsHide: true,
      detached: useDetached,
    });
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
        const match = stderrTail.match(/DevTools listening on (ws:\/\/[^\s]+)\r?\n/);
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
    if (proc) {
      await terminateChildTree(proc, { isGroupLeader: useDetached });
      const exitedEarly = new Promise(r => {
        if (proc.exitCode !== null || proc.signalCode !== null) return r();
        proc.once('exit', r);
      });
      await waitForExit(proc, exitedEarly, 1500);
    }
    await removeDirWithRetry(userDataDir);
    throw err;
  }

  if (typeof onExit === 'function') {
    if (proc.exitCode !== null || proc.signalCode !== null) {
      queueMicrotask(() => onExit(proc.exitCode, proc.signalCode));
    } else {
      proc.once('exit', (code, signal) => onExit(code, signal));
    }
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

      // 1. Try graceful Browser.close and give Chromium time to exit cleanly.
      if (!hasExited() && cdp && !cdp.closed) {
        await cdp.send('Browser.close', {}, undefined, 1500).catch(() => {});
        await waitForExit(proc, exited, 2000);
      }

      // 2. Escalate cleanly on POSIX (SIGTERM -> SIGKILL) or full tree-kill on Windows.
      if (!hasExited()) {
        if (process.platform === 'win32') {
          await terminateChildTree(proc, { isGroupLeader: false });
          await waitForExit(proc, exited, 3000);
        } else {
          try {
            if (useDetached) process.kill(-proc.pid, 'SIGTERM');
            else proc.kill('SIGTERM');
          } catch { /* ignore */ }
          const exitedGracefully = await waitForExit(proc, exited, 1500);
          if (!exitedGracefully && !hasExited()) {
            await terminateChildTree(proc, { isGroupLeader: useDetached });
            await waitForExit(proc, exited, 3000);
          }
        }
      }

      await removeDirWithRetry(userDataDir);
    })();
    return closePromise;
  };

  return { wsUrl, close, proc, userDataDir };
}

function isFatalCdpError(err) {
  const msg = String(err?.message || err);
  return msg.includes('CDP already closed')
    || msg.includes('CDP connection closed')
    || msg.includes('CDP client closed');
}

function isContextDestroyedError(err) {
  const msg = String(err?.message || err);
  return msg.includes('Execution context was destroyed')
    || msg.includes('Cannot find context');
}

export async function evalJs(cdp, sessionId, expression, awaitPromise = true, { timeoutMs = 20000, contextId = undefined } = {}) {
  const params = { expression, awaitPromise, returnByValue: true };
  if (contextId !== undefined) params.contextId = contextId;
  const res = await cdp.send('Runtime.evaluate', params, sessionId, timeoutMs);
  if (res.exceptionDetails) {
    const ex = res.exceptionDetails.exception;
    const desc = ex?.description
      || (ex?.value !== undefined ? String(ex.value) : null)
      || res.exceptionDetails.text
      || 'JS error';
    throw new Error(desc);
  }
  const unserial = res.result?.unserializableValue;
  if (unserial !== undefined) {
    if (unserial === 'NaN') return NaN;
    if (unserial === 'Infinity') return Infinity;
    if (unserial === '-Infinity') return -Infinity;
    if (unserial === '-0') return -0;
    return unserial;
  }
  return res.result?.value;
}

export async function evalInIsolatedWorld(cdp, sessionId, expression, awaitPromise = true, timeoutMs = 10000) {
  const tree = await cdp.send('Page.getFrameTree', {}, sessionId, Math.max(500, timeoutMs));
  const frameId = tree?.frameTree?.frame?.id;
  if (!frameId) {
    return evalJs(cdp, sessionId, expression, awaitPromise, { timeoutMs });
  }
  const world = await cdp.send(
    'Page.createIsolatedWorld',
    { frameId, worldName: 'percept-harness', grantUniveralAccess: false },
    sessionId,
    Math.max(500, timeoutMs),
  );
  return evalJs(cdp, sessionId, expression, awaitPromise, { timeoutMs, contextId: world.executionContextId });
}

export async function waitForPageLoad(cdp, sessionId, timeoutMs = 15000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    if (cdp.closed) throw new Error('CDP connection closed during waitForPageLoad');
    const rem = Math.max(500, end - Date.now());
    try {
      const state = await evalJs(cdp, sessionId, 'document.readyState', false, { timeoutMs: rem });
      if (state === 'complete') return true;
    } catch (err) {
      if (isFatalCdpError(err)) throw err;
      // Page still transitioning.
    }
    await sleep(50);
  }
  return false;
}

export async function settlePaint(cdp, sessionId, timeoutMs = 4000) {
  await evalJs(
    cdp,
    sessionId,
    `(async () => {
      const withCap = (p, ms) => Promise.race([p, new Promise(r => setTimeout(r, ms))]);
      if (document.fonts?.ready) {
        await withCap(document.fonts.ready.catch(() => {}), 1500);
      }
      await withCap(new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), 1000);
    })()`,
    true,
    { timeoutMs },
  );
}

export async function settleAfterInteraction(cdp, sessionId, timeoutMs = 4000) {
  try {
    await settlePaint(cdp, sessionId, timeoutMs);
  } catch (err) {
    if (!isContextDestroyedError(err)) throw err;
    await waitForPageLoad(cdp, sessionId, 15000);
    await settlePaint(cdp, sessionId, timeoutMs);
  }
}

function buildConditionExpr(spec) {
  if (typeof spec === 'object' && spec !== null && !Array.isArray(spec)) {
    if (typeof spec.selector !== 'string' || !spec.selector.trim()) {
      throw new Error(`Invalid waitForCondition object (requires non-empty selector): ${JSON.stringify(spec)}`);
    }
    const state = spec.state === undefined ? 'visible' : spec.state;
    if (state !== 'visible' && state !== 'hidden') {
      throw new Error(`Invalid waitForCondition state: ${JSON.stringify(state)} (expected 'visible' or 'hidden')`);
    }
    const selJson = JSON.stringify(spec.selector);
    const wantHidden = state === 'hidden';
    return {
      isJs: false,
      expr: `(() => {
        const qDeep = (root, sel) => {
          const hit = root.querySelector(sel);
          if (hit) return hit;
          for (const el of root.querySelectorAll('*')) {
            if (el.shadowRoot) {
              const sub = qDeep(el.shadowRoot, sel);
              if (sub) return sub;
            }
          }
          return null;
        };
        const el = qDeep(document, ${selJson});
        if (!el) return ${wantHidden ? 'true' : 'false'};
        const vis = typeof el.checkVisibility === 'function' ? el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) : true;
        return ${wantHidden ? '!vis' : 'vis'};
      })()`,
    };
  }
  if (typeof spec === 'string') {
    const trimmed = spec.trim();
    if (!trimmed) throw new Error('Empty waitForCondition spec');
    if (trimmed.startsWith('js:')) {
      const code = trimmed.slice(3).trim();
      if (!code) throw new Error("Empty 'js:' waitForCondition expression");
      return { isJs: true, expr: code };
    }
    const selJson = JSON.stringify(trimmed);
    return {
      isJs: false,
      expr: `(() => {
        const qDeep = (root, sel) => {
          const hit = root.querySelector(sel);
          if (hit) return hit;
          for (const el of root.querySelectorAll('*')) {
            if (el.shadowRoot) {
              const sub = qDeep(el.shadowRoot, sel);
              if (sub) return sub;
            }
          }
          return null;
        };
        const el = qDeep(document, ${selJson});
        return Boolean(el && (typeof el.checkVisibility !== 'function' || el.checkVisibility({ opacityProperty: true, visibilityProperty: true })));
      })()`,
    };
  }
  throw new Error(`Invalid waitForCondition spec: ${JSON.stringify(spec)}`);
}

export async function waitForCondition(cdp, sessionId, spec, timeoutMs = 10000) {
  const { isJs, expr } = buildConditionExpr(spec);
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    if (cdp.closed) throw new Error('CDP connection closed during waitForCondition');
    const rem = Math.max(500, end - Date.now());
    try {
      const ok = isJs
        ? await evalJs(cdp, sessionId, expr, true, { timeoutMs: rem })
        : await evalInIsolatedWorld(cdp, sessionId, expr, true, rem);
      if (ok) return true;
    } catch (err) {
      const msg = String(err?.message || err);
      if (
        isFatalCdpError(err)
        || msg.startsWith('Runtime.evaluate: SyntaxError')
        || /\bSyntaxError:/.test(msg)
        || /\bDOMException:/.test(msg)
        || msg.includes('is not a valid selector')
      ) {
        throw err;
      }
      // Retry transient transition/type errors until timeout.
    }
    await sleep(60);
  }
  return false;
}

export async function applyPreNavHooks(cdp, sessionId, origin, ...hookSources) {
  const extraHeaders = {};
  const cookies = [];
  const localStorageEntries = {};
  const initScripts = [];

  for (const src of hookSources) {
    if (!src || typeof src !== 'object') continue;
    if (src.extra_headers && typeof src.extra_headers === 'object') {
      Object.assign(extraHeaders, src.extra_headers);
    }
    if (Array.isArray(src.cookies)) {
      for (const c of src.cookies) {
        if (!c || typeof c !== 'object') continue;
        cookies.push((c.url || c.domain) ? c : { ...c, url: origin });
      }
    }
    if (src.local_storage && typeof src.local_storage === 'object') {
      Object.assign(localStorageEntries, src.local_storage);
    }
    if (typeof src.init_js === 'string' && src.init_js.trim()) {
      initScripts.push(src.init_js);
    }
  }

  if (Object.keys(extraHeaders).length > 0) {
    await cdp.send('Network.setExtraHTTPHeaders', { headers: extraHeaders }, sessionId);
  }
  if (cookies.length > 0) {
    await cdp.send('Network.setCookies', { cookies }, sessionId);
  }
  if (Object.keys(localStorageEntries).length > 0) {
    const src = `(() => {
      try {
        if (location.origin !== ${JSON.stringify(origin)}) return;
        const data = ${JSON.stringify(localStorageEntries)};
        for (const [k, v] of Object.entries(data)) localStorage.setItem(k, String(v));
      } catch {}
    })();`;
    await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: src }, sessionId);
  }
  for (const script of initScripts) {
    await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: script }, sessionId);
  }
}

export async function dispatchFill(cdp, sessionId, selector, value) {
  const info = await evalJs(
    cdp,
    sessionId,
    `(() => {
      const qDeep = (root, sel) => {
        const hit = root.querySelector(sel);
        if (hit) return hit;
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) {
            const sub = qDeep(el.shadowRoot, sel);
            if (sub) return sub;
          }
        }
        return null;
      };
      const el = qDeep(document, ${JSON.stringify(selector)});
      if (!el) return { found: false };
      el.focus();
      const val = ${JSON.stringify(String(value ?? ''))};
      if (el.isContentEditable) {
        return { found: true, contentEditable: true };
      }
      const tag = el.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
        const proto = tag === 'TEXTAREA'
          ? HTMLTextAreaElement.prototype
          : tag === 'SELECT'
            ? HTMLSelectElement.prototype
            : HTMLInputElement.prototype;
        const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
        if (setter) setter.call(el, val);
        else el.value = val;
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        return { found: true, contentEditable: false };
      }
      el.value = val;
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return { found: true, contentEditable: false };
    })()`,
  );
  if (!info?.found) {
    throw new Error(`fill target missing: ${selector}`);
  }
  if (info.contentEditable) {
    await dispatchKeyChord(cdp, sessionId, 'Control+a', { commands: ['selectAll'] });
    await dispatchKeyChord(cdp, sessionId, 'Backspace');
    if (value) {
      await cdp.send('Input.insertText', { text: String(value) }, sessionId);
    }
  }
}

export function keyDefFor(rawKey, extraModifiers = 0) {
  const str = String(rawKey ?? '');
  if (!str) return { valid: false, error: 'Empty key specification' };

  let modifiers = extraModifiers;
  let mainKey = '';

  if (str === ' ') {
    mainKey = ' ';
  } else if (str.endsWith('+ ') && str.length > 2) {
    const prefix = str.slice(0, -2);
    const modTokens = prefix.split('+').map(p => p.trim());
    if (modTokens.some(p => p === '')) {
      return { valid: false, error: `Malformed key chord: ${rawKey}` };
    }
    for (const mod of modTokens) {
      const bit = MOD_BITS_LOWER.get(mod.toLowerCase());
      if (!bit) return { valid: false, error: `Unknown modifier: ${mod}` };
      modifiers |= bit;
    }
    mainKey = ' ';
  } else if (str === '+') {
    mainKey = '+';
  } else if (str.endsWith('++')) {
    const prefix = str.slice(0, -2);
    const modTokens = prefix.split('+').map(p => p.trim());
    if (!prefix || modTokens.some(p => p === '')) {
      return { valid: false, error: `Malformed key chord: ${rawKey}` };
    }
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
    let vk = 0;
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
