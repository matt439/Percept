import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { decodePng, pixelDiffStats } from '../stress/png_util.mjs';

const RULER_PAD = 28;

const KEY_DEFS = {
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
};

const MOD_BITS = {
  Alt: 1,
  Control: 2,
  Ctrl: 2,
  Meta: 4,
  Shift: 8,
};

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--config') args.config = argv[++i];
  }
  if (!args.config) {
    throw new Error('Usage: node session.mjs --config <config.json>');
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

  send(method, params = {}, sessionId = undefined, timeoutMs = 20000) {
    if (this.closed) return Promise.reject(new Error(`CDP closed before ${method}`));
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
    try { this.ws.close(); } catch { /* ignore */ }
  }
}

async function launchBrowser(executable) {
  const userDataDir = mkdtempSync(join(tmpdir(), 'percept-explore-'));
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
      const timer = setTimeout(() => rejectUrl(new Error(`Browser failed to expose CDP.\n${stderrBuf.slice(-1000)}`)), 20000);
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
      // still transitioning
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

async function waitForCondition(cdp, sessionId, spec, timeoutMs = 10000) {
  const end = Date.now() + timeoutMs;
  const expr = (typeof spec === 'string' && spec.trim().startsWith('js:'))
    ? spec.trim().slice(3)
    : `(() => { const el = document.querySelector(${JSON.stringify(spec)}); return Boolean(el && el.checkVisibility({opacityProperty:true, visibilityProperty:true})); })()`;
  while (Date.now() < end) {
    try {
      if (await evalJs(cdp, sessionId, expr, true)) return true;
    } catch {
      // retry until timeout
    }
    await sleep(60);
  }
  return false;
}

function keyDefFor(rawKey) {
  const parts = String(rawKey).split('+').map(p => p.trim()).filter(Boolean);
  let modifiers = 0;
  let mainKey = parts.pop() || '';
  for (const mod of parts) {
    const bit = MOD_BITS[mod];
    if (bit) modifiers |= bit;
  }
  if (KEY_DEFS[mainKey]) {
    return { ...KEY_DEFS[mainKey], modifiers };
  }
  if (mainKey.length === 1) {
    const upper = mainKey.toUpperCase();
    const isLetter = /^[A-Z]$/.test(upper);
    const isDigit = /^[0-9]$/.test(upper);
    const code = isLetter ? `Key${upper}` : isDigit ? `Digit${upper}` : mainKey;
    const vk = upper.charCodeAt(0);
    return {
      key: mainKey,
      code,
      windowsVirtualKeyCode: vk,
      text: modifiers & 2 ? undefined : mainKey,
      modifiers,
    };
  }
  return { key: mainKey, code: mainKey, windowsVirtualKeyCode: 0, modifiers };
}

async function dispatchKeyChord(cdp, sessionId, rawKey) {
  const def = keyDefFor(rawKey);
  await cdp.send('Input.dispatchKeyEvent', {
    type: 'rawKeyDown',
    modifiers: def.modifiers,
    key: def.key,
    code: def.code,
    windowsVirtualKeyCode: def.windowsVirtualKeyCode,
    nativeVirtualKeyCode: def.windowsVirtualKeyCode,
    ...(def.text ? { text: def.text, unmodifiedText: def.text } : {}),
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

async function renderRulerPng(cdp, rulerSessionId, cleanBase64, vw, vh) {
  const totalW = vw + RULER_PAD;
  const totalH = vh + RULER_PAD;
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: totalW,
    height: totalH,
    deviceScaleFactor: 1,
    mobile: false,
  }, rulerSessionId);

  const dataUrl = await evalJs(cdp, rulerSessionId, `(async () => {
    const pad = ${RULER_PAD};
    const vw = ${vw};
    const vh = ${vh};
    const img = new Image();
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error('Failed to load screenshot into ruler canvas'));
      img.src = 'data:image/png;base64,' + ${JSON.stringify(cleanBase64)};
    });
    const canvas = document.createElement('canvas');
    canvas.width = vw + pad;
    canvas.height = vh + pad;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#111827';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Draw clean app screenshot offset by (pad, pad)
    ctx.drawImage(img, pad, pad, vw, vh);

    // Subtle 100px coordinate gridlines
    ctx.strokeStyle = 'rgba(255, 255, 0, 0.14)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = 0; x <= vw; x += 100) {
      const px = pad + x + 0.5;
      ctx.moveTo(px, pad);
      ctx.lineTo(px, pad + vh);
    }
    for (let y = 0; y <= vh; y += 100) {
      const py = pad + y + 0.5;
      ctx.moveTo(pad, py);
      ctx.lineTo(pad + vw, py);
    }
    ctx.stroke();

    // Ruler ticks & labels (CSS pixel coordinates)
    ctx.font = 'bold 10px ui-monospace, Consolas, monospace';
    ctx.fillStyle = '#e5e7eb';
    ctx.strokeStyle = '#9ca3af';
    ctx.textBaseline = 'top';
    ctx.textAlign = 'center';
    for (let x = 0; x <= vw; x += 50) {
      const px = pad + x + 0.5;
      const major = x % 100 === 0;
      ctx.beginPath();
      ctx.moveTo(px, pad - (major ? 10 : 5));
      ctx.lineTo(px, pad);
      ctx.stroke();
      if (major && x <= vw - 16) {
        ctx.fillText(String(x), x === 0 ? pad + 6 : pad + x, 4);
      }
    }
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    for (let y = 0; y <= vh; y += 50) {
      const py = pad + y + 0.5;
      const major = y % 100 === 0;
      ctx.beginPath();
      ctx.moveTo(pad - (major ? 10 : 5), py);
      ctx.lineTo(pad, py);
      ctx.stroke();
      if (major && y <= vh - 8) {
        ctx.fillText(String(y), pad - 6, y === 0 ? pad + 7 : pad + y);
      }
    }
    ctx.strokeStyle = '#374151';
    ctx.strokeRect(pad - 0.5, pad - 0.5, vw + 1, vh + 1);
    return canvas.toDataURL('image/png');
  })()`, true);

  return Buffer.from(dataUrl.replace(/^data:image\/png;base64,/, ''), 'base64');
}

function clamp(val, lo, hi) {
  return Math.max(lo, Math.min(hi, val));
}

function readJsonBody(req) {
  return new Promise((resolveBody, rejectBody) => {
    let raw = '';
    req.setEncoding('utf8');
    req.on('data', chunk => {
      raw += chunk;
      if (raw.length > 2_000_000) {
        rejectBody(new Error('Request body too large'));
      }
    });
    req.on('end', () => {
      try {
        resolveBody(raw ? JSON.parse(raw) : {});
      } catch (err) {
        rejectBody(err);
      }
    });
    req.on('error', rejectBody);
  });
}

function sendJson(res, status, obj) {
  const body = JSON.stringify(obj, null, 2) + '\n';
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(body);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const config = JSON.parse(readFileSync(resolve(args.config), 'utf8'));
  const task = config.task;
  const vw = config.viewport?.width ?? 1280;
  const vh = config.viewport?.height ?? 852;
  const maxSteps = config.max_steps ?? task.max_steps ?? 16;
  const outDir = resolve(config.output_dir);
  const readyFile = resolve(config.ready_file);
  const origin = new URL(config.base_url).origin;

  mkdirSync(outDir, { recursive: true });

  const browserPath = findBrowser(config.browser);
  const browser = await launchBrowser(browserPath);
  const cdp = new CdpClient(browser.wsUrl);
  let httpServer = null;
  let browserVersion = null;
  let shuttingDown = false;

  const requestShutdown = async () => {
    if (shuttingDown) return;
    shuttingDown = true;
    try {
      if (httpServer) httpServer.close();
    } catch { /* ignore */ }
    cdp.close();
    await browser.close();
  };

  try {
    await cdp.ready;
    const ver = await cdp.send('Browser.getVersion');
    browserVersion = ver.product || null;

    // App tab in isolated browser context
    const ctx = await cdp.send('Target.createBrowserContext', { disposeOnDetach: false });
    const appTarget = await cdp.send('Target.createTarget', {
      url: 'about:blank',
      browserContextId: ctx.browserContextId,
      width: vw,
      height: vh,
    });
    const appSessionId = (await cdp.send('Target.attachToTarget', { targetId: appTarget.targetId, flatten: true })).sessionId;

    // Helper ruler tab (separate window so renderer is never background-throttled)
    const rulerTarget = await cdp.send('Target.createTarget', {
      url: 'about:blank',
      browserContextId: ctx.browserContextId,
      newWindow: true,
    });
    const rulerSessionId = (await cdp.send('Target.attachToTarget', { targetId: rulerTarget.targetId, flatten: true })).sessionId;

    const allNetwork = [];
    const reqMeta = new Map();
    let stepNetwork = [];
    let pageErrors = [];
    let inflight = 0;

    cdp.on('Runtime.exceptionThrown', params => {
      const desc = params.exceptionDetails?.exception?.description || params.exceptionDetails?.text || 'Uncaught exception';
      pageErrors.push(desc.slice(0, 300));
    }, appSessionId);
    cdp.on('Network.requestWillBeSent', params => {
      const url = params.request?.url || '';
      if (url.startsWith(origin)) {
        inflight++;
        reqMeta.set(params.requestId, {
          method: params.request?.method || 'GET',
          path: new URL(url).pathname + new URL(url).search,
        });
      }
    }, appSessionId);
    cdp.on('Network.loadingFinished', params => {
      if (reqMeta.has(params.requestId)) inflight = Math.max(0, inflight - 1);
    }, appSessionId);
    cdp.on('Network.loadingFailed', params => {
      if (reqMeta.has(params.requestId)) inflight = Math.max(0, inflight - 1);
    }, appSessionId);
    cdp.on('Network.responseReceived', params => {
      const meta = reqMeta.get(params.requestId);
      if (!meta) return;
      const status = params.response?.status || 0;
      if (meta.path.startsWith('/api/') || status >= 400) {
        const entry = { method: meta.method, path: meta.path, status };
        stepNetwork.push(entry);
        allNetwork.push(entry);
      }
    }, appSessionId);

    const waitNetworkIdle = async (timeoutMs = 900) => {
      const end = Date.now() + timeoutMs;
      let quiet = 0;
      while (Date.now() < end) {
        if (inflight === 0) {
          quiet++;
          if (quiet >= 3) return;
        } else {
          quiet = 0;
        }
        await sleep(50);
      }
    };

    await cdp.send('Page.enable', {}, appSessionId);
    await cdp.send('Runtime.enable', {}, appSessionId);
    await cdp.send('Network.enable', {}, appSessionId);
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true }, appSessionId);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: vw,
      height: vh,
      deviceScaleFactor: 1,
      mobile: Boolean(config.viewport?.mobile),
    }, appSessionId);
    await cdp.send('Emulation.setEmulatedMedia', {
      features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
    }, appSessionId);

    await cdp.send('Page.enable', {}, rulerSessionId);
    await cdp.send('Runtime.enable', {}, rulerSessionId);

    const fullUrl = new URL(task.url || '/', config.base_url).toString();
    await cdp.send('Page.navigate', { url: fullUrl }, appSessionId);
    await waitForPageLoad(cdp, appSessionId, 20000);
    await settlePaint(cdp, appSessionId);

    for (const step of task.setup || []) {
      if (step.op === 'wait') await sleep(step.ms ?? 250);
      else if (step.op === 'wait_for') {
        const ok = await waitForCondition(cdp, appSessionId, step.value, step.timeout_ms ?? 15000);
        if (!ok) throw new Error(`setup wait_for timed out: ${step.value}`);
      } else if (step.op === 'eval') {
        await evalJs(cdp, appSessionId, step.value, true);
      } else {
        throw new Error(`Unsupported task setup op: ${step.op}`);
      }
      await settlePaint(cdp, appSessionId);
    }

    if (task.ready) {
      const ok = await waitForCondition(cdp, appSessionId, task.ready, 15000);
      if (!ok) throw new Error(`task.ready timed out: ${task.ready}`);
    }
    await waitNetworkIdle(800);
    await settlePaint(cdp, appSessionId);

    const capturePair = async idx => {
      const label = String(idx).padStart(2, '0');
      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' }, appSessionId);
      const cleanBuf = Buffer.from(shot.data, 'base64');
      const gridBuf = await renderRulerPng(cdp, rulerSessionId, shot.data, vw, vh);
      const cleanName = `step-${label}.png`;
      const gridName = `step-${label}-grid.png`;
      const cleanPath = join(outDir, cleanName);
      const gridPath = join(outDir, gridName);
      writeFileSync(cleanPath, cleanBuf);
      writeFileSync(gridPath, gridBuf);
      return {
        cleanName,
        gridName,
        cleanPath,
        gridPath,
        decoded: decodePng(cleanBuf),
      };
    };

    const runProbe = async () => {
      if (!task.step_probe_js) return null;
      try {
        return await evalJs(cdp, appSessionId, task.step_probe_js, true);
      } catch (err) {
        return { error: String(err?.message || err) };
      }
    };

    const isInputFocused = async () => {
      try {
        return Boolean(await evalJs(cdp, appSessionId, `(() => {
          const el = document.activeElement;
          if (!el) return false;
          if (el.tagName === 'TEXTAREA' || el.isContentEditable) return true;
          if (el.tagName === 'INPUT') {
            const t = (el.type || 'text').toLowerCase();
            return !['button','submit','reset','checkbox','radio','file','range','color','image'].includes(t);
          }
          return false;
        })()`, false));
      } catch {
        return false;
      }
    };

    const hitElementDesc = async (x, y) => {
      try {
        return await evalJs(cdp, appSessionId, `(() => {
          const el = document.elementFromPoint(${x}, ${y});
          if (!el) return null;
          const btn = el.closest('button, a, input, select, textarea, summary, [role=button], [role=menuitem], [role=tab]') || el;
          const tag = btn.tagName.toLowerCase();
          const id = btn.id ? '#' + btn.id : '';
          const cls = (!id && typeof btn.className === 'string' && btn.className.trim())
            ? '.' + btn.className.trim().split(/\\s+/).slice(0, 2).join('.')
            : '';
          const txt = (btn.getAttribute('aria-label') || btn.textContent || btn.getAttribute('placeholder') || btn.title || '')
            .replace(/\\s+/g, ' ').trim().slice(0, 48);
          return tag + id + cls + (txt ? ' "' + txt + '"' : '');
        })()`, false);
      } catch {
        return null;
      }
    };

    let currentStep = 0;
    let done = false;
    let claimedStatus = null;
    let claimedSummary = '';
    let evaluation = null;
    let prevShot = await capturePair(0);
    const probes = [];
    const initProbe = await runProbe();
    if (initProbe !== null) probes.push(initProbe);
    const steps = [];
    // Clear initial setup network calls from the agent's action log, while keeping setup-generated images separate
    allNetwork.length = 0;
    stepNetwork = [];
    pageErrors = [];

    const finalizeEpisode = async (status, summary) => {
      claimedStatus = status;
      claimedSummary = summary || '';
      done = true;

      if (task.evaluate_js) {
        try {
          await evalJs(
            cdp,
            appSessionId,
            `window.__perceptPrivate = ${JSON.stringify({ network: allNetwork, probes, page_errors: pageErrors })};`,
            false,
          );
          evaluation = await evalJs(cdp, appSessionId, task.evaluate_js, true);
        } catch (err) {
          evaluation = {
            verified: false,
            checks: {},
            error: String(err?.message || err).slice(0, 500),
          };
        }
      } else {
        evaluation = { verified: null, checks: {} };
      }

      const trace = {
        schema: 'percept.explore.trace.v1',
        task_id: task.id,
        task_title: task.title || task.id,
        goal: task.goal,
        viewport: { width: vw, height: vh },
        ruler_pad: RULER_PAD,
        max_steps: maxSteps,
        browser_version: browserVersion,
        initial_screenshot: prevShot.cleanName,
        initial_grid: prevShot.gridName,
        steps_taken: steps.length,
        claimed_status: claimedStatus,
        claimed_summary: claimedSummary,
        evaluation,
        page_errors: pageErrors,
        steps,
      };
      writeFileSync(join(outDir, 'trace.json'), JSON.stringify(trace, null, 2) + '\n', 'utf8');
      return trace;
    };

    const initialCleanName = prevShot.cleanName;
    const initialGridName = prevShot.gridName;

    httpServer = createServer(async (req, res) => {
      try {
        const reqUrl = new URL(req.url || '/', 'http://127.0.0.1');
        if (req.method === 'GET' && reqUrl.pathname === '/state') {
          sendJson(res, 200, {
            task_id: task.id,
            goal: task.goal,
            viewport: { width: vw, height: vh },
            ruler_pad: RULER_PAD,
            step: currentStep,
            max_steps: maxSteps,
            done,
            screenshot_clean: prevShot.cleanPath,
            screenshot_grid: prevShot.gridPath,
            evaluation,
          });
          return;
        }
        if (req.method === 'POST' && reqUrl.pathname === '/shutdown') {
          sendJson(res, 200, { ok: true });
          setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 100);
          return;
        }
        if (req.method === 'POST' && reqUrl.pathname === '/act') {
          if (done) {
            sendJson(res, 409, { error: 'Episode already finished', done: true, evaluation });
            return;
          }
          const body = await readJsonBody(req);
          const action = body.action || {};
          const actionType = action.type;
          const observation = String(body.observation || '').slice(0, 600);
          const confusion = String(body.confusion || '').slice(0, 600);
          const thought = String(body.thought || '').slice(0, 600);

          const beforeCleanName = prevShot.cleanName;
          const beforeGridName = prevShot.gridName;
          let privateHit = null;
          let normalizedAction = { type: actionType };
          let actionApplied = true;
          let stepErr = null;
          stepNetwork = [];

          if (actionType === 'stop') {
            normalizedAction = {
              type: 'stop',
              status: action.status === 'complete' ? 'complete' : 'stuck',
              summary: String(action.summary || '').slice(0, 500),
            };
            steps.push({
              step: currentStep + 1,
              screenshot_before: beforeCleanName,
              screenshot_grid_before: beforeGridName,
              screenshot_after: beforeCleanName,
              observation,
              confusion,
              thought,
              action: normalizedAction,
              receipt: {
                step: currentStep + 1,
                action_applied: true,
                screen_changed: false,
                change_pct: 0,
                focused_input: await isInputFocused(),
                steps_remaining: Math.max(0, maxSteps - currentStep),
                done: true,
              },
              private: { hit: null, network: [], error: null },
            });
            const trace = await finalizeEpisode(normalizedAction.status, normalizedAction.summary);
            // Fix initial_screenshot pointer to step-00
            trace.initial_screenshot = initialCleanName;
            trace.initial_grid = initialGridName;
            writeFileSync(join(outDir, 'trace.json'), JSON.stringify(trace, null, 2) + '\n', 'utf8');
            sendJson(res, 200, {
              receipt: steps.at(-1).receipt,
              done: true,
              evaluation,
            });
            setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 150);
            return;
          }

          try {
            if (actionType === 'click' || actionType === 'double_click') {
              const x = clamp(Math.round(Number(action.x)), 0, vw - 1);
              const y = clamp(Math.round(Number(action.y)), 0, vh - 1);
              normalizedAction = { type: actionType, x, y };
              privateHit = await hitElementDesc(x, y);
              await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
              const clicks = actionType === 'double_click' ? [1, 2] : [1];
              for (const count of clicks) {
                await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: count }, appSessionId);
                await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: count }, appSessionId);
              }
              await sleep(300);
              await waitNetworkIdle(1200);
            } else if (actionType === 'hover') {
              const x = clamp(Math.round(Number(action.x)), 0, vw - 1);
              const y = clamp(Math.round(Number(action.y)), 0, vh - 1);
              normalizedAction = { type: 'hover', x, y };
              privateHit = await hitElementDesc(x, y);
              await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
              await sleep(300);
            } else if (actionType === 'type') {
              const text = String(action.text ?? '').slice(0, 500);
              const clear = Boolean(action.clear);
              normalizedAction = { type: 'type', text, clear };
              if (clear) {
                await dispatchKeyChord(cdp, appSessionId, 'Control+a');
                await sleep(50);
                await dispatchKeyChord(cdp, appSessionId, 'Backspace');
                await sleep(50);
              }
              if (text) {
                await cdp.send('Input.insertText', { text }, appSessionId);
              }
              await sleep(180);
            } else if (actionType === 'key') {
              const keyName = String(action.key || '');
              normalizedAction = { type: 'key', key: keyName };
              await dispatchKeyChord(cdp, appSessionId, keyName);
              await sleep(220);
              await waitNetworkIdle(800);
            } else if (actionType === 'scroll') {
              const x = clamp(Math.round(Number(action.x ?? vw / 2)), 0, vw - 1);
              const y = clamp(Math.round(Number(action.y ?? vh / 2)), 0, vh - 1);
              const dy = clamp(Math.round(Number(action.dy ?? 400)), -1200, 1200);
              normalizedAction = { type: 'scroll', x, y, dy };
              await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
              await cdp.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x, y, deltaX: 0, deltaY: dy }, appSessionId);
              await sleep(280);
            } else if (actionType === 'wait') {
              const ms = clamp(Math.round(Number(action.ms ?? 1500)), 100, 5000);
              normalizedAction = { type: 'wait', ms };
              await sleep(ms);
              await waitNetworkIdle(800);
            } else {
              actionApplied = false;
              stepErr = `Unsupported action type: ${actionType}`;
            }
          } catch (err) {
            actionApplied = false;
            stepErr = String(err?.message || err).slice(0, 300);
          }

          await settlePaint(cdp, appSessionId);
          currentStep++;
          const nextShot = await capturePair(currentStep);
          const diff = pixelDiffStats(prevShot.decoded, nextShot.decoded, 12);
          const screenChanged = diff.changedFraction >= 0.0005;
          const changePct = Math.round(diff.changedFraction * 10000) / 100;
          const focusedInput = await isInputFocused();
          const probe = await runProbe();
          if (probe !== null) probes.push(probe);

          const reachedLimit = currentStep >= maxSteps;
          const receipt = {
            step: currentStep,
            action_applied: actionApplied,
            screen_changed: screenChanged,
            change_pct: changePct,
            focused_input: focusedInput,
            steps_remaining: Math.max(0, maxSteps - currentStep),
            screenshot_grid: nextShot.gridPath,
            done: reachedLimit,
          };

          steps.push({
            step: currentStep,
            screenshot_before: beforeCleanName,
            screenshot_grid_before: beforeGridName,
            screenshot_after: nextShot.cleanName,
            observation,
            confusion,
            thought,
            action: normalizedAction,
            receipt,
            private: { hit: privateHit, network: [...stepNetwork], probe, error: stepErr },
          });

          prevShot = nextShot;

          if (reachedLimit) {
            const trace = await finalizeEpisode('budget_exhausted', `Reached max_steps (${maxSteps})`);
            trace.initial_screenshot = initialCleanName;
            trace.initial_grid = initialGridName;
            writeFileSync(join(outDir, 'trace.json'), JSON.stringify(trace, null, 2) + '\n', 'utf8');
            sendJson(res, 200, { receipt, done: true, evaluation });
            setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 150);
            return;
          }

          sendJson(res, 200, { receipt, done: false });
          return;
        }
        sendJson(res, 404, { error: 'Not found' });
      } catch (err) {
        sendJson(res, 400, { error: String(err?.message || err) });
      }
    });

    await new Promise(resolveListen => httpServer.listen(0, '127.0.0.1', resolveListen));
    const addr = httpServer.address();
    const readyPayload = {
      port: addr.port,
      url: `http://127.0.0.1:${addr.port}`,
      task_id: task.id,
      goal: task.goal,
      viewport: { width: vw, height: vh },
      ruler_pad: RULER_PAD,
      step: 0,
      max_steps: maxSteps,
      screenshot_clean: prevShot.cleanPath,
      screenshot_grid: prevShot.gridPath,
    };
    writeFileSync(readyFile, JSON.stringify(readyPayload, null, 2) + '\n', 'utf8');

    process.on('SIGTERM', () => { requestShutdown().finally(() => process.exit(0)); });
    process.on('SIGINT', () => { requestShutdown().finally(() => process.exit(0)); });
  } catch (err) {
    await requestShutdown();
    throw err;
  }
}

main().catch(err => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
