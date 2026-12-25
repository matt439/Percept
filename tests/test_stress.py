"""Tests for the deterministic UI stress gate (percept.stress) and shared helpers."""

from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

from percept.shared.process import (
    REPO_ROOT,
    find_node_exe,
    managed_server,
    serve_static,
    validate_stress_spec,
)
from percept.stress.report import render_html
from percept.stress.runner import (
    apply_non_scaling_text_checks,
    diff_reports,
    main as stress_main,
    run_spec,
)

PNG_UTIL = REPO_ROOT / "percept" / "stress" / "png_util.mjs"

BROKEN_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Broken Stress Fixture</title>
<style>
  body { margin: 0; font-family: sans-serif; font-size: 14px; background: #ffffff; color: #111111; }
  p, span, button, h1 { font-size: 14px; }
  .wide { width: 2000px; height: 24px; background: #eee; }
  .clipped { width: 70px; height: 22px; overflow: hidden; white-space: nowrap; background: #ddd; }
  .ellipsis { width: 80px; height: 22px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; background: #f3f4f6; }
  .overlap-wrap { position: relative; height: 48px; margin-top: 8px; }
  .overlap-a, .overlap-b { position: absolute; top: 4px; width: 100px; height: 32px; }
  .overlap-a { left: 10px; }
  .overlap-b { left: 60px; }
  .low-contrast {
    margin-top: 10px;
    padding: 8px 16px;
    border: 0;
    border-radius: 12px;
    background: #999999;
    color: #777777;
  }
  .tiny-btn { width: 20px; height: 20px; padding: 0; font-size: 10px; margin-top: 8px; }
  .no-focus { margin-top: 8px; padding: 8px 14px; border: 1px solid #333; background: #fff; color: #111; }
  .no-focus:focus, .no-focus:focus-visible { outline: none; box-shadow: none; }
  dialog::backdrop { background: rgba(0, 0, 0, 0.4); }
</style>
</head>
<body>
  <h1>Broken Fixture</h1>
  <div class="wide">Very wide horizontal overflow element</div>
  <div class="clipped">This text is definitely clipped horizontally</div>
  <div class="ellipsis">This label gets truncated with ellipsis</div>
  <p>Fixed pixel paragraph one for font scaling check.</p>
  <p>Fixed pixel paragraph two for font scaling check.</p>
  <p>Fixed pixel paragraph three for font scaling check.</p>
  <div class="overlap-wrap">
    <button class="overlap-a" type="button">Alpha</button>
    <button class="overlap-b" type="button">Beta</button>
  </div>
  <button class="low-contrast" type="button">Dim Rounded Action</button>
  <br>
  <button class="tiny-btn" type="button">X</button>
  <br>
  <button class="no-focus" id="nofocus" type="button">No Focus Ring</button>
  <button id="opener" type="button">Open Dialog</button>
  <dialog id="bad-dlg" aria-label="Bad Dialog">
    <p>Press Escape to lose focus</p>
    <button id="dlg-close" type="button">Close</button>
  </dialog>
  <script>
    const dlg = document.getElementById('bad-dlg');
    const opener = document.getElementById('opener');
    opener.addEventListener('click', () => dlg.showModal());
    document.getElementById('dlg-close').addEventListener('click', () => dlg.close());
    dlg.addEventListener('cancel', (e) => {
      e.preventDefault();
      dlg.close();
      opener.blur();
      document.body.focus();
    });
  </script>
</body>
</html>
"""

CLEAN_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Clean Stress Fixture</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 1rem; font-family: sans-serif; font-size: 1rem; line-height: 1.5; background: #ffffff; color: #111111; }
  h1 { font-size: 1.5rem; margin: 0 0 0.75rem; }
  p { font-size: 1rem; margin: 0 0 0.75rem; max-width: 60ch; }
  .row { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; }
  button {
    font-size: 1rem;
    min-height: 44px;
    min-width: 44px;
    padding: 0.5rem 1rem;
    border-radius: 0.5rem;
    border: 2px solid #1d4ed8;
    background: #1d4ed8;
    color: #ffffff;
    cursor: pointer;
  }
  button:focus-visible { outline: 3px solid #f59e0b; outline-offset: 2px; }
  dialog { border: 2px solid #111; border-radius: 0.5rem; padding: 1rem; max-width: 90vw; }
</style>
</head>
<body>
  <h1>Clean Fixture</h1>
  <p>Accessible paragraph one that scales smoothly with root font size.</p>
  <p>Accessible paragraph two with strong contrast and comfortable spacing.</p>
  <p>Accessible paragraph three inside a responsive container.</p>
  <div class="row">
    <button id="alpha" type="button">Alpha</button>
    <button id="opener" type="button">Open Dialog</button>
  </div>
  <dialog id="good-dlg" aria-label="Good Dialog">
    <p>Press Escape to return focus cleanly.</p>
    <button id="dlg-close" type="button">Close</button>
  </dialog>
  <script>
    const dlg = document.getElementById('good-dlg');
    const opener = document.getElementById('opener');
    opener.addEventListener('click', () => dlg.showModal());
    document.getElementById('dlg-close').addEventListener('click', () => { dlg.close(); opener.focus(); });
    dlg.addEventListener('close', () => opener.focus());
  </script>
</body>
</html>
"""

CONTRAST_EDGE_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contrast Edge Cases</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; padding: 16px; font-family: sans-serif; background: #ffffff; color: #111111; }
  /* 16px bold on ~3.5:1 gray should FAIL WCAG AA (must be 4.5:1, not 3.0:1!) */
  .bold16 { font-size: 16px; font-weight: 700; color: #868686; background: #ffffff; margin: 8px 0; }
  /* 20px regular on ~3.5:1 gray should FAIL WCAG AA (must be 4.5:1, not 3.0:1!) */
  .reg20 { font-size: 20px; font-weight: 400; color: #868686; background: #ffffff; margin: 8px 0; }
  /* Modern oklch() low-contrast text must be detected, not silently dropped! */
  .oklch-low { font-size: 16px; color: oklch(0.75 0.01 250); background: #ffffff; margin: 8px 0; }
  /* color: transparent must NOT cause a bogus 1:1 low_contrast fail */
  .transparent-txt { font-size: 16px; color: transparent; background: #ffffff; margin: 8px 0; }
  /* Multi-line -webkit-line-clamp must emit truncated_label warn, not clipped_text fail */
  .clamped {
    width: 160px;
    font-size: 14px;
    line-height: 1.4;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
</style>
</head>
<body>
  <h2 class="bold16">Bold Sixteen Fail</h2>
  <h2 class="reg20">Regular Twenty Fail</h2>
  <h2 class="oklch-low">Oklch Low Contrast</h2>
  <p class="transparent-txt">Hidden Transparent Copy</p>
  <p class="clamped">This is a deliberately long paragraph that wraps over more than two lines and uses line clamping.</p>
</body>
</html>
"""

STICKY_AND_SCROLL_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sticky Bars and Scroll Focus</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: sans-serif; font-size: 16px; background: #111; color: #f5f5f5; padding-bottom: 160px; }
  .spacer { height: 700px; padding: 16px; }
  #more-options { min-width: 160px; min-height: 44px; padding: 10px 18px; font-size: 16px; background: #2563eb; color: #fff; border: 0; border-radius: 8px; }
  #more-options:focus-visible { outline: 3px solid #facc15; outline-offset: 2px; }
  #more-sheet { display: none; position: fixed; inset: 20px; background: #222; color: #fff; padding: 16px; z-index: 50; }
  #more-sheet.open { display: block; }
  .phone-actions { position: fixed; left: 0; right: 0; bottom: 52px; height: 64px; background: #1f2937; z-index: 10; display: flex; align-items: center; justify-content: center; }
  .phone-tabs { position: fixed; left: 0; right: 0; bottom: 0; height: 52px; background: #0f172a; z-index: 10; display: flex; align-items: center; justify-content: center; }
  .sticky-scroll-btn { margin-top: 24px; min-height: 44px; padding: 8px 14px; font-size: 16px; }
  .sticky-scroll-btn:focus-visible { outline: 3px solid #22c55e; outline-offset: 2px; }
</style>
</head>
<body>
  <div class="spacer">Top content</div>
  <div style="padding: 16px;">
    <button id="more-options" type="button">More Options</button>
    <button id="scrolled-focus-btn" class="sticky-scroll-btn" type="button">Scrolled Focus</button>
  </div>
  <div class="spacer">Bottom content</div>
  <div id="more-sheet">Sheet Open</div>
  <div class="phone-actions">Actions Bar</div>
  <div class="phone-tabs">Tabs Bar</div>
  <script>
    document.getElementById('more-options').addEventListener('click', () => {
      document.getElementById('more-sheet').classList.add('open');
    });
  </script>
</body>
</html>
"""

EXTRA_DETECTORS_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Extra Detectors</title>
<style>
  body { margin: 0; font-family: sans-serif; font-size: 14px; background: #fff; color: #111; }
  #blocker { position: fixed; left: 20px; top: 20px; width: 160px; height: 60px; background: rgba(0,0,0,0.7); z-index: 20; }
  #covered-btn { position: fixed; left: 30px; top: 30px; width: 120px; height: 40px; z-index: 1; }
  #below-fold { margin-top: 1600px; min-height: 44px; padding: 8px 16px; }
  #noop-btn { position: fixed; left: 220px; top: 20px; min-height: 44px; padding: 8px 16px; }
  #offscreen-btn { position: absolute; left: 1400px; top: 20px; min-height: 44px; width: 120px; }
  #unreach-btn { position: fixed; left: 20px; top: 120px; min-height: 44px; padding: 8px 16px; }
</style>
</head>
<body>
  <button id="covered-btn" type="button">Covered</button>
  <div id="blocker"></div>
  <button id="noop-btn" type="button">Noop</button>
  <button id="offscreen-btn" type="button">Offscreen</button>
  <div id="unreach-btn" role="button" tabindex="-1">Unreachable</div>
  <button id="below-fold" type="button">Below Fold</button>
  <script>
    setTimeout(() => { throw new Error('Intentional test exception'); }, 10);
  </script>
</body>
</html>
"""


class PngUtilTests(unittest.TestCase):
    def test_decode_contrast_and_diff(self):
        node = find_node_exe(min_major=22)
        script = f"""
import assert from 'node:assert/strict';
import {{ deflateSync }} from 'node:zlib';
import {{ decodePng, wcagContrast, sampleBackgroundContrast, pixelDiffStats }} from {json.dumps(PNG_UTIL.as_uri())};

function crc32(buf) {{
  let c = 0xffffffff;
  for (const byte of buf) {{
    c ^= byte;
    for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
  }}
  return (c ^ 0xffffffff) >>> 0;
}}
function chunk(type, data) {{
  const t = Buffer.from(type, 'ascii');
  const len = Buffer.alloc(4); len.writeUInt32BE(data.length, 0);
  const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
  return Buffer.concat([len, t, data, crc]);
}}
function makePng(w, h, colorType, pixelFn, filterType, splitIdat = false) {{
  const ch = colorType === 6 ? 4 : 3;
  const stride = w * ch;
  const raw = Buffer.alloc(h * (1 + stride));
  const cur = new Uint8Array(stride);
  let prev = new Uint8Array(stride);
  for (let y = 0; y < h; y++) {{
    for (let x = 0; x < w; x++) {{
      const px = pixelFn(x, y);
      for (let c = 0; c < ch; c++) cur[x * ch + c] = px[c];
    }}
    raw[y * (1 + stride)] = filterType;
    for (let i = 0; i < stride; i++) {{
      const left = i >= ch ? cur[i - ch] : 0;
      const up = y > 0 ? prev[i] : 0;
      const ul = y > 0 && i >= ch ? prev[i - ch] : 0;
      let f = 0;
      if (filterType === 1) f = left;
      else if (filterType === 2) f = up;
      else if (filterType === 3) f = (left + up) >> 1;
      else if (filterType === 4) {{
        const p = left + up - ul;
        const pa = Math.abs(p - left), pb = Math.abs(p - up), pc = Math.abs(p - ul);
        f = (pa <= pb && pa <= pc) ? left : (pb <= pc ? up : ul);
      }}
      raw[y * (1 + stride) + 1 + i] = (cur[i] - f) & 0xff;
    }}
    prev = new Uint8Array(cur);
  }}
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8; ihdr[9] = colorType; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
  const compressed = deflateSync(raw);
  const idats = splitIdat
    ? [chunk('IDAT', compressed.subarray(0, 7)), chunk('IDAT', compressed.subarray(7))]
    : [chunk('IDAT', compressed)];
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    ...idats,
    chunk('IEND', Buffer.alloc(0)),
  ]);
}}

// Full-buffer check across RGB/RGBA, all 5 filters, and multi-IDAT
for (const ct of [2, 6]) {{
  for (const ft of [0, 1, 2, 3, 4]) {{
    const buf = makePng(12, 10, ct, (x, y) => [x * 20, y * 25, (x + y) * 10, ct === 6 ? 128 : 255], ft, ft === 4);
    const png = decodePng(buf);
    assert.equal(png.width, 12);
    assert.equal(png.height, 10);
    for (let y = 0; y < 10; y++) {{
      for (let x = 0; x < 12; x++) {{
        const idx = (y * 12 + x) * 4;
        assert.deepEqual([...png.data.subarray(idx, idx + 4)], [x * 20, y * 25, (x + y) * 10, ct === 6 ? 128 : 255]);
      }}
    }}
  }}
}}

// Error paths: signature, missing IEND, bad CRC, bad IHDR length, duplicate IHDR, missing IDAT, extra inflated bytes
assert.throws(() => decodePng(Buffer.from('not a png')), /signature/i);
const valid = makePng(4, 4, 6, () => [10, 20, 30, 255], 0);
assert.throws(() => decodePng(valid.subarray(0, valid.length - 12)), /IEND/i);
const badCrc = Buffer.from(valid);
badCrc[badCrc.length - 1] ^= 0xff;
assert.throws(() => decodePng(badCrc), /CRC/i);
assert.throws(() => decodePng(Buffer.concat([
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
  chunk('IHDR', Buffer.alloc(4)),
  chunk('IEND', Buffer.alloc(0)),
])), /IHDR length/i);
const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(2, 0); ihdr.writeUInt32BE(2, 4); ihdr[8] = 8; ihdr[9] = 6;
assert.throws(() => decodePng(Buffer.concat([
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
  chunk('IHDR', ihdr),
  chunk('IDAT', deflateSync(Buffer.alloc(2 * (1 + 8) + 3))),
  chunk('IEND', Buffer.alloc(0)),
])), /longer|inflate/i);

// WCAG contrast exact math
assert(Math.abs(wcagContrast([0, 0, 0], [255, 255, 255]) - 21) < 0.01);
assert(Math.abs(wcagContrast([119, 119, 119], [153, 153, 153]) - 1.56) < 0.05);

// PNG-4: low-contrast bg (#707070) close to fg (#666666) must NOT be discarded by 4 white outlier pixels
const lowBgPng = decodePng(makePng(40, 30, 6, (x, y) => {{
  if (y === 8 && (x === 10 || x === 11 || x === 12 || x === 13)) return [255, 255, 255, 255];
  return [112, 112, 112, 255];
}}, 0));
const lowBgSample = sampleBackgroundContrast(lowBgPng, {{ x: 12, y: 12, width: 16, height: 6 }}, 1, [102, 102, 102, 1]);
assert.deepEqual(lowBgSample.bgRgb, [112, 112, 112]);
assert(lowBgSample.contrast < 1.3, `Expected ~1.16:1, got ${{lowBgSample.contrast}}`);

// PNG-5: large box flush at (0,0) must still sample bottom & right edges
const bigPng = decodePng(makePng(320, 200, 6, () => [200, 200, 200, 255], 0));
const bigSample = sampleBackgroundContrast(bigPng, {{ x: 0, y: 0, width: 300, height: 160 }}, 1, [0, 0, 0, 1]);
assert(bigSample && bigSample.samples >= 20);
assert.deepEqual(bigSample.bgRgb, [200, 200, 200]);

// PNG-8: split-color seam must pick an actual pixel, not a synthesized olive midpoint
const seamPng = decodePng(makePng(40, 30, 6, (x) => x < 20 ? [255, 220, 0, 255] : [0, 40, 120, 255], 0));
const seamSample = sampleBackgroundContrast(seamPng, {{ x: 10, y: 10, width: 20, height: 10 }}, {{ scaleX: 1, scaleY: 1 }}, [255, 255, 255, 1]);
assert(
  (seamSample.bgRgb[0] === 255 && seamSample.bgRgb[1] === 220 && seamSample.bgRgb[2] === 0)
  || (seamSample.bgRgb[0] === 0 && seamSample.bgRgb[1] === 40 && seamSample.bgRgb[2] === 120),
  `Synthesized non-existent bgRgb: ${{seamSample.bgRgb}}`,
);

// Non-finite rect returns null
assert.equal(sampleBackgroundContrast(bigPng, {{ x: NaN, y: 0, width: 10, height: 10 }}, 1, [0, 0, 0, 1]), null);

// Alpha-aware diff & dimension mismatch
const aPng = decodePng(makePng(4, 4, 6, () => [100, 100, 100, 255], 0));
const bPng = decodePng(makePng(4, 4, 6, () => [100, 100, 100, 100], 0));
const alphaDiff = pixelDiffStats(aPng, bPng, 15);
assert.equal(alphaDiff.changedFraction, 1);
assert.equal(alphaDiff.maxChannelDelta, 155);
assert.equal(pixelDiffStats(aPng, bigPng).dimensionMismatch, true);

console.log('OK');
"""
        proc = subprocess.run(
            [node, "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)


class RunnerAndReportTests(unittest.TestCase):
    def test_non_scaling_text_and_diff(self):
        cells = [
            {
                "scenario_id": "s1",
                "profile_id": "desktop-1280",
                "viewport": {"width": 1280, "height": 800, "zoom": 1, "root_font_scale": 100, "mobile": False},
                "status": "pass",
                "findings": [],
                "font_samples": {"p1": 14, "p2": 14, "p3": 14},
            },
            {
                "scenario_id": "s1",
                "profile_id": "desktop-text-200",
                "viewport": {"width": 1280, "height": 800, "zoom": 1, "root_font_scale": 200, "mobile": False},
                "status": "pass",
                "findings": [],
                "font_samples": {"p1": 14, "p2": 14, "p3": 28},
            },
            {
                "scenario_id": "s1",
                "profile_id": "mobile-text-200",
                "viewport": {"width": 393, "height": 800, "zoom": 1, "root_font_scale": 200, "mobile": True},
                "status": "pass",
                "findings": [],
                "font_samples": {"p1": 14, "p2": 14, "p3": 14},
            },
        ]
        apply_non_scaling_text_checks(cells, severity="fail")
        self.assertEqual(cells[1]["status"], "fail")
        self.assertEqual(cells[1]["findings"][0]["kind"], "non_scaling_text")
        self.assertIn("no matching baseline", cells[2].get("non_scaling_skipped_reason", ""))

        # Multiset duplicate handling, added/removed cells, and crashed cells not marked fixed
        base = {"cells": [
            {"scenario_id": "s1", "profile_id": "p", "status": "fail", "findings": [
                {"kind": "old_bug", "severity": "fail", "element": "#a"},
                {"kind": "same_bug", "severity": "fail", "element": "#b"},
                {"kind": "page_error", "severity": "fail", "element": "page", "message": "Err 1"},
            ]},
            {"scenario_id": "s-crash", "profile_id": "p", "status": "fail", "findings": [
                {"kind": "clipped_text", "severity": "fail", "element": "#x"},
            ]},
            {"scenario_id": "s-removed", "profile_id": "p", "status": "pass", "findings": []},
        ]}
        cur = {"cells": [
            {"scenario_id": "s1", "profile_id": "p", "status": "fail", "findings": [
                {"kind": "new_bug", "severity": "fail", "element": "#c"},
                {"kind": "same_bug", "severity": "fail", "element": "#b"},
                {"kind": "page_error", "severity": "fail", "element": "page", "message": "Err 1"},
                {"kind": "page_error", "severity": "fail", "element": "page", "message": "Err 2"},
                {"kind": "minor", "severity": "warn", "element": "#d"},
            ]},
            {"scenario_id": "s-crash", "profile_id": "p", "status": "error", "error": "boom", "findings": [
                {"kind": "setup_error", "severity": "fail", "element": "driver", "message": "boom"},
            ]},
            {"scenario_id": "s-added", "profile_id": "p", "status": "fail", "findings": [
                {"kind": "small_targets", "severity": "fail", "element": "#t"},
            ]},
        ]}
        diff = diff_reports(base, cur)
        self.assertEqual(diff["counts"]["fixed"], 1)  # only #a, NOT #x from s-crash!
        self.assertEqual(diff["counts"]["regressions"], 4)  # #c, Err 2, setup_error, #t
        self.assertEqual(diff["counts"]["new_warnings"], 1)
        self.assertEqual(diff["counts"]["unchanged_fails"], 2)  # #b, Err 1
        self.assertEqual(diff["counts"]["added_cells"], 1)
        self.assertEqual(diff["counts"]["removed_cells"], 1)
        self.assertEqual(diff["counts"]["errored_cells"], 1)

    def test_spec_validation_and_static_server_security(self):
        with self.assertRaises(ValueError):
            validate_stress_spec({"profiles": [], "scenarios": []})
        with self.assertRaises(ValueError):
            validate_stress_spec({
                "profiles": [{"id": "../bad", "width": 100, "height": 100}],
                "scenarios": [{"id": "s1"}],
            })
        with self.assertRaises(ValueError):
            validate_stress_spec({
                "profiles": [{"id": "p1", "width": 100, "height": 100}],
                "scenarios": [{"id": "s1", "devices": ["tablet"]}],
            })

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "site"
            root.mkdir()
            (root / "ok.js").write_text("export const x = 1;", encoding="utf-8")
            with serve_static(root) as url:
                with urllib.request.urlopen(f"{url}/ok.js", timeout=5) as resp:
                    self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{url}/", timeout=5)
                try:
                    self.assertEqual(ctx.exception.code, 403)
                finally:
                    ctx.exception.close()

    def test_managed_server_lifecycle_and_diff_screenshot_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srv_script = root / "fake_srv.py"
            srv_script.write_text(
                "import argparse, json, pathlib, time\n"
                "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--ready-file', required=True)\n"
                "p.add_argument('--stop-file', required=True)\n"
                "a = p.parse_args()\n"
                "pathlib.Path(a.ready_file).write_text(json.dumps({'url': 'http://127.0.0.1:0'}))\n"
                "stop = pathlib.Path(a.stop_file)\n"
                "while not stop.exists(): time.sleep(0.05)\n",
                encoding="utf-8",
            )
            with managed_server({"command": [sys.executable, str(srv_script), "--ready-file", "{ready_file}", "--stop-file", "{stop_file}"], "ready_timeout_s": 10}) as url:
                self.assertTrue(url.startswith("http://127.0.0.1:"))

            # Test stress diff CLI copies screenshots into out_dir/screenshots
            base_dir = root / "base"
            cur_dir = root / "cur"
            diff_dir = root / "diff"
            (cur_dir / "screenshots").mkdir(parents=True)
            base_dir.mkdir(parents=True)
            (cur_dir / "screenshots" / "s__p.png").write_bytes(b"fake-png")
            base_rep = {"title": "Base", "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}], "cells": [
                {"scenario_id": "s", "profile_id": "p", "status": "pass", "findings": [], "viewport": {"width": 100, "height": 100, "dpr": 1}}
            ]}
            cur_rep = {"title": "Cur", "profiles": [{"id": "p", "width": 100, "height": 100}], "scenarios": [{"id": "s"}], "cells": [
                {"scenario_id": "s", "profile_id": "p", "status": "fail", "screenshot": "screenshots/s__p.png", "findings": [
                    {"kind": "clipped_text", "severity": "fail", "element": "div", "message": "Clip"}
                ], "viewport": {"width": 100, "height": 100, "dpr": 1}}
            ]}
            (base_dir / "report.json").write_text(json.dumps(base_rep), encoding="utf-8")
            (cur_dir / "report.json").write_text(json.dumps(cur_rep), encoding="utf-8")
            rc = stress_main(["diff", str(base_dir / "report.json"), str(cur_dir / "report.json"), "--output", str(diff_dir)])
            self.assertEqual(rc, 1)
            self.assertTrue((diff_dir / "screenshots" / "s__p.png").exists())
            self.assertTrue((diff_dir / "index.html").exists())

    def test_render_html_escaping_and_empty_safety(self):
        report = {
            "title": None,
            "app": "demo",
            "browser_version": "Chrome/1",
            "timestamp": "2026-12-19T00:00:00Z",
            "profiles": [{"id": "d", "label": "Desktop", "width": 1280, "height": 800}],
            "scenarios": [{"id": "s", "title": "Home"}],
            "summary": {"cells": {"total": 1, "pass": 0, "warn": 0, "fail": 1, "error": 0}, "findings_by_kind": {"clipped_text": 1}},
            "diff": {"counts": {"regressions": 1, "fixed": 0, "new_warnings": 0, "unchanged_fails": 0}, "regressions": []},
            "cells": [{
                "scenario_id": "s", "scenario_title": "Home", "profile_id": "d", "profile_label": "Desktop",
                "viewport": {"width": 1280, "height": 800, "dpr": 1}, "status": "fail", "duration_ms": 100,
                "scope": "body", "controls_count": 2, "overflow_px": 0, "screenshot": "screenshots/s__d.png",
                "font_samples": {"#unused": 14},
                "findings": [{
                    "kind": "clipped_text", "severity": "fail", "element": "div.c",
                    "message": "<!-- <script>alert(1)</script> -->",
                    "value": math.nan,
                    "box": {"x": 10, "y": 20, "width": 50, "height": 20},
                }],
            }],
        }
        html_out = render_html(report)
        self.assertIn("<!doctype html>", html_out)
        self.assertIn("UI Stress Gate", html_out)
        self.assertNotIn("<!-- <script>alert(1)</script>", html_out)
        self.assertIn("\\u003cscript\\u003e", html_out)
        self.assertNotIn('"#unused"', html_out)
        self.assertNotIn("NaN", html_out.split('<script id="report-data"')[1].split("</script>")[0])
        self.assertIn("Baseline Diff:", html_out)
        # Empty report must render cleanly
        empty_html = render_html({})
        self.assertIn("<!doctype html>", empty_html)


class EndToEndBrowserStressTests(unittest.TestCase):
    def test_planted_broken_and_clean_fixtures(self):
        with tempfile.TemporaryDirectory(prefix="percept-stress-e2e-") as tmp:
            root = Path(tmp)
            site = root / "site"
            site.mkdir()
            (site / "broken.html").write_text(BROKEN_HTML, encoding="utf-8")
            (site / "clean.html").write_text(CLEAN_HTML, encoding="utf-8")
            (site / "contrast.html").write_text(CONTRAST_EDGE_HTML, encoding="utf-8")
            (site / "sticky.html").write_text(STICKY_AND_SCROLL_HTML, encoding="utf-8")
            (site / "extra.html").write_text(EXTRA_DETECTORS_HTML, encoding="utf-8")

            profiles = [
                {"id": "desktop-1280", "label": "Desktop 1280", "width": 1280, "height": 852, "zoom": 1, "root_font_scale": 100},
                {"id": "desktop-zoom-200", "label": "Desktop 200% Zoom", "width": 1280, "height": 852, "zoom": 2.0, "root_font_scale": 100},
                {"id": "desktop-text-200", "label": "Desktop 200% Text", "width": 1280, "height": 852, "zoom": 1, "root_font_scale": 200},
                {"id": "phone-393", "label": "Phone 393", "width": 393, "height": 852, "dpr": 2, "mobile": True, "touch": True},
            ]

            broken_spec = {
                "title": "Broken",
                "app": "fixture",
                "profiles": profiles,
                "scenarios": [{
                    "id": "broken-page",
                    "title": "Broken Page",
                    "url": "/broken.html",
                    "keyboard": {
                        "target": "#nofocus",
                        "close_key": "Escape",
                        "open_action_selector": "#opener",
                        "opened_verify": "js:document.getElementById('bad-dlg')?.open === true",
                        "closed_verify": "js:!document.getElementById('bad-dlg')?.open",
                        "return_focus_to": "#opener",
                    },
                }],
            }
            broken_report = run_spec(broken_spec, output_dir=root / "out-broken", static_dir=site, screenshots="fail")
            broken_kinds = {f["kind"] for c in broken_report["cells"] for f in c["findings"]}
            expected = {
                "horizontal_overflow",
                "clipped_text",
                "truncated_label",
                "control_overlap",
                "low_contrast",
                "small_targets",
                "small_text",
                "non_scaling_text",
                "missing_visible_focus",
                "focus_not_restored",
            }
            self.assertTrue(expected.issubset(broken_kinds), f"Missing detectors: {expected - broken_kinds}; got {broken_kinds}")
            for c in broken_report["cells"]:
                if c["screenshot"]:
                    self.assertTrue((root / "out-broken" / c["screenshot"]).exists())

            clean_spec = {
                "title": "Clean",
                "app": "fixture",
                "profiles": profiles,
                "scenarios": [{
                    "id": "clean-page",
                    "title": "Clean Page",
                    "url": "/clean.html",
                    "action": {
                        "selector": "#opener",
                        "verify": "js:document.getElementById('good-dlg')?.open === true",
                    },
                    "keyboard": {
                        "target": "#dlg-close",
                        "close_key": "Escape",
                        "closed_verify": "js:!document.getElementById('good-dlg')?.open",
                        "return_focus_to": "#opener",
                    },
                }],
            }
            clean_report = run_spec(clean_spec, output_dir=root / "out-clean", static_dir=site, screenshots="fail")
            clean_issues = [
                (c["profile_id"], f["severity"], f["kind"], f["element"], f["message"])
                for c in clean_report["cells"]
                for f in c["findings"]
            ]
            self.assertEqual(clean_issues, [], f"Unexpected clean fixture issues: {clean_issues}")
            for cell in clean_report["cells"]:
                self.assertTrue(cell["action"]["verified"], f"Action failed in {cell['profile_id']}")
                if not cell["viewport"]["touch"]:
                    self.assertTrue(cell["keyboard"]["focus_visible"], f"Focus ring not visible in {cell['profile_id']}")
                    self.assertTrue(cell["keyboard"]["focus_restored"], f"Focus not restored in {cell['profile_id']}")

            # WCAG large-text thresholds, oklch(), color: transparent, and line-clamp warn
            contrast_spec = {
                "title": "Contrast Edge",
                "app": "fixture",
                "profiles": [{"id": "d", "width": 800, "height": 600}],
                "scenarios": [{"id": "c", "url": "/contrast.html"}],
            }
            c_rep = run_spec(contrast_spec, output_dir=root / "out-contrast", static_dir=site, screenshots="none")
            c_cell = c_rep["cells"][0]
            lc_els = [f["element"] for f in c_cell["findings"] if f["kind"] == "low_contrast"]
            self.assertTrue(any(".bold16" in e for e in lc_els), f"Expected 16px bold failure, got {lc_els}")
            self.assertTrue(any(".reg20" in e for e in lc_els), f"Expected 20px regular failure, got {lc_els}")
            self.assertTrue(any(".oklch-low" in e for e in lc_els), f"Expected oklch failure, got {lc_els}")
            self.assertFalse(any(".transparent-txt" in e for e in lc_els), f"False positive on transparent: {lc_els}")
            self.assertTrue(any(f["kind"] == "truncated_label" and f["severity"] == "warn" and ".clamped" in f["element"] for f in c_cell["findings"]))
            self.assertFalse(any(f["kind"] == "clipped_text" and ".clamped" in f["element"] for f in c_cell["findings"]))

            # Stacked fixed bottom bars (TODO #1) + scrolled focus-ring clip check
            sticky_spec = {
                "title": "Sticky Scroll",
                "app": "fixture",
                "profiles": [{"id": "phone-320", "width": 320, "height": 568, "dpr": 2, "mobile": True, "touch": True}],
                "scenarios": [
                    {
                        "id": "sticky-tap",
                        "url": "/sticky.html",
                        "setup": [{"op": "tap", "selector": "#more-options"}, {"op": "wait_for", "value": "js:document.getElementById('more-sheet')?.classList.contains('open')"}],
                    },
                    {
                        "id": "scrolled-kb",
                        "url": "/sticky.html",
                        "keyboard": {"target": "#scrolled-focus-btn", "allow_touch": True},
                    },
                ],
            }
            s_rep = run_spec(sticky_spec, output_dir=root / "out-sticky", static_dir=site, screenshots="none")
            s_map = {c["scenario_id"]: c for c in s_rep["cells"]}
            self.assertEqual(s_map["sticky-tap"]["status"], "pass", s_map["sticky-tap"])
            self.assertTrue(s_map["scrolled-kb"]["keyboard"]["focus_visible"], s_map["scrolled-kb"])

            # Remaining previously untested detectors
            extra_spec = {
                "title": "Extra",
                "app": "fixture",
                "profiles": [{"id": "d", "width": 1000, "height": 600}],
                "scenarios": [
                    {"id": "covered", "url": "/extra.html", "action": {"selector": "#covered-btn", "verify": "js:false", "verify_timeout_ms": 300}},
                    {"id": "below", "url": "/extra.html", "action": {"selector": "#below-fold", "allow_scroll": False}},
                    {"id": "unreach", "url": "/extra.html", "keyboard": {"target": "#unreach-btn", "max_tabs": 8}},
                    {"id": "missing-setup", "url": "/extra.html", "setup": [{"op": "click", "selector": "#does-not-exist"}]},
                ],
            }
            e_rep = run_spec(extra_spec, output_dir=root / "out-extra", static_dir=site, screenshots="none")
            e_kinds = {f["kind"] for c in e_rep["cells"] for f in c["findings"]}
            for req in ("click_intercepted", "action_verify_failed", "target_below_fold", "offscreen_controls", "keyboard_unreachable", "page_error", "setup_error"):
                self.assertIn(req, e_kinds, f"Missing {req} in {e_kinds}")
            # setup_error cell must still retain page_error telemetry!
            setup_err_cell = next(c for c in e_rep["cells"] if c["scenario_id"] == "missing-setup")
            self.assertTrue(any(f["kind"] == "page_error" for f in setup_err_cell["findings"]), setup_err_cell)


if __name__ == "__main__":
    unittest.main()
