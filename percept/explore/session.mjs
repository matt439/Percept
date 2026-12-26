import { randomBytes } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import {
  applyPreNavHooks,
  atomicWriteJsonSync,
  CdpClient,
  dispatchClick,
  dispatchFill,
  dispatchKeyChord,
  evalInIsolatedWorld,
  evalJs,
  findBrowser,
  isSameOrigin,
  launchBrowser,
  settleAfterInteraction,
  settlePaint,
  toWellFormedStr,
  waitForCondition,
  waitForPageLoad,
} from '../shared/cdp_runtime.mjs';
import { decodePng, pixelDiffStats } from '../shared/png_util.mjs';

const MAX_BODY_BYTES = 2 * 1024 * 1024; // 2 MiB UTF-8 byte cap
const MAX_PAGE_ERRORS = 100;
const MAX_NETWORK_ENTRIES = 500;
const MAX_PATH_LEN = 300;
const MAX_ERR_LEN = 300;
const SELECT_ALL_RE = /^(?:ctrl|control|cmd|command|meta)\+a$/i;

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

async function renderRulerPng(cdp, rulerSessionId, cleanBase64, vw, vh, rulerPad) {
  const dataUrl = await evalJs(cdp, rulerSessionId, `(async () => {
    const pad = ${rulerPad};
    const vw = ${vw};
    const vh = ${vh};
    const img = new Image();
    await new Promise((resolveLoad, rejectLoad) => {
      img.onload = resolveLoad;
      img.onerror = () => rejectLoad(new Error('Failed to load screenshot into ruler canvas'));
      img.src = 'data:image/png;base64,' + ${JSON.stringify(cleanBase64)};
    });
    if (img.naturalWidth !== vw || img.naturalHeight !== vh) {
      throw new Error('Screenshot dimensions mismatch: got ' + img.naturalWidth + 'x' + img.naturalHeight + ', expected ' + vw + 'x' + vh);
    }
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
      ctx.moveTo(px, pad - (major ? 6 : 3));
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
      ctx.moveTo(pad - (major ? 5 : 3), py);
      ctx.lineTo(pad, py);
      ctx.stroke();
      if (major && y <= vh - 8) {
        ctx.fillText(String(y), pad - 7, y === 0 ? pad + 7 : pad + y);
      }
    }
    // Frame around screenshot without overwriting rightmost/bottommost app pixel row/col.
    ctx.strokeStyle = '#374151';
    ctx.strokeRect(pad - 0.5, pad - 0.5, vw + 1, vh + 1);
    return canvas.toDataURL('image/png');
  })()`, true);

  if (typeof dataUrl !== 'string' || !dataUrl.startsWith('data:image/png;base64,')) {
    throw new Error('Ruler canvas returned invalid PNG data URL');
  }
  return Buffer.from(dataUrl.slice('data:image/png;base64,'.length), 'base64');
}

function clamp(val, lo, hi) {
  return Math.max(lo, Math.min(hi, val));
}

function parseFiniteNum(val) {
  return typeof val === 'number' && Number.isFinite(val) ? val : null;
}

function readJsonBody(req) {
  return new Promise((resolveBody, rejectBody) => {
    const chunks = [];
    let totalBytes = 0;
    let rejected = false;

    const fail = (message, statusCode) => {
      if (rejected) return;
      rejected = true;
      const err = new Error(message);
      err.statusCode = statusCode;
      rejectBody(err);
    };

    req.on('data', chunk => {
      if (rejected) return;
      const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      totalBytes += buf.length;
      if (totalBytes > MAX_BODY_BYTES) {
        // Pause rather than destroy so HTTP 413 can be flushed cleanly before socket close.
        try { req.pause(); } catch { /* ignore */ }
        fail('Request body too large', 413);
        return;
      }
      chunks.push(buf);
    });
    req.on('end', () => {
      if (rejected) return;
      try {
        const raw = Buffer.concat(chunks).toString('utf8');
        const parsed = raw ? JSON.parse(raw) : {};
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          fail('Request body must be a JSON object', 400);
          return;
        }
        resolveBody(parsed);
      } catch {
        fail('Invalid JSON request body', 400);
      }
    });
    req.on('error', err => {
      if (!rejected) fail(String(err?.message || err), 400);
    });
  });
}

function sendJson(res, status, obj, extraHeaders = {}) {
  const body = JSON.stringify(obj, null, 2) + '\n';
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    ...extraHeaders,
  });
  res.end(body);
}

function validateEvaluationShape(raw) {
  if (raw === null || raw === undefined || typeof raw !== 'object' || Array.isArray(raw)) {
    return {
      verified: false,
      checks: {},
      error: `evaluate_js must return an object { verified, checks } (got ${raw === null ? 'null' : Array.isArray(raw) ? 'array' : typeof raw})`,
    };
  }
  const verified = raw.verified;
  if (verified !== true && verified !== false && verified !== null) {
    return {
      verified: false,
      checks: {},
      error: `evaluate_js returned invalid 'verified' value: ${typeof verified}`,
    };
  }
  const checks = raw.checks === undefined ? {} : raw.checks;
  if (checks === null || typeof checks !== 'object' || Array.isArray(checks)) {
    return {
      verified: false,
      checks: {},
      error: "evaluate_js 'checks' must be a plain object",
    };
  }
  return { ...raw, verified, checks };
}

function resolveCoord(raw, maxDim, label) {
  const num = parseFiniteNum(raw);
  if (num === null) {
    return { ok: false, error: `Requires finite numeric ${label}` };
  }
  const r = Math.round(num);
  if (r < 0 || r > maxDim) {
    return { ok: false, error: `Coordinate ${label}=${r} is outside viewport [0, ${maxDim}]` };
  }
  const clamped = r === maxDim ? maxDim - 1 : r;
  return { ok: true, value: clamped, requested: clamped !== r ? r : null };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const config = JSON.parse(readFileSync(resolve(args.config), 'utf8'));
  const task = config.task;
  const vp = { ...(config.viewport || {}), ...(task.viewport || {}) };
  const vw = Math.max(1, Math.round(Number(vp.width ?? 1280)));
  const vh = Math.max(1, Math.round(Number(vp.height ?? 852)));
  const isMobile = Boolean(vp.mobile);
  const isTouch = Boolean(vp.touch ?? isMobile);
  const rulerPad = vh >= 1000 ? 36 : 28;
  const maxSteps = config.max_steps ?? task.max_steps ?? 16;
  const outDir = resolve(config.output_dir);
  const readyFile = resolve(config.ready_file);
  const origin = new URL(config.base_url).origin;
  const sessionToken = randomBytes(32).toString('hex');

  const trackOrigins = new Set([origin]);
  for (const extra of [...(config.track_origins || []), ...(task.track_origins || [])]) {
    try { trackOrigins.add(new URL(extra).origin); } catch { /* ignore invalid origin */ }
  }
  const includeOriginInNet = trackOrigins.size > 1;
  const rawPrefixes = Array.isArray(task.api_prefixes)
    ? task.api_prefixes
    : Array.isArray(config.api_prefixes)
      ? config.api_prefixes
      : ['/api/'];
  const apiPrefixes = rawPrefixes.filter(p => typeof p === 'string' && p.length > 0);

  const isTrackedOrigin = url => {
    for (const o of trackOrigins) {
      if (isSameOrigin(url, o)) return true;
    }
    return false;
  };
  const isApiPath = path => apiPrefixes.some(prefix => path.startsWith(prefix));

  mkdirSync(outDir, { recursive: true });

  const browserPath = findBrowser(config.browser);
  let httpServer = null;
  let browserVersion = null;
  let browserClosedUnexpectedly = false;
  let shutdownPromise = null;
  let acting = false;
  let exitAfterAct = false;

  const browser = await launchBrowser(browserPath, {
    prefix: 'percept-explore-',
    onExit: () => {
      if (!shutdownPromise) {
        browserClosedUnexpectedly = true;
        handleUnexpectedClose();
      }
    },
  });
  const cdp = new CdpClient(browser.wsUrl);

  const requestShutdown = () => {
    if (shutdownPromise) return shutdownPromise;
    shutdownPromise = (async () => {
      if (httpServer) {
        await new Promise(resolveClose => {
          try {
            httpServer.close(() => resolveClose());
            setTimeout(resolveClose, 500).unref();
          } catch {
            resolveClose();
          }
        });
      }
      await browser.close(cdp);
      cdp.close();
    })();
    return shutdownPromise;
  };

  const handleUnexpectedClose = () => {
    if (acting) {
      exitAfterAct = true;
      return;
    }
    requestShutdown().finally(() => process.exit(1));
  };

  cdp.onClose(() => {
    if (!shutdownPromise) {
      browserClosedUnexpectedly = true;
      handleUnexpectedClose();
    }
  });

  // Register signal handlers immediately so startup interrupts never orphan Chromium.
  const onSignal = sig => {
    requestShutdown().finally(() => process.exit(sig === 'SIGINT' ? 130 : 143));
  };
  process.once('SIGINT', onSignal);
  process.once('SIGTERM', onSignal);

  try {
    await cdp.ready;
    const ver = await cdp.send('Browser.getVersion');
    browserVersion = ver.product || null;

    // App tab in isolated browser context
    const ctx = await cdp.send('Target.createBrowserContext', { disposeOnDetach: false });
    await cdp.send('Browser.setDownloadBehavior', {
      behavior: 'deny',
      browserContextId: ctx.browserContextId,
    }).catch(() => {});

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

    // Automatically close unexpected popup tabs opened inside this browser context.
    cdp.on('Target.targetCreated', params => {
      const info = params.targetInfo;
      if (!info || info.type !== 'page') return;
      if (info.browserContextId !== ctx.browserContextId) return;
      if (info.targetId === appTarget.targetId || info.targetId === rulerTarget.targetId) return;
      cdp.send('Target.closeTarget', { targetId: info.targetId }, undefined, 2000).catch(() => {});
    });
    await cdp.send('Target.setDiscoverTargets', { discover: true }).catch(() => {});

    const allNetwork = [];
    const reqMeta = new Map();
    const inflightIds = new Set();
    let stepNetwork = [];
    const pageErrors = [];

    const pushPageError = msg => {
      if (pageErrors.length < MAX_PAGE_ERRORS) {
        pageErrors.push(toWellFormedStr(msg, MAX_ERR_LEN));
      }
    };
    const pushNetworkEntry = entry => {
      if (stepNetwork.length < MAX_NETWORK_ENTRIES) stepNetwork.push(entry);
      if (allNetwork.length < MAX_NETWORK_ENTRIES) allNetwork.push(entry);
    };

    cdp.on('Runtime.exceptionThrown', params => {
      const ex = params.exceptionDetails?.exception;
      const desc = ex?.description
        || (ex?.value !== undefined ? String(ex.value) : null)
        || params.exceptionDetails?.text
        || 'Uncaught exception';
      pushPageError(desc);
    }, appSessionId);
    cdp.on('Page.javascriptDialogOpening', params => {
      const kind = params.type || 'dialog';
      const msg = toWellFormedStr(params.message || '', 200);
      pushPageError(`JS ${kind} dialog auto-dismissed: ${msg}`);
      cdp.send('Page.handleJavaScriptDialog', { accept: false }, appSessionId, 3000).catch(() => {});
    }, appSessionId);
    cdp.on('Network.requestWillBeSent', params => {
      const reqId = params.requestId;
      // On 3xx redirects, log the prior tracked request before replacing or clearing reqMeta.
      if (params.redirectResponse) {
        const prev = reqMeta.get(reqId);
        if (prev) {
          const rStatus = params.redirectResponse.status || 0;
          if (isApiPath(prev.path) || rStatus >= 400) {
            pushNetworkEntry({
              method: prev.method,
              path: prev.path,
              ...(includeOriginInNet ? { origin: prev.origin } : {}),
              status: rStatus,
            });
          }
        }
      }
      const url = params.request?.url || '';
      if (!isTrackedOrigin(url)) {
        reqMeta.delete(reqId);
        inflightIds.delete(reqId);
        return;
      }
      let path = '';
      let parsedOrigin = '';
      try {
        const parsed = new URL(url);
        parsedOrigin = parsed.origin;
        path = toWellFormedStr(parsed.pathname + parsed.search, MAX_PATH_LEN);
      } catch {
        reqMeta.delete(reqId);
        inflightIds.delete(reqId);
        return;
      }
      const isStream = params.type === 'EventSource';
      if (!isStream) {
        inflightIds.add(reqId);
      } else {
        inflightIds.delete(reqId);
      }
      reqMeta.set(reqId, {
        method: params.request?.method || 'GET',
        path,
        origin: parsedOrigin,
        isStream,
      });
    }, appSessionId);
    cdp.on('Network.loadingFinished', params => {
      inflightIds.delete(params.requestId);
      reqMeta.delete(params.requestId);
    }, appSessionId);
    cdp.on('Network.loadingFailed', params => {
      const reqId = params.requestId;
      const meta = reqMeta.get(reqId);
      inflightIds.delete(reqId);
      reqMeta.delete(reqId);
      if (params.canceled) return;
      if (meta) {
        pushNetworkEntry({
          method: meta.method,
          path: meta.path,
          ...(includeOriginInNet ? { origin: meta.origin } : {}),
          status: 0,
          error: toWellFormedStr(params.errorText || 'loadingFailed', 200),
        });
      }
    }, appSessionId);
    cdp.on('Network.responseReceived', params => {
      const reqId = params.requestId;
      const meta = reqMeta.get(reqId);
      if (!meta) return;
      const ct = String(params.response?.headers?.['content-type'] || params.response?.headers?.['Content-Type'] || '').toLowerCase();
      if (ct.includes('text/event-stream')) {
        meta.isStream = true;
        inflightIds.delete(reqId);
      }
      const status = params.response?.status || 0;
      if (isApiPath(meta.path) || status >= 400) {
        pushNetworkEntry({
          method: meta.method,
          path: meta.path,
          ...(includeOriginInNet ? { origin: meta.origin } : {}),
          status,
        });
      }
    }, appSessionId);

    const waitNetworkIdle = async (timeoutMs = 900) => {
      const end = Date.now() + timeoutMs;
      let quiet = 0;
      while (Date.now() < end) {
        if (inflightIds.size === 0) {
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
      mobile: isMobile,
    }, appSessionId);
    if (isTouch) {
      await cdp.send('Emulation.setTouchEmulationEnabled', {
        enabled: true,
        maxTouchPoints: 5,
      }, appSessionId);
    }
    await cdp.send('Emulation.setEmulatedMedia', {
      features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
    }, appSessionId);

    await cdp.send('Page.enable', {}, rulerSessionId);
    await cdp.send('Runtime.enable', {}, rulerSessionId);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: vw + rulerPad,
      height: vh + rulerPad,
      deviceScaleFactor: 1,
      mobile: false,
    }, rulerSessionId);

    await applyPreNavHooks(cdp, appSessionId, origin, config, task);

    const fullUrl = task.url
      ? new URL(task.url, config.base_url).toString()
      : new URL(config.base_url).toString();
    const navRes = await cdp.send('Page.navigate', { url: fullUrl }, appSessionId);
    if (navRes?.errorText) {
      throw new Error(`Navigation failed (${fullUrl}): ${navRes.errorText}`);
    }
    const loaded = await waitForPageLoad(cdp, appSessionId, 20000);
    if (!loaded) {
      throw new Error(`Page failed to finish loading within 20s: ${fullUrl}`);
    }
    await settlePaint(cdp, appSessionId);

    const setupSteps = task.setup || [];
    for (let si = 0; si < setupSteps.length; si++) {
      const step = setupSteps[si];
      if (step.op === 'wait') {
        await sleep(step.ms ?? 250);
      } else if (step.op === 'wait_for') {
        const cond = step.value !== undefined && step.value !== null ? step.value : step.selector;
        const ok = await waitForCondition(cdp, appSessionId, cond, step.timeout_ms ?? 15000);
        if (!ok) {
          const errNote = pageErrors.length ? `\nPage errors: ${pageErrors.join(' | ')}` : '';
          throw new Error(`setup[${si}] wait_for timed out: ${JSON.stringify(cond)}${errNote}`);
        }
      } else if (step.op === 'eval') {
        await evalJs(cdp, appSessionId, step.value, true);
      } else if (step.op === 'click' || step.op === 'tap') {
        const info = await evalJs(cdp, appSessionId, `(() => {
          const qDeep = (root, sel) => {
            const hit = root.querySelector(sel);
            if (hit) return hit;
            for (const el of root.querySelectorAll('*')) {
              if (el.shadowRoot) { const sub = qDeep(el.shadowRoot, sel); if (sub) return sub; }
            }
            return null;
          };
          const el = qDeep(document, ${JSON.stringify(step.selector)});
          if (!el) return null;
          el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
          const r = el.getBoundingClientRect();
          return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
        })()`);
        if (!info) throw new Error(`setup[${si}] ${step.op} target missing: ${step.selector}`);
        await dispatchClick(cdp, appSessionId, info.x, info.y, step.op === 'tap' || isTouch);
        await sleep(100);
      } else if (step.op === 'fill') {
        await dispatchFill(cdp, appSessionId, step.selector, step.value);
      } else if (step.op === 'press') {
        await dispatchKeyChord(cdp, appSessionId, step.value);
        await sleep(80);
      } else {
        throw new Error(`Unsupported task setup op: ${step.op}`);
      }
      await settleAfterInteraction(cdp, appSessionId);
    }

    if (task.ready) {
      const ok = await waitForCondition(cdp, appSessionId, task.ready, task.ready_timeout_ms ?? 15000);
      if (!ok) {
        const errNote = pageErrors.length ? `\nPage errors: ${pageErrors.join(' | ')}` : '';
        throw new Error(`task.ready timed out: ${JSON.stringify(task.ready)}${errNote}`);
      }
    }
    await waitNetworkIdle(800);
    await settlePaint(cdp, appSessionId);

    const capturePair = async idx => {
      const label = String(idx).padStart(2, '0');
      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' }, appSessionId);
      const cleanBuf = Buffer.from(shot.data, 'base64');
      const gridBuf = await renderRulerPng(cdp, rulerSessionId, shot.data, vw, vh, rulerPad);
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
        return { error: toWellFormedStr(err?.message || err, MAX_ERR_LEN) };
      }
    };

    const isInputFocused = async () => {
      try {
        return Boolean(await evalInIsolatedWorld(cdp, appSessionId, `(() => {
          let el = document.activeElement;
          let depth = 0;
          while (el && depth < 16) {
            if (el.shadowRoot && el.shadowRoot.activeElement) {
              el = el.shadowRoot.activeElement;
              depth++;
              continue;
            }
            if (el.tagName === 'IFRAME') {
              try {
                if (el.contentDocument && el.contentDocument.activeElement) {
                  el = el.contentDocument.activeElement;
                  depth++;
                  continue;
                }
              } catch {}
            }
            break;
          }
          if (!el) return false;
          if (el.readOnly) return false;
          if (el.tagName === 'TEXTAREA' || el.isContentEditable) return true;
          if (el.tagName === 'INPUT') {
            const t = (el.type || 'text').toLowerCase();
            return !['button','submit','reset','checkbox','radio','file','range','color','image'].includes(t);
          }
          return false;
        })()`, false, 3000));
      } catch {
        return false;
      }
    };

    const hitElementDesc = async (x, y) => {
      try {
        return await evalInIsolatedWorld(cdp, appSessionId, `(() => {
          let el = document.elementFromPoint(${x}, ${y});
          let depth = 0;
          while (el && el.shadowRoot && typeof el.shadowRoot.elementFromPoint === 'function' && depth < 16) {
            const inner = el.shadowRoot.elementFromPoint(${x}, ${y});
            if (!inner || inner === el) break;
            el = inner;
            depth++;
          }
          if (!el) return null;
          const btn = el.closest('button, a, input, select, textarea, summary, [role=button], [role=menuitem], [role=tab]') || el;
          const tag = btn.tagName.toLowerCase();
          const id = btn.id ? '#' + btn.id : '';
          const cls = (!id && typeof btn.className === 'string' && btn.className.trim())
            ? '.' + btn.className.trim().split(/\\s+/).slice(0, 2).join('.')
            : '';
          const rawTxt = (btn.getAttribute('aria-label') || btn.textContent || btn.getAttribute('placeholder') || btn.title || '')
            .replace(/\\s+/g, ' ').trim().slice(0, 48);
          const txt = typeof rawTxt.toWellFormed === 'function' ? rawTxt.toWellFormed() : rawTxt;
          return tag + id + cls + (txt ? ' "' + txt + '"' : '');
        })()`, false, 3000);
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
    const initialCleanName = prevShot.cleanName;
    const initialGridName = prevShot.gridName;
    const probes = [];
    if (task.step_probe_js) {
      const initProbe = await runProbe();
      probes.push(initProbe ?? null);
    }
    const steps = [];
    // Clear setup-phase network calls from the agent's action log, but preserve pageErrors from initial load.
    allNetwork.length = 0;
    stepNetwork = [];

    const finalizeEpisode = async (status, summary, topLevelError = null) => {
      claimedStatus = status;
      claimedSummary = toWellFormedStr(summary || '', 500);
      done = true;

      if (task.evaluate_js) {
        if (browserClosedUnexpectedly || cdp.closed) {
          evaluation = {
            verified: false,
            checks: {},
            error: topLevelError || 'Browser closed before evaluation',
          };
        } else {
          try {
            const curHref = await evalJs(cdp, appSessionId, 'location.href', false, { timeoutMs: 2000 }).catch(() => '');
            if (curHref && !isTrackedOrigin(curHref)) {
              evaluation = {
                verified: false,
                checks: {},
                error: `Refusing to run evaluate_js on untracked origin: ${toWellFormedStr(curHref, 200)}`,
              };
            } else {
              const privatePayload = { network: allNetwork, probes, page_errors: pageErrors };
              await evalJs(
                cdp,
                appSessionId,
                `(() => { 'use strict'; Object.defineProperty(window, '__perceptPrivate', { value: Object.freeze(${JSON.stringify(privatePayload)}), configurable: true, writable: false, enumerable: false }); })();`,
                false,
              );
              const rawEval = await evalJs(cdp, appSessionId, task.evaluate_js, true);
              evaluation = validateEvaluationShape(rawEval);
            }
          } catch (err) {
            evaluation = {
              verified: false,
              checks: {},
              error: toWellFormedStr(err?.message || err, 500),
            };
          } finally {
            await evalJs(cdp, appSessionId, 'delete window.__perceptPrivate;', false).catch(() => {});
          }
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
        ruler_pad: rulerPad,
        max_steps: maxSteps,
        browser_version: browserVersion,
        initial_screenshot: initialCleanName,
        initial_grid: initialGridName,
        steps_taken: steps.length,
        claimed_status: claimedStatus,
        claimed_summary: claimedSummary,
        ...(topLevelError ? { error: toWellFormedStr(topLevelError, 800) } : {}),
        evaluation,
        page_errors: pageErrors,
        steps,
      };
      atomicWriteJsonSync(join(outDir, 'trace.json'), trace);
      return trace;
    };

    let expectedHost = '';
    httpServer = createServer(async (req, res) => {
      try {
        // Security checks: exact loopback Host, no browser Origin/cross-site CSRF, bearer token.
        if (expectedHost && req.headers.host !== expectedHost) {
          sendJson(res, 403, { error: 'Forbidden Host header' });
          return;
        }
        if (req.headers.origin || req.headers['sec-fetch-site'] === 'cross-site') {
          sendJson(res, 403, { error: 'Cross-origin requests forbidden' });
          return;
        }
        const auth = req.headers.authorization || '';
        if (auth !== `Bearer ${sessionToken}`) {
          sendJson(res, 401, { error: 'Unauthorized' });
          return;
        }

        const reqUrl = new URL(req.url || '/', `http://${expectedHost || '127.0.0.1'}`);
        if (req.method === 'GET' && reqUrl.pathname === '/state') {
          sendJson(res, 200, {
            task_id: task.id,
            goal: task.goal,
            viewport: { width: vw, height: vh },
            ruler_pad: rulerPad,
            step: currentStep,
            max_steps: maxSteps,
            done,
            busy: acting,
            screenshot_clean: prevShot.cleanPath,
            screenshot_grid: prevShot.gridPath,
            evaluation,
          });
          return;
        }
        if (req.method === 'POST' && reqUrl.pathname === '/shutdown') {
          const body = await readJsonBody(req).catch(() => ({}));
          const waitedStart = Date.now();
          while (acting && Date.now() - waitedStart < 3000) {
            await sleep(50);
          }
          if (!done) {
            const st = typeof body.status === 'string' && body.status ? body.status : 'aborted';
            const errMsg = typeof body.error === 'string' && body.error ? body.error : null;
            await finalizeEpisode(st, errMsg || 'Session shut down early', errMsg);
          }
          sendJson(res, 200, { ok: true, finalized: done });
          setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 100);
          return;
        }
        if (req.method === 'POST' && reqUrl.pathname === '/act') {
          const ctype = String(req.headers['content-type'] || '').toLowerCase();
          if (!ctype.startsWith('application/json')) {
            sendJson(res, 415, { error: 'Content-Type must be application/json' });
            return;
          }
          if (browserClosedUnexpectedly || cdp.closed) {
            sendJson(res, 503, { error: 'Browser session closed unexpectedly' });
            if (exitAfterAct) setTimeout(() => { requestShutdown().finally(() => process.exit(1)); }, 50);
            return;
          }
          if (done) {
            sendJson(res, 409, { error: 'Episode already finished', done: true, evaluation });
            return;
          }
          if (acting) {
            sendJson(res, 409, { error: 'Another action is already in progress' });
            return;
          }
          acting = true;
          try {
            const body = await readJsonBody(req);
            const action = (body.action && typeof body.action === 'object' && !Array.isArray(body.action)) ? body.action : {};
            const actionType = action.type;
            const observation = toWellFormedStr(body.observation || '', 600);
            const confusion = toWellFormedStr(body.confusion || '', 600);
            const thought = toWellFormedStr(body.thought || '', 600);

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
                summary: toWellFormedStr(action.summary || '', 500),
              };
              const stopStepNum = currentStep + 1;
              const stopReceipt = {
                step: stopStepNum,
                action_applied: true,
                screen_changed: false,
                change_pct: 0,
                changed_pixels: 0,
                focused_input: await isInputFocused(),
                steps_remaining: Math.max(0, maxSteps - stopStepNum),
                done: true,
              };
              steps.push({
                step: stopStepNum,
                screenshot_before: beforeCleanName,
                screenshot_grid_before: beforeGridName,
                screenshot_after: beforeCleanName,
                observation,
                confusion,
                thought,
                action: normalizedAction,
                receipt: stopReceipt,
                private: { hit: null, network: [], probe: null, error: null },
              });
              currentStep = stopStepNum;
              await finalizeEpisode(normalizedAction.status, normalizedAction.summary);
              sendJson(res, 200, {
                receipt: stopReceipt,
                done: true,
                evaluation,
              });
              setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 150);
              return;
            }

            try {
              if (actionType === 'click' || actionType === 'double_click') {
                const cx = resolveCoord(action.x, vw, 'x');
                const cy = resolveCoord(action.y, vh, 'y');
                if (!cx.ok || !cy.ok) {
                  actionApplied = false;
                  stepErr = `Action '${actionType}': ${!cx.ok ? cx.error : cy.error}`;
                } else {
                  const x = cx.value;
                  const y = cy.value;
                  const requested = (cx.requested !== null || cy.requested !== null)
                    ? { x: cx.requested ?? x, y: cy.requested ?? y }
                    : null;
                  normalizedAction = { type: actionType, x, y, ...(requested ? { requested } : {}) };
                  privateHit = await hitElementDesc(x, y);
                  if (isTouch) {
                    await dispatchClick(cdp, appSessionId, x, y, true);
                    if (actionType === 'double_click') {
                      await sleep(60);
                      await dispatchClick(cdp, appSessionId, x, y, true);
                    }
                  } else {
                    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
                    const clicks = actionType === 'double_click' ? [1, 2] : [1];
                    for (const count of clicks) {
                      await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: count }, appSessionId);
                      await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: count }, appSessionId);
                    }
                  }
                  await sleep(300);
                  await waitNetworkIdle(1200);
                }
              } else if (actionType === 'hover') {
                const cx = resolveCoord(action.x, vw, 'x');
                const cy = resolveCoord(action.y, vh, 'y');
                if (!cx.ok || !cy.ok) {
                  actionApplied = false;
                  stepErr = `Action 'hover': ${!cx.ok ? cx.error : cy.error}`;
                } else {
                  const x = cx.value;
                  const y = cy.value;
                  const requested = (cx.requested !== null || cy.requested !== null)
                    ? { x: cx.requested ?? x, y: cy.requested ?? y }
                    : null;
                  normalizedAction = { type: 'hover', x, y, ...(requested ? { requested } : {}) };
                  privateHit = await hitElementDesc(x, y);
                  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
                  await sleep(300);
                }
              } else if (actionType === 'type') {
                const text = toWellFormedStr(action.text ?? '', 500);
                const clear = action.clear === true;
                if (action.clear !== undefined && typeof action.clear !== 'boolean') {
                  actionApplied = false;
                  stepErr = "Action 'type' field 'clear' must be a boolean";
                } else {
                  normalizedAction = { type: 'type', text, clear };
                  if (clear) {
                    await dispatchKeyChord(cdp, appSessionId, 'Control+a', { commands: ['selectAll'] });
                    await sleep(50);
                    await dispatchKeyChord(cdp, appSessionId, 'Backspace');
                    await sleep(50);
                  }
                  if (text) {
                    await cdp.send('Input.insertText', { text }, appSessionId);
                  }
                  await sleep(180);
                }
              } else if (actionType === 'key') {
                const keyName = String(action.key ?? '');
                normalizedAction = { type: 'key', key: keyName };
                const opts = SELECT_ALL_RE.test(keyName.trim()) ? { commands: ['selectAll'] } : undefined;
                await dispatchKeyChord(cdp, appSessionId, keyName, opts);
                await sleep(220);
                await waitNetworkIdle(800);
              } else if (actionType === 'scroll') {
                const cx = action.x === undefined ? { ok: true, value: Math.round(vw / 2), requested: null } : resolveCoord(action.x, vw, 'x');
                const cy = action.y === undefined ? { ok: true, value: Math.round(vh / 2), requested: null } : resolveCoord(action.y, vh, 'y');
                const rawDy = action.dy === undefined ? 400 : parseFiniteNum(action.dy);
                if (!cx.ok || !cy.ok || rawDy === null) {
                  actionApplied = false;
                  stepErr = `Action 'scroll': ${!cx.ok ? cx.error : !cy.ok ? cy.error : 'requires finite numeric dy'}`;
                } else {
                  const x = cx.value;
                  const y = cy.value;
                  const dy = clamp(Math.round(rawDy), -1200, 1200);
                  const requested = (cx.requested !== null || cy.requested !== null)
                    ? { x: cx.requested ?? x, y: cy.requested ?? y }
                    : null;
                  normalizedAction = { type: 'scroll', x, y, dy, ...(requested ? { requested } : {}) };
                  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
                  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x, y, deltaX: 0, deltaY: dy }, appSessionId);
                  await sleep(280);
                }
              } else if (actionType === 'wait') {
                const rawMs = action.ms === undefined ? 1500 : parseFiniteNum(action.ms);
                if (rawMs === null) {
                  actionApplied = false;
                  stepErr = "Action 'wait' requires finite numeric ms";
                } else {
                  const ms = clamp(Math.round(rawMs), 100, 5000);
                  normalizedAction = { type: 'wait', ms };
                  await sleep(ms);
                  await waitNetworkIdle(800);
                }
              } else {
                actionApplied = false;
                stepErr = `Unsupported action type: ${actionType}`;
              }
            } catch (err) {
              actionApplied = false;
              stepErr = toWellFormedStr(err?.message || err, MAX_ERR_LEN);
            }

            await settleAfterInteraction(cdp, appSessionId);
            const nextStep = currentStep + 1;
            const nextShot = await capturePair(nextStep);
            const diff = pixelDiffStats(prevShot.decoded, nextShot.decoded, 12);
            const screenChanged = diff.changedPixels >= 16 || diff.changedFraction >= 0.0005;
            const changePct = Math.round(diff.changedFraction * 10000) / 100;
            const focusedInput = await isInputFocused();
            const probe = task.step_probe_js ? await runProbe() : null;

            // Commit step state only after capture/diff/probe succeed.
            currentStep = nextStep;
            if (task.step_probe_js) probes.push(probe ?? null);

            const reachedLimit = currentStep >= maxSteps;
            // Strict observation boundary: keep screenshot_grid path OUT of the sanitized receipt.
            const receipt = {
              step: currentStep,
              action_applied: actionApplied,
              screen_changed: screenChanged,
              change_pct: changePct,
              changed_pixels: diff.changedPixels,
              focused_input: focusedInput,
              steps_remaining: Math.max(0, maxSteps - currentStep),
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
              await finalizeEpisode('budget_exhausted', `Reached max_steps (${maxSteps})`);
              sendJson(res, 200, { receipt, done: true, evaluation });
              setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 150);
              return;
            }

            sendJson(res, 200, { receipt, screenshot_grid: nextShot.gridPath, done: false });
            return;
          } finally {
            acting = false;
            if (exitAfterAct) {
              exitAfterAct = false;
              setTimeout(() => { requestShutdown().finally(() => process.exit(1)); }, 50);
            }
          }
        }
        sendJson(res, 404, { error: 'Not found' });
      } catch (err) {
        const known = err?.statusCode;
        console.error('Session HTTP handler error:', err?.stack || err);
        if (known === 413) {
          sendJson(res, 413, { error: 'Request body too large' }, { Connection: 'close' });
          res.once('finish', () => { try { req.destroy(); } catch { /* ignore */ } });
          return;
        }
        if (known === 400 || known === 401 || known === 403 || known === 415) {
          sendJson(res, known, { error: String(err.message) });
          return;
        }
        const status = (browserClosedUnexpectedly || cdp.closed) ? 503 : 500;
        sendJson(res, status, { error: status === 503 ? 'Browser session closed unexpectedly' : 'Session internal error' });
      }
    });

    await new Promise(resolveListen => httpServer.listen(0, '127.0.0.1', resolveListen));
    const addr = httpServer.address();
    expectedHost = `127.0.0.1:${addr.port}`;
    const readyPayload = {
      port: addr.port,
      url: `http://127.0.0.1:${addr.port}`,
      token: sessionToken,
      task_id: task.id,
      goal: task.goal,
      viewport: { width: vw, height: vh },
      ruler_pad: rulerPad,
      step: 0,
      max_steps: maxSteps,
      screenshot_clean: prevShot.cleanPath,
      screenshot_grid: prevShot.gridPath,
    };
    atomicWriteJsonSync(readyFile, readyPayload, { mode: 0o600 });
  } catch (err) {
    process.off('SIGINT', onSignal);
    process.off('SIGTERM', onSignal);
    await requestShutdown();
    throw err;
  }
}

main().catch(err => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
