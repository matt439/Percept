import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import {
  atomicWriteJsonSync,
  CdpClient,
  dispatchKeyChord,
  evalJs,
  findBrowser,
  isSameOrigin,
  launchBrowser,
  settlePaint,
  waitForCondition,
  waitForPageLoad,
} from '../shared/cdp_runtime.mjs';
import { decodePng, pixelDiffStats } from '../stress/png_util.mjs';

const MAX_BODY_BYTES = 2 * 1024 * 1024; // 2 MiB UTF-8 byte cap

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
    ctx.strokeRect(pad - 0.5, pad - 0.5, vw, vh);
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
  if (typeof val === 'boolean' || val === null || val === undefined || val === '') return null;
  const n = Number(val);
  return Number.isFinite(n) ? n : null;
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
        fail('Request body too large', 413);
        try { req.destroy(); } catch { /* ignore */ }
        return;
      }
      chunks.push(buf);
    });
    req.on('end', () => {
      if (rejected) return;
      try {
        const raw = Buffer.concat(chunks).toString('utf8');
        resolveBody(raw ? JSON.parse(raw) : {});
      } catch {
        fail('Invalid JSON request body', 400);
      }
    });
    req.on('error', err => {
      if (!rejected) fail(String(err?.message || err), 400);
    });
  });
}

function sendJson(res, status, obj) {
  const body = JSON.stringify(obj, null, 2) + '\n';
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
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

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const config = JSON.parse(readFileSync(resolve(args.config), 'utf8'));
  const task = config.task;
  const vp = task.viewport || config.viewport || {};
  const vw = vp.width ?? 1280;
  const vh = vp.height ?? 852;
  const isMobile = Boolean(vp.mobile);
  const isTouch = Boolean(vp.touch ?? isMobile);
  const rulerPad = vh >= 1000 ? 36 : 28;
  const maxSteps = config.max_steps ?? task.max_steps ?? 16;
  const outDir = resolve(config.output_dir);
  const readyFile = resolve(config.ready_file);
  const origin = new URL(config.base_url).origin;

  const trackOrigins = new Set([origin]);
  for (const extra of (task.track_origins || config.track_origins || [])) {
    try { trackOrigins.add(new URL(extra).origin); } catch { /* ignore invalid origin */ }
  }
  const apiPrefixes = Array.isArray(task.api_prefixes || config.api_prefixes)
    ? (task.api_prefixes || config.api_prefixes).filter(p => typeof p === 'string' && p.length > 0)
    : ['/api/'];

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

  const browser = await launchBrowser(browserPath, {
    prefix: 'percept-explore-',
    onExit: () => {
      if (!shutdownPromise) {
        browserClosedUnexpectedly = true;
        try { if (httpServer) httpServer.close(); } catch { /* ignore */ }
      }
    },
  });
  const cdp = new CdpClient(browser.wsUrl);
  cdp.onClose(() => {
    if (!shutdownPromise) {
      browserClosedUnexpectedly = true;
      try { if (httpServer) httpServer.close(); } catch { /* ignore */ }
    }
  });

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
      cdp.close();
      await browser.close(cdp);
    })();
    return shutdownPromise;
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
    const inflightIds = new Set();
    let stepNetwork = [];
    const pageErrors = [];

    cdp.on('Runtime.exceptionThrown', params => {
      const desc = params.exceptionDetails?.exception?.description || params.exceptionDetails?.text || 'Uncaught exception';
      pageErrors.push(String(desc).slice(0, 300));
    }, appSessionId);
    cdp.on('Network.requestWillBeSent', params => {
      const url = params.request?.url || '';
      if (!isTrackedOrigin(url)) return;
      let path = '';
      let parsedOrigin = '';
      try {
        const parsed = new URL(url);
        parsedOrigin = parsed.origin;
        path = parsed.pathname + parsed.search;
      } catch {
        return;
      }
      const reqId = params.requestId;
      // On redirects Chromium re-emits requestWillBeSent with the same requestId;
      // only add once to inflightIds so inflight never leaks above zero.
      if (!params.redirectResponse) {
        inflightIds.add(reqId);
      } else if (!inflightIds.has(reqId)) {
        inflightIds.add(reqId);
      }
      reqMeta.set(reqId, {
        method: params.request?.method || 'GET',
        path,
        origin: parsedOrigin,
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
      if (meta && isApiPath(meta.path)) {
        const entry = {
          method: meta.method,
          path: meta.path,
          status: 0,
          error: String(params.errorText || 'loadingFailed').slice(0, 200),
        };
        stepNetwork.push(entry);
        allNetwork.push(entry);
      }
    }, appSessionId);
    cdp.on('Network.responseReceived', params => {
      const meta = reqMeta.get(params.requestId);
      if (!meta) return;
      const status = params.response?.status || 0;
      if (isApiPath(meta.path) || status >= 400) {
        const entry = { method: meta.method, path: meta.path, status };
        stepNetwork.push(entry);
        allNetwork.push(entry);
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
      const ok = await waitForCondition(cdp, appSessionId, task.ready, task.ready_timeout_ms ?? 15000);
      if (!ok) throw new Error(`task.ready timed out: ${task.ready}`);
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
        return { error: String(err?.message || err) };
      }
    };

    const isInputFocused = async () => {
      try {
        return Boolean(await evalJs(cdp, appSessionId, `(() => {
          let el = document.activeElement;
          while (el && el.shadowRoot && el.shadowRoot.activeElement) {
            el = el.shadowRoot.activeElement;
          }
          if (!el) return false;
          if (el.readOnly) return false;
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
    const initialCleanName = prevShot.cleanName;
    const initialGridName = prevShot.gridName;
    const probes = [];
    const initProbe = await runProbe();
    if (initProbe != null) probes.push(initProbe);
    const steps = [];
    // Clear setup-phase network calls from the agent's action log, but preserve pageErrors from initial load.
    allNetwork.length = 0;
    stepNetwork = [];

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
          const rawEval = await evalJs(cdp, appSessionId, task.evaluate_js, true);
          evaluation = validateEvaluationShape(rawEval);
        } catch (err) {
          evaluation = {
            verified: false,
            checks: {},
            error: String(err?.message || err).slice(0, 500),
          };
        } finally {
          await evalJs(cdp, appSessionId, 'delete window.__perceptPrivate;', false).catch(() => {});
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
        evaluation,
        page_errors: pageErrors,
        steps,
      };
      atomicWriteJsonSync(join(outDir, 'trace.json'), trace);
      return trace;
    };

    httpServer = createServer(async (req, res) => {
      try {
        const reqUrl = new URL(req.url || '/', 'http://127.0.0.1');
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
          sendJson(res, 200, { ok: true });
          setTimeout(() => { requestShutdown().finally(() => process.exit(0)); }, 100);
          return;
        }
        if (req.method === 'POST' && reqUrl.pathname === '/act') {
          if (browserClosedUnexpectedly || cdp.closed) {
            sendJson(res, 503, { error: 'Browser session closed unexpectedly' });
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
                const rawX = parseFiniteNum(action.x);
                const rawY = parseFiniteNum(action.y);
                if (rawX === null || rawY === null) {
                  actionApplied = false;
                  stepErr = `Action '${actionType}' requires finite numeric x and y`;
                } else {
                  const rx = Math.round(rawX);
                  const ry = Math.round(rawY);
                  const x = clamp(rx, 0, vw - 1);
                  const y = clamp(ry, 0, vh - 1);
                  normalizedAction = { type: actionType, x, y, ...(x !== rx || y !== ry ? { requested: { x: rx, y: ry } } : {}) };
                  privateHit = await hitElementDesc(x, y);
                  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
                  const clicks = actionType === 'double_click' ? [1, 2] : [1];
                  for (const count of clicks) {
                    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: count }, appSessionId);
                    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: count }, appSessionId);
                  }
                  await sleep(300);
                  await waitNetworkIdle(1200);
                }
              } else if (actionType === 'hover') {
                const rawX = parseFiniteNum(action.x);
                const rawY = parseFiniteNum(action.y);
                if (rawX === null || rawY === null) {
                  actionApplied = false;
                  stepErr = "Action 'hover' requires finite numeric x and y";
                } else {
                  const rx = Math.round(rawX);
                  const ry = Math.round(rawY);
                  const x = clamp(rx, 0, vw - 1);
                  const y = clamp(ry, 0, vh - 1);
                  normalizedAction = { type: 'hover', x, y, ...(x !== rx || y !== ry ? { requested: { x: rx, y: ry } } : {}) };
                  privateHit = await hitElementDesc(x, y);
                  await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', clickCount: 0 }, appSessionId);
                  await sleep(300);
                }
              } else if (actionType === 'type') {
                const text = String(action.text ?? '').slice(0, 500);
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
                const keyName = String(action.key || '');
                normalizedAction = { type: 'key', key: keyName };
                await dispatchKeyChord(cdp, appSessionId, keyName);
                await sleep(220);
                await waitNetworkIdle(800);
              } else if (actionType === 'scroll') {
                const rawX = action.x === undefined ? vw / 2 : parseFiniteNum(action.x);
                const rawY = action.y === undefined ? vh / 2 : parseFiniteNum(action.y);
                const rawDy = action.dy === undefined ? 400 : parseFiniteNum(action.dy);
                if (rawX === null || rawY === null || rawDy === null) {
                  actionApplied = false;
                  stepErr = "Action 'scroll' requires finite numeric x, y, and dy";
                } else {
                  const rx = Math.round(rawX);
                  const ry = Math.round(rawY);
                  const x = clamp(rx, 0, vw - 1);
                  const y = clamp(ry, 0, vh - 1);
                  const dy = clamp(Math.round(rawDy), -1200, 1200);
                  normalizedAction = { type: 'scroll', x, y, dy, ...(x !== rx || y !== ry ? { requested: { x: rx, y: ry } } : {}) };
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
              stepErr = String(err?.message || err).slice(0, 300);
            }

            await settlePaint(cdp, appSessionId);
            const nextStep = currentStep + 1;
            const nextShot = await capturePair(nextStep);
            const diff = pixelDiffStats(prevShot.decoded, nextShot.decoded, 12);
            const screenChanged = diff.changedPixels >= 16 || diff.changedFraction >= 0.0005;
            const changePct = Math.round(diff.changedFraction * 10000) / 100;
            const focusedInput = await isInputFocused();
            const probe = await runProbe();

            // Commit step state only after capture/diff/probe succeed.
            currentStep = nextStep;
            if (probe != null) probes.push(probe);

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
          }
        }
        sendJson(res, 404, { error: 'Not found' });
      } catch (err) {
        const status = err?.statusCode === 413 ? 413 : 400;
        console.error('Session HTTP handler error:', err?.stack || err);
        const safeMsg = status === 413 ? 'Request body too large' : (err?.statusCode === 400 ? String(err.message) : 'Session request failed');
        sendJson(res, status, { error: safeMsg });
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
      ruler_pad: rulerPad,
      step: 0,
      max_steps: maxSteps,
      screenshot_clean: prevShot.cleanPath,
      screenshot_grid: prevShot.gridPath,
    };
    atomicWriteJsonSync(readyFile, readyPayload);

    process.once('SIGTERM', () => { requestShutdown().finally(() => process.exit(0)); });
    process.once('SIGINT', () => { requestShutdown().finally(() => process.exit(0)); });
  } catch (err) {
    await requestShutdown();
    throw err;
  }
}

main().catch(err => {
  console.error(err?.stack || String(err));
  process.exit(1);
});
