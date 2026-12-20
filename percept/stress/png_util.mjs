import { inflateSync } from 'node:zlib';

const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);

function paethPredictor(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a);
  const pb = Math.abs(p - b);
  const pc = Math.abs(p - c);
  if (pa <= pb && pa <= pc) return a;
  if (pb <= pc) return b;
  return c;
}

/**
 * Decode an 8-bit RGB or RGBA non-interlaced PNG buffer into normalized RGBA pixels.
 */
export function decodePng(input) {
  const buf = Buffer.isBuffer(input) ? input : Buffer.from(input);
  if (buf.length < 8 || !buf.subarray(0, 8).equals(PNG_SIGNATURE)) {
    throw new Error('Invalid PNG signature');
  }

  let offset = 8;
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let interlace = 0;
  const idatChunks = [];

  while (offset + 8 <= buf.length) {
    const length = buf.readUInt32BE(offset);
    const type = buf.subarray(offset + 4, offset + 8).toString('ascii');
    const dataStart = offset + 8;
    const dataEnd = dataStart + length;
    if (dataEnd + 4 > buf.length) {
      throw new Error(`Truncated PNG chunk: ${type}`);
    }
    const chunk = buf.subarray(dataStart, dataEnd);
    if (type === 'IHDR') {
      width = chunk.readUInt32BE(0);
      height = chunk.readUInt32BE(4);
      bitDepth = chunk[8];
      colorType = chunk[9];
      interlace = chunk[12];
    } else if (type === 'IDAT') {
      idatChunks.push(chunk);
    } else if (type === 'IEND') {
      break;
    }
    offset = dataEnd + 4;
  }

  if (!width || !height) throw new Error('PNG missing IHDR dimensions');
  if (bitDepth !== 8) throw new Error(`Unsupported PNG bit depth: ${bitDepth}`);
  if (colorType !== 2 && colorType !== 6) {
    throw new Error(`Unsupported PNG color type: ${colorType} (expected 2=RGB or 6=RGBA)`);
  }
  if (interlace !== 0) throw new Error('Interlaced PNG is not supported');

  const channels = colorType === 6 ? 4 : 3;
  const stride = width * channels;
  const raw = inflateSync(Buffer.concat(idatChunks));
  if (raw.length < height * (1 + stride)) {
    throw new Error('Inflated PNG data shorter than expected');
  }

  const unfiltered = new Uint8Array(height * stride);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (1 + stride)];
    const srcOffset = y * (1 + stride) + 1;
    const dstOffset = y * stride;
    const prevOffset = dstOffset - stride;

    for (let x = 0; x < stride; x++) {
      const value = raw[srcOffset + x];
      const left = x >= channels ? unfiltered[dstOffset + x - channels] : 0;
      const up = y > 0 ? unfiltered[prevOffset + x] : 0;
      const upLeft = y > 0 && x >= channels ? unfiltered[prevOffset + x - channels] : 0;

      let out;
      switch (filter) {
        case 0:
          out = value;
          break;
        case 1:
          out = value + left;
          break;
        case 2:
          out = value + up;
          break;
        case 3:
          out = value + ((left + up) >> 1);
          break;
        case 4:
          out = value + paethPredictor(left, up, upLeft);
          break;
        default:
          throw new Error(`Unsupported PNG filter type: ${filter}`);
      }
      unfiltered[dstOffset + x] = out & 0xff;
    }
  }

  const data = new Uint8Array(width * height * 4);
  if (channels === 4) {
    data.set(unfiltered);
  } else {
    for (let i = 0, j = 0; i < unfiltered.length; i += 3, j += 4) {
      data[j] = unfiltered[i];
      data[j + 1] = unfiltered[i + 1];
      data[j + 2] = unfiltered[i + 2];
      data[j + 3] = 255;
    }
  }

  return { width, height, channels: 4, data };
}

function srgbToLinear(channel) {
  const s = Math.max(0, Math.min(255, channel)) / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(r, g, b) {
  return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b);
}

export function wcagContrast(rgb1, rgb2) {
  const l1 = relativeLuminance(rgb1[0], rgb1[1], rgb1[2]);
  const l2 = relativeLuminance(rgb2[0], rgb2[1], rgb2[2]);
  const hi = Math.max(l1, l2);
  const lo = Math.min(l1, l2);
  return (hi + 0.05) / (lo + 0.05);
}

export function compositeOver(fgRgba, bgRgb) {
  const alpha = Math.max(0, Math.min(1, fgRgba[3] ?? 1));
  return [
    Math.round(fgRgba[0] * alpha + bgRgb[0] * (1 - alpha)),
    Math.round(fgRgba[1] * alpha + bgRgb[1] * (1 - alpha)),
    Math.round(fgRgba[2] * alpha + bgRgb[2] * (1 - alpha)),
  ];
}

function medianChannel(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[mid] : Math.round((sorted[mid - 1] + sorted[mid]) / 2);
}

function rgbDistance(r, g, b, ref) {
  const dr = r - ref[0];
  const dg = g - ref[1];
  const db = b - ref[2];
  return Math.sqrt(dr * dr + dg * dg + db * db);
}

function readPixel(png, x, y) {
  const idx = (y * png.width + x) * 4;
  return [png.data[idx], png.data[idx + 1], png.data[idx + 2]];
}

/**
 * Sample rendered background pixels around a CSS text box and compute WCAG contrast.
 * fgRgba is [r, g, b, alpha] where alpha is in 0..1 (including inherited opacity).
 */
export function sampleBackgroundContrast(png, rectCss, dpr, fgRgba) {
  const scale = dpr || 1;
  const x0 = Math.max(0, Math.floor(rectCss.x * scale));
  const y0 = Math.max(0, Math.floor(rectCss.y * scale));
  const x1 = Math.min(png.width - 1, Math.ceil((rectCss.x + rectCss.width) * scale) - 1);
  const y1 = Math.min(png.height - 1, Math.ceil((rectCss.y + rectCss.height) * scale) - 1);

  if (x1 < x0 || y1 < y0) {
    return null;
  }

  const ring = Math.max(2, Math.round(2 * scale));
  const pad = Math.max(1, Math.round(1 * scale));
  const outerX0 = Math.max(0, x0 - ring - pad);
  const outerY0 = Math.max(0, y0 - ring - pad);
  const outerX1 = Math.min(png.width - 1, x1 + ring + pad);
  const outerY1 = Math.min(png.height - 1, y1 + ring + pad);
  const innerX0 = Math.max(0, x0 - pad);
  const innerY0 = Math.max(0, y0 - pad);
  const innerX1 = Math.min(png.width - 1, x1 + pad);
  const innerY1 = Math.min(png.height - 1, y1 + pad);

  const allPixels = [];
  const bgPixels = [];
  const stepX = Math.max(1, Math.floor((outerX1 - outerX0 + 1) / 40));
  const stepY = Math.max(1, Math.floor((outerY1 - outerY0 + 1) / 20));

  for (let y = outerY0; y <= outerY1; y += stepY) {
    for (let x = outerX0; x <= outerX1; x += stepX) {
      const inInner = x >= innerX0 && x <= innerX1 && y >= innerY0 && y <= innerY1;
      if (inInner) continue;
      const px = readPixel(png, x, y);
      allPixels.push(px);
      if (rgbDistance(px[0], px[1], px[2], fgRgba) >= 28) {
        bgPixels.push(px);
      }
    }
  }

  // Fallback to interior pixels if perimeter is empty or yields too few non-fg samples.
  if (bgPixels.length < 4) {
    const intStepX = Math.max(1, Math.floor((x1 - x0 + 1) / 30));
    const intStepY = Math.max(1, Math.floor((y1 - y0 + 1) / 15));
    for (let y = y0; y <= y1; y += intStepY) {
      for (let x = x0; x <= x1; x += intStepX) {
        const px = readPixel(png, x, y);
        allPixels.push(px);
        if (rgbDistance(px[0], px[1], px[2], fgRgba) >= 28) {
          bgPixels.push(px);
        }
      }
    }
  }

  const chosen = bgPixels.length >= 4 ? bgPixels : allPixels;
  if (!chosen.length) return null;

  const bgRgb = [
    medianChannel(chosen.map(p => p[0])),
    medianChannel(chosen.map(p => p[1])),
    medianChannel(chosen.map(p => p[2])),
  ];
  const fgEffectiveRgb = compositeOver(fgRgba, bgRgb);
  const contrast = wcagContrast(fgEffectiveRgb, bgRgb);
  return {
    contrast,
    bgRgb,
    fgEffectiveRgb,
    samples: chosen.length,
  };
}

/**
 * Compare two decoded RGBA PNGs of the same dimensions.
 */
export function pixelDiffStats(pngA, pngB, threshold = 15) {
  if (pngA.width !== pngB.width || pngA.height !== pngB.height) {
    return {
      changedFraction: 1,
      maxChannelDelta: 255,
      changedPixels: pngA.width * pngA.height,
      totalPixels: Math.max(1, pngA.width * pngA.height),
      dimensionMismatch: true,
    };
  }
  const totalPixels = pngA.width * pngA.height;
  let changedPixels = 0;
  let maxChannelDelta = 0;

  for (let i = 0; i < pngA.data.length; i += 4) {
    const dr = Math.abs(pngA.data[i] - pngB.data[i]);
    const dg = Math.abs(pngA.data[i + 1] - pngB.data[i + 1]);
    const db = Math.abs(pngA.data[i + 2] - pngB.data[i + 2]);
    const delta = Math.max(dr, dg, db);
    if (delta > maxChannelDelta) maxChannelDelta = delta;
    if (delta >= threshold) changedPixels++;
  }

  return {
    changedFraction: totalPixels ? changedPixels / totalPixels : 0,
    maxChannelDelta,
    changedPixels,
    totalPixels,
  };
}
