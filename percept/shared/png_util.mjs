import * as zlib from 'node:zlib';

const PNG_SIGNATURE = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
const MAX_INFLATED_BYTES = 256 * 1024 * 1024; // 256 MiB defensive cap

let crcTable = null;
function computeCrc32(buf) {
  if (typeof zlib.crc32 === 'function') {
    return zlib.crc32(buf) >>> 0;
  }
  if (!crcTable) {
    crcTable = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) {
        c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      }
      crcTable[n] = c >>> 0;
    }
  }
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c = crcTable[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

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
  let sawIhdr = false;
  let sawIdat = false;
  let idatEnded = false;
  let sawTrns = false;
  let sawIend = false;
  let width = 0;
  let height = 0;
  let bitDepth = 0;
  let colorType = 0;
  let compression = 0;
  let filterMethod = 0;
  let interlace = 0;
  const idatChunks = [];

  while (offset < buf.length) {
    if (offset + 8 > buf.length) {
      throw new Error('Truncated PNG chunk header');
    }
    const length = buf.readUInt32BE(offset);
    const typeBuf = buf.subarray(offset + 4, offset + 8);
    const type = typeBuf.toString('ascii');
    const dataStart = offset + 8;
    const dataEnd = dataStart + length;
    if (dataEnd + 4 > buf.length) {
      throw new Error(`Truncated PNG chunk: ${type}`);
    }
    const chunk = buf.subarray(dataStart, dataEnd);
    const expectedCrc = buf.readUInt32BE(dataEnd);
    const actualCrc = computeCrc32(buf.subarray(offset + 4, dataEnd));
    if (actualCrc !== expectedCrc) {
      throw new Error(`PNG CRC mismatch in chunk ${type}`);
    }

    if (!sawIhdr && type !== 'IHDR') {
      throw new Error(`PNG must start with IHDR chunk (got ${type})`);
    }
    if (type === 'IHDR') {
      if (sawIhdr) throw new Error('Duplicate PNG IHDR chunk');
      if (chunk.length !== 13) throw new Error(`Invalid PNG IHDR length: ${chunk.length}`);
      sawIhdr = true;
      width = chunk.readUInt32BE(0);
      height = chunk.readUInt32BE(4);
      bitDepth = chunk[8];
      colorType = chunk[9];
      compression = chunk[10];
      filterMethod = chunk[11];
      interlace = chunk[12];
    } else if (type === 'IDAT') {
      if (idatEnded) throw new Error('Non-consecutive PNG IDAT chunk');
      sawIdat = true;
      idatChunks.push(chunk);
    } else {
      if (sawIdat) idatEnded = true;
      if (type === 'tRNS') {
        sawTrns = true;
      } else if (type === 'IEND') {
        if (chunk.length !== 0) throw new Error(`Invalid PNG IEND length: ${chunk.length}`);
        sawIend = true;
        offset = dataEnd + 4;
        break;
      }
    }
    offset = dataEnd + 4;
  }

  if (!sawIhdr || !width || !height) throw new Error('PNG missing IHDR dimensions');
  if (!sawIend) throw new Error('PNG missing IEND chunk');
  if (idatChunks.length === 0) throw new Error('PNG missing IDAT chunk');
  if (compression !== 0) throw new Error(`Unsupported PNG compression method: ${compression}`);
  if (filterMethod !== 0) throw new Error(`Unsupported PNG filter method: ${filterMethod}`);
  if (bitDepth !== 8) throw new Error(`Unsupported PNG bit depth: ${bitDepth}`);
  if (colorType !== 2 && colorType !== 6) {
    throw new Error(`Unsupported PNG color type: ${colorType} (expected 2=RGB or 6=RGBA)`);
  }
  if (sawTrns && colorType === 2) {
    throw new Error('Unsupported PNG tRNS transparency chunk on RGB image');
  }
  if (interlace !== 0) throw new Error('Interlaced PNG is not supported');

  const channels = colorType === 6 ? 4 : 3;
  const stride = width * channels;
  const rowSize = 1 + stride;
  const expectedLen = height * rowSize;
  if (!Number.isSafeInteger(expectedLen) || expectedLen <= 0 || expectedLen > MAX_INFLATED_BYTES) {
    throw new Error(`PNG dimensions exceed safety limits: ${width}x${height}`);
  }

  let raw;
  try {
    raw = zlib.inflateSync(Buffer.concat(idatChunks), { maxOutputLength: expectedLen });
  } catch (err) {
    throw new Error(`PNG inflate failed: ${err?.message || err}`);
  }
  if (raw.length < expectedLen) {
    throw new Error('Inflated PNG data shorter than expected');
  }
  if (raw.length > expectedLen) {
    throw new Error('Inflated PNG data longer than expected');
  }

  const unfiltered = new Uint8Array(height * stride);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * rowSize];
    const srcOffset = y * rowSize + 1;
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

  if (channels === 4) {
    return { width, height, channels: 4, data: unfiltered };
  }
  const data = new Uint8Array(width * height * 4);
  for (let i = 0, j = 0; i < unfiltered.length; i += 3, j += 4) {
    data[j] = unfiltered[i];
    data[j + 1] = unfiltered[i + 1];
    data[j + 2] = unfiltered[i + 2];
    data[j + 3] = 255;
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
 * Pick the actual pixel at median relative luminance from the dominant quantized RGB bucket
 * so gradient/seam sampling never synthesizes a non-existent blended color.
 */
function pickDominantClusterPixel(pixels) {
  const buckets = new Map();
  for (const px of pixels) {
    const key = ((px[0] >> 4) << 8) | ((px[1] >> 4) << 4) | (px[2] >> 4);
    let list = buckets.get(key);
    if (!list) {
      list = [];
      buckets.set(key, list);
    }
    list.push(px);
  }
  let best = pixels;
  let bestCount = -1;
  for (const list of buckets.values()) {
    if (list.length > bestCount) {
      bestCount = list.length;
      best = list;
    }
  }
  const ranked = best
    .map(px => ({ px, lum: relativeLuminance(px[0], px[1], px[2]) }))
    .sort((a, b) => a.lum - b.lum);
  return ranked[ranked.length >> 1].px;
}

/**
 * Compute effective foreground RGB accounting for isolated CSS group opacity when applicable.
 * If text sits inside a translucent group with its own opaque background B, the rendered
 * screenshot pixel already equals g*B + (1-g)*U. For a text glyph alpha a over B inside that
 * group, rendered text equals g*(a*F + (1-a)*B) + (1-g)*U = bgRendered + (g*a)*(F - B).
 */
function effectiveForegroundRgb(fgRgba, bgRgb, groupBgRgb) {
  if (Array.isArray(groupBgRgb) && groupBgRgb.length >= 3) {
    const effAlpha = Math.max(0, Math.min(1, fgRgba[3] ?? 1));
    return [
      Math.max(0, Math.min(255, Math.round(bgRgb[0] + effAlpha * (fgRgba[0] - groupBgRgb[0])))),
      Math.max(0, Math.min(255, Math.round(bgRgb[1] + effAlpha * (fgRgba[1] - groupBgRgb[1])))),
      Math.max(0, Math.min(255, Math.round(bgRgb[2] + effAlpha * (fgRgba[2] - groupBgRgb[2])))),
    ];
  }
  return compositeOver(fgRgba, bgRgb);
}

/**
 * Sample rendered background pixels around a CSS text box and compute WCAG contrast.
 * dprOrScale may be a numeric DPR or { scaleX, scaleY }.
 * fgRgba is [r, g, b, alpha] where alpha is in 0..1 (including inherited opacity).
 * opts may include:
 *   - boundsCss: { x, y, width, height } clamping sampling inside a background-painting container
 *   - groupBgRgb: [r, g, b] opaque background inside a translucent CSS opacity group
 */
export function sampleBackgroundContrast(png, rectCss, dprOrScale, fgRgba, opts = null) {
  if (!rectCss || !Number.isFinite(rectCss.x) || !Number.isFinite(rectCss.y)
      || !Number.isFinite(rectCss.width) || !Number.isFinite(rectCss.height)
      || rectCss.width <= 0 || rectCss.height <= 0) {
    return null;
  }
  const scaleX = typeof dprOrScale === 'object' && dprOrScale !== null
    ? (dprOrScale.scaleX || 1)
    : (dprOrScale || 1);
  const scaleY = typeof dprOrScale === 'object' && dprOrScale !== null
    ? (dprOrScale.scaleY || 1)
    : (dprOrScale || 1);

  const x0 = Math.max(0, Math.floor(rectCss.x * scaleX));
  const y0 = Math.max(0, Math.floor(rectCss.y * scaleY));
  const x1 = Math.min(png.width - 1, Math.ceil((rectCss.x + rectCss.width) * scaleX) - 1);
  const y1 = Math.min(png.height - 1, Math.ceil((rectCss.y + rectCss.height) * scaleY) - 1);

  if (x1 < x0 || y1 < y0) {
    return null;
  }

  let bx0 = 0;
  let by0 = 0;
  let bx1 = png.width - 1;
  let by1 = png.height - 1;
  const bc = opts?.boundsCss;
  if (bc && Number.isFinite(bc.x) && Number.isFinite(bc.y)
      && Number.isFinite(bc.width) && Number.isFinite(bc.height)
      && bc.width > 0 && bc.height > 0) {
    let rawBx0 = Math.max(0, Math.floor(bc.x * scaleX));
    let rawBy0 = Math.max(0, Math.floor(bc.y * scaleY));
    let rawBx1 = Math.min(png.width - 1, Math.ceil((bc.x + bc.width) * scaleX) - 1);
    let rawBy1 = Math.min(png.height - 1, Math.ceil((bc.y + bc.height) * scaleY) - 1);
    // Avoid 1px element borders when container is comfortably sized.
    if (rawBx1 - rawBx0 > 6) { rawBx0 += 1; rawBx1 -= 1; }
    if (rawBy1 - rawBy0 > 6) { rawBy0 += 1; rawBy1 -= 1; }
    if (rawBx1 >= rawBx0 && rawBy1 >= rawBy0) {
      bx0 = rawBx0;
      by0 = rawBy0;
      bx1 = rawBx1;
      by1 = rawBy1;
    }
  }

  const ringX = Math.max(2, Math.round(2 * scaleX));
  const ringY = Math.max(2, Math.round(2 * scaleY));
  const padX = Math.max(1, Math.round(1 * scaleX));
  const padY = Math.max(1, Math.round(1 * scaleY));
  const outerX0 = Math.max(bx0, x0 - ringX - padX);
  const outerY0 = Math.max(by0, y0 - ringY - padY);
  const outerX1 = Math.min(bx1, x1 + ringX + padX);
  const outerY1 = Math.min(by1, y1 + ringY + padY);
  const innerX0 = Math.max(bx0, x0 - padX);
  const innerY0 = Math.max(by0, y0 - padY);
  const innerX1 = Math.min(bx1, x1 + padX);
  const innerY1 = Math.min(by1, y1 + padY);

  // Sample all 4 perimeter strips independently so no edge is skipped on large boxes.
  const allPixels = [];
  const stepTopX = Math.max(1, Math.floor((outerX1 - outerX0 + 1) / 40));
  const stepSideY = Math.max(1, Math.floor((Math.max(1, innerY1 - innerY0 + 1)) / 20));
  const stepBandY = Math.max(1, Math.floor(ringY / 2));
  const stepBandX = Math.max(1, Math.floor(ringX / 2));

  // Top strip
  for (let y = outerY0; y < innerY0; y += stepBandY) {
    for (let x = outerX0; x <= outerX1; x += stepTopX) {
      allPixels.push(readPixel(png, x, y));
    }
    if (outerX1 > outerX0 && (outerX1 - outerX0) % stepTopX !== 0) allPixels.push(readPixel(png, outerX1, y));
  }
  // Bottom strip
  for (let y = innerY1 + 1; y <= outerY1; y += stepBandY) {
    for (let x = outerX0; x <= outerX1; x += stepTopX) {
      allPixels.push(readPixel(png, x, y));
    }
    if (outerX1 > outerX0 && (outerX1 - outerX0) % stepTopX !== 0) allPixels.push(readPixel(png, outerX1, y));
  }
  // Left strip
  for (let y = innerY0; y <= innerY1; y += stepSideY) {
    for (let x = outerX0; x < innerX0; x += stepBandX) {
      allPixels.push(readPixel(png, x, y));
    }
  }
  // Right strip
  for (let y = innerY0; y <= innerY1; y += stepSideY) {
    for (let x = innerX1 + 1; x <= outerX1; x += stepBandX) {
      allPixels.push(readPixel(png, x, y));
    }
  }

  // Fallback to interior pixels if perimeter is empty (e.g., compact badges or flush against viewport edges).
  if (allPixels.length < 4) {
    const ix0 = Math.max(bx0, x0);
    const iy0 = Math.max(by0, y0);
    const ix1 = Math.min(bx1, x1);
    const iy1 = Math.min(by1, y1);
    const intStepX = Math.max(1, Math.floor((ix1 - ix0 + 1) / 30));
    const intStepY = Math.max(1, Math.floor((iy1 - iy0 + 1) / 15));
    for (let y = iy0; y <= iy1; y += intStepY) {
      for (let x = ix0; x <= ix1; x += intStepX) {
        allPixels.push(readPixel(png, x, y));
      }
    }
  }

  if (!allPixels.length) return null;

  const groupBgRgb = opts?.groupBgRgb || null;
  // Estimate dominant color first so low-contrast backgrounds close to fg are not stripped out
  // by a handful of contrasting border/outlier pixels.
  const dominantAll = pickDominantClusterPixel(allPixels);
  const fgApprox = effectiveForegroundRgb(fgRgba, dominantAll, groupBgRgb);
  const bgPixels = allPixels.filter(px => rgbDistance(px[0], px[1], px[2], fgApprox) >= 28);
  const useFiltered = bgPixels.length >= 4 && bgPixels.length >= allPixels.length * 0.35;
  const chosen = useFiltered ? bgPixels : allPixels;

  const bgRgb = pickDominantClusterPixel(chosen);
  const fgEffectiveRgb = effectiveForegroundRgb(fgRgba, bgRgb, groupBgRgb);
  const contrast = wcagContrast(fgEffectiveRgb, bgRgb);
  return {
    contrast,
    bgRgb,
    fgEffectiveRgb,
    samples: chosen.length,
  };
}

/**
 * Compare two decoded RGBA PNGs of the same dimensions (including alpha channel).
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
    const da = Math.abs(pngA.data[i + 3] - pngB.data[i + 3]);
    const delta = Math.max(dr, dg, db, da);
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
