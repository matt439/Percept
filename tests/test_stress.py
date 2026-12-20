"""Tests for the lean deterministic UI stress gate (percept.stress)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from percept.stress.report import render_html
from percept.stress.runner import apply_non_scaling_text_checks, diff_reports, run_spec

REPO_ROOT = Path(__file__).resolve().parents[1]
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


class PngUtilTests(unittest.TestCase):
    def test_decode_contrast_and_diff(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node.js is required")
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
function makePng(w, h, colorType, pixelFn, filterType) {{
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
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}}

for (const ct of [2, 6]) {{
  for (const ft of [0, 1, 2, 3, 4]) {{
    const buf = makePng(12, 10, ct, (x, y) => [x * 20, y * 25, (x + y) * 10, 255], ft);
    const png = decodePng(buf);
    assert.equal(png.width, 12);
    assert.equal(png.height, 10);
    const idx = (5 * 12 + 7) * 4;
    assert.deepEqual([...png.data.subarray(idx, idx + 4)], [140, 125, 120, 255]);
  }}
}}

assert(Math.abs(wcagContrast([0, 0, 0], [255, 255, 255]) - 21) < 0.01);
assert(Math.abs(wcagContrast([119, 119, 119], [153, 153, 153]) - 1.56) < 0.05);

const bgBuf = makePng(40, 30, 6, (x, y) => (x >= 10 && x < 30 && y >= 10 && y < 20) ? [119, 119, 119, 255] : [153, 153, 153, 255], 0);
const bgPng = decodePng(bgBuf);
const sample = sampleBackgroundContrast(bgPng, {{ x: 12, y: 12, width: 16, height: 6 }}, 1, [119, 119, 119, 1]);
assert.deepEqual(sample.bgRgb, [153, 153, 153]);
assert(sample.contrast < 2);

const zero = pixelDiffStats(bgPng, bgPng);
assert.equal(zero.changedFraction, 0);
assert.equal(zero.maxChannelDelta, 0);

const whitePng = decodePng(makePng(40, 30, 6, () => [255, 255, 255, 255], 0));
const full = pixelDiffStats(bgPng, whitePng);
assert.equal(full.changedFraction, 1);
assert(full.maxChannelDelta > 100);
console.log('OK');
"""
        proc = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)


class RunnerAndReportTests(unittest.TestCase):
    def test_non_scaling_text_and_diff(self):
        cells = [
            {
                "scenario_id": "s1",
                "profile_id": "desktop-1280",
                "viewport": {"width": 1280, "height": 800, "zoom": 1, "root_font_scale": 100},
                "status": "pass",
                "findings": [],
                "font_samples": {"p1": 14, "p2": 14, "p3": 14},
            },
            {
                "scenario_id": "s1",
                "profile_id": "desktop-text-200",
                "viewport": {"width": 1280, "height": 800, "zoom": 1, "root_font_scale": 200},
                "status": "pass",
                "findings": [],
                "font_samples": {"p1": 14, "p2": 14, "p3": 28},
            },
        ]
        apply_non_scaling_text_checks(cells, severity="fail")
        self.assertEqual(cells[1]["status"], "fail")
        self.assertEqual(cells[1]["findings"][0]["kind"], "non_scaling_text")

        base = {"cells": [{"scenario_id": "s1", "profile_id": "p", "findings": [
            {"kind": "old_bug", "severity": "fail", "element": "#a"},
            {"kind": "same_bug", "severity": "fail", "element": "#b"},
        ]}]}
        cur = {"cells": [{"scenario_id": "s1", "profile_id": "p", "findings": [
            {"kind": "new_bug", "severity": "fail", "element": "#c"},
            {"kind": "same_bug", "severity": "fail", "element": "#b"},
            {"kind": "minor", "severity": "warn", "element": "#d"},
        ]}]}
        diff = diff_reports(base, cur)
        self.assertEqual(diff["counts"], {"regressions": 1, "fixed": 1, "new_warnings": 1, "unchanged_fails": 1})

    def test_render_html_contains_svg_and_diff(self):
        report = {
            "title": "Sample",
            "app": "demo",
            "browser_version": "Chrome/1",
            "timestamp": "2026-12-19T00:00:00Z",
            "profiles": [{"id": "d", "label": "Desktop", "width": 1280, "height": 800}],
            "scenarios": [{"id": "s", "title": "Home"}],
            "summary": {"cells": {"total": 1, "pass": 0, "warn": 0, "fail": 1, "error": 0}, "findings_by_kind": {"clipped_text": 1}},
            "diff": {"counts": {"regressions": 1, "fixed": 0, "new_warnings": 0, "unchanged_fails": 0}},
            "cells": [{
                "scenario_id": "s", "scenario_title": "Home", "profile_id": "d", "profile_label": "Desktop",
                "viewport": {"width": 1280, "height": 800, "dpr": 1}, "status": "fail", "duration_ms": 100,
                "scope": "body", "controls_count": 2, "overflow_px": 0, "screenshot": "screenshots/s__d.png",
                "findings": [{"kind": "clipped_text", "severity": "fail", "element": "div.c", "message": "Clipped", "box": {"x": 10, "y": 20, "width": 50, "height": 20}}],
            }],
        }
        html_out = render_html(report)
        self.assertIn("<!doctype html>", html_out)
        self.assertIn("<svg viewBox=", html_out)
        self.assertIn("Baseline Diff:", html_out)


class EndToEndBrowserStressTests(unittest.TestCase):
    def test_planted_broken_and_clean_fixtures(self):
        with tempfile.TemporaryDirectory(prefix="percept-stress-e2e-") as tmp:
            root = Path(tmp)
            site = root / "site"
            site.mkdir()
            (site / "broken.html").write_text(BROKEN_HTML, encoding="utf-8")
            (site / "clean.html").write_text(CLEAN_HTML, encoding="utf-8")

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
                "scenarios": [
                    {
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
                    },
                ],
            }
            clean_spec = {
                "title": "Clean",
                "app": "fixture",
                "profiles": profiles,
                "scenarios": [
                    {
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
                    },
                ],
            }

            broken_report = run_spec(broken_spec, output_dir=root / "out-broken", static_dir=site, screenshots="fail")
            broken_kinds = {f["kind"] for c in broken_report["cells"] for f in c["findings"]}
            expected = {
                "horizontal_overflow",
                "clipped_text",
                "control_overlap",
                "low_contrast",
                "small_targets",
                "non_scaling_text",
                "missing_visible_focus",
                "focus_not_restored",
            }
            self.assertTrue(expected.issubset(broken_kinds), f"Missing detectors: {expected - broken_kinds}; got {broken_kinds}")
            self.assertTrue((root / "out-broken" / "index.html").exists())
            self.assertTrue(any(c["screenshot"] for c in broken_report["cells"]))

            clean_report = run_spec(clean_spec, output_dir=root / "out-clean", static_dir=site, screenshots="fail")
            clean_fails = [
                (c["profile_id"], f["kind"], f["element"], f["message"])
                for c in clean_report["cells"]
                for f in c["findings"]
                if f["severity"] == "fail"
            ]
            self.assertEqual(clean_fails, [], f"Unexpected clean fixture failures: {clean_fails}")
            for cell in clean_report["cells"]:
                self.assertTrue(cell["action"]["verified"], f"Action failed in {cell['profile_id']}")


if __name__ == "__main__":
    unittest.main()
