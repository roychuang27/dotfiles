export type EnhanceMode = 'none' | 'clean-doc' | 'bradley' | 'sauvola' | 'clahe';

export interface CleanDocParams {
  strength: number;
  sharpen: number;
  grayscale: boolean;
}

export interface BradleyParams {
  t: number;
  window: number;
}

export interface SauvolaParams {
  k: number;
  window: number;
}

export interface ClaheParams {
  clipLimit: number;
  tiles: number;
  sharpen: number;
  grayscale: boolean;
}

export interface EnhanceParamsMap {
  'clean-doc': CleanDocParams;
  bradley: BradleyParams;
  sauvola: SauvolaParams;
  clahe: ClaheParams;
}

export interface AlgorithmMeta<T = Record<string, number | boolean>> {
  id: EnhanceMode;
  label: string;
  shortLabel: string;
  desc: string;
  defaults: T;
}

export const ALGORITHMS: Record<EnhanceMode, AlgorithmMeta<any>> = {
  none: {
    id: 'none',
    label: 'Off',
    shortLabel: 'Off',
    desc: 'Original unmodified image.',
    defaults: {},
  },
  'clean-doc': {
    id: 'clean-doc',
    label: 'Clean Doc',
    shortLabel: 'Clean Doc',
    desc: 'Illumination division + contrast stretch + unsharp mask. Preserves anti-aliased text & ink colors.',
    defaults: {
      strength: 85,
      sharpen: 70,
      grayscale: false,
    } satisfies CleanDocParams,
  },
  bradley: {
    id: 'bradley',
    label: 'Bradley–Roth',
    shortLabel: 'Bradley',
    desc: 'Fast integral-image adaptive B&W threshold. Handles uneven shadows & gradients cleanly.',
    defaults: {
      t: 15,
      window: 6,
    } satisfies BradleyParams,
  },
  sauvola: {
    id: 'sauvola',
    label: 'Sauvola',
    shortLabel: 'Sauvola',
    desc: 'Local mean + std-dev B&W threshold. Best for noisy paper, receipts, and faint pencil.',
    defaults: {
      k: 0.2,
      window: 5,
    } satisfies SauvolaParams,
  },
  clahe: {
    id: 'clahe',
    label: 'CLAHE',
    shortLabel: 'CLAHE',
    desc: 'Contrast Limited Adaptive Histogram Equalization + sharpening. Boosts faint text without blowing out grain.',
    defaults: {
      clipLimit: 2.5,
      tiles: 8,
      sharpen: 50,
      grayscale: false,
    } satisfies ClaheParams,
  },
};

export interface RangeControlSpec {
  key: string;
  label: string;
  type: 'range';
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
}

export interface CheckboxControlSpec {
  key: string;
  label: string;
  type: 'checkbox';
}

export type ControlSpec = RangeControlSpec | CheckboxControlSpec;

export const ENHANCE_CONTROL_SPECS: Record<Exclude<EnhanceMode, 'none'>, ControlSpec[]> = {
  'clean-doc': [
    { key: 'strength', label: 'Flatten', type: 'range', min: 0, max: 100, step: 5, format: (v) => `${v}%` },
    { key: 'sharpen', label: 'Sharpen', type: 'range', min: 0, max: 200, step: 10, format: (v) => `${v}%` },
    { key: 'grayscale', label: 'Grayscale', type: 'checkbox' },
  ],
  bradley: [
    { key: 't', label: 'Threshold', type: 'range', min: 2, max: 35, step: 1, format: (v) => `${v}%` },
    { key: 'window', label: 'Window', type: 'range', min: 2, max: 16, step: 1, format: (v) => `${v}%` },
  ],
  sauvola: [
    { key: 'k', label: 'Sensitivity k', type: 'range', min: 0.05, max: 0.5, step: 0.01, format: (v) => v.toFixed(2) },
    { key: 'window', label: 'Window', type: 'range', min: 2, max: 14, step: 1, format: (v) => `${v}%` },
  ],
  clahe: [
    { key: 'clipLimit', label: 'Clip Limit', type: 'range', min: 1.0, max: 8.0, step: 0.1, format: (v) => v.toFixed(1) },
    { key: 'tiles', label: 'Grid', type: 'range', min: 4, max: 16, step: 1, format: (v) => `${v}×${v}` },
    { key: 'sharpen', label: 'Sharpen', type: 'range', min: 0, max: 200, step: 10, format: (v) => `${v}%` },
    { key: 'grayscale', label: 'Grayscale', type: 'checkbox' },
  ],
};

export function createDefaultEnhanceParams(): EnhanceParamsMap {
  return {
    'clean-doc': { ...ALGORITHMS['clean-doc'].defaults },
    bradley: { ...ALGORITHMS.bradley.defaults },
    sauvola: { ...ALGORITHMS.sauvola.defaults },
    clahe: { ...ALGORITHMS.clahe.defaults },
  };
}

function clamp255(v: number): number {
  return v < 0 ? 0 : v > 255 ? 255 : v;
}

function toLuminance(data: Uint8ClampedArray, pixelCount: number): Uint8Array {
  const gray = new Uint8Array(pixelCount);
  for (let i = 0, p = 0; i < pixelCount; i++, p += 4) {
    gray[i] = (data[p] * 77 + data[p + 1] * 150 + data[p + 2] * 29) >> 8;
  }
  return gray;
}

function boxBlurRGBA(src: Uint8ClampedArray, w: number, h: number, radius: number): Uint8ClampedArray {
  if (radius < 1) return new Uint8ClampedArray(src);
  const tmp = new Uint8ClampedArray(src.length);
  const dst = new Uint8ClampedArray(src.length);
  const win = radius * 2 + 1;
  const inv = 1 / win;

  for (let y = 0; y < h; y++) {
    const row = y * w;
    let rSum = 0;
    let gSum = 0;
    let bSum = 0;

    for (let dx = -radius; dx <= radius; dx++) {
      const x = dx < 0 ? 0 : dx >= w ? w - 1 : dx;
      const p = (row + x) * 4;
      rSum += src[p];
      gSum += src[p + 1];
      bSum += src[p + 2];
    }

    for (let x = 0; x < w; x++) {
      const p = (row + x) * 4;
      tmp[p] = (rSum * inv + 0.5) | 0;
      tmp[p + 1] = (gSum * inv + 0.5) | 0;
      tmp[p + 2] = (bSum * inv + 0.5) | 0;
      tmp[p + 3] = src[p + 3];

      const xOut = x - radius < 0 ? 0 : x - radius;
      const xIn = x + radius + 1 >= w ? w - 1 : x + radius + 1;
      const pOut = (row + xOut) * 4;
      const pIn = (row + xIn) * 4;
      rSum += src[pIn] - src[pOut];
      gSum += src[pIn + 1] - src[pOut + 1];
      bSum += src[pIn + 2] - src[pOut + 2];
    }
  }

  for (let x = 0; x < w; x++) {
    let rSum = 0;
    let gSum = 0;
    let bSum = 0;

    for (let dy = -radius; dy <= radius; dy++) {
      const y = dy < 0 ? 0 : dy >= h ? h - 1 : dy;
      const p = (y * w + x) * 4;
      rSum += tmp[p];
      gSum += tmp[p + 1];
      bSum += tmp[p + 2];
    }

    for (let y = 0; y < h; y++) {
      const p = (y * w + x) * 4;
      dst[p] = (rSum * inv + 0.5) | 0;
      dst[p + 1] = (gSum * inv + 0.5) | 0;
      dst[p + 2] = (bSum * inv + 0.5) | 0;
      dst[p + 3] = tmp[p + 3];

      const yOut = y - radius < 0 ? 0 : y - radius;
      const yIn = y + radius + 1 >= h ? h - 1 : y + radius + 1;
      const pOut = (yOut * w + x) * 4;
      const pIn = (yIn * w + x) * 4;
      rSum += tmp[pIn] - tmp[pOut];
      gSum += tmp[pIn + 1] - tmp[pOut + 1];
      bSum += tmp[pIn + 2] - tmp[pOut + 2];
    }
  }

  return dst;
}

function applyUnsharpMask(data: Uint8ClampedArray, w: number, h: number, amountPct: number): void {
  const amount = amountPct / 100;
  if (amount <= 0.001) return;
  const radius = Math.max(1, Math.min(3, Math.round(Math.max(w, h) / 900)));
  const blurred = boxBlurRGBA(data, w, h, radius);
  const len = data.length;
  for (let i = 0; i < len; i += 4) {
    data[i] = clamp255(data[i] + amount * (data[i] - blurred[i]) + 0.5);
    data[i + 1] = clamp255(data[i + 1] + amount * (data[i + 1] - blurred[i + 1]) + 0.5);
    data[i + 2] = clamp255(data[i + 2] + amount * (data[i + 2] - blurred[i + 2]) + 0.5);
  }
}

function applyCleanDoc(imageData: ImageData, params: Partial<CleanDocParams>): ImageData {
  const { width: w, height: h, data } = imageData;
  const strength = (params.strength ?? 85) / 100;
  const sharpen = params.sharpen ?? 70;
  const grayscale = Boolean(params.grayscale);

  const maxSmall = 72;
  const scale = Math.min(1, maxSmall / Math.max(w, h));
  const sw = Math.max(4, Math.round(w * scale));
  const sh = Math.max(4, Math.round(h * scale));

  const small = new Uint8ClampedArray(sw * sh * 4);
  const xRatio = w / sw;
  const yRatio = h / sh;

  for (let sy = 0; sy < sh; sy++) {
    const y0 = Math.floor(sy * yRatio);
    const y1 = Math.min(h, Math.max(y0 + 1, Math.floor((sy + 1) * yRatio)));
    for (let sx = 0; sx < sw; sx++) {
      const x0 = Math.floor(sx * xRatio);
      const x1 = Math.min(w, Math.max(x0 + 1, Math.floor((sx + 1) * xRatio)));
      let rMax = 0;
      let gMax = 0;
      let bMax = 0;
      let rSum = 0;
      let gSum = 0;
      let bSum = 0;
      let cnt = 0;
      for (let y = y0; y < y1; y++) {
        let p = (y * w + x0) * 4;
        for (let x = x0; x < x1; x++, p += 4) {
          const r = data[p];
          const g = data[p + 1];
          const b = data[p + 2];
          rSum += r;
          gSum += g;
          bSum += b;
          if (r > rMax) rMax = r;
          if (g > gMax) gMax = g;
          if (b > bMax) bMax = b;
          cnt++;
        }
      }
      const sp = (sy * sw + sx) * 4;
      const inv = 1 / Math.max(1, cnt);
      small[sp] = Math.round(rSum * inv * 0.45 + rMax * 0.55);
      small[sp + 1] = Math.round(gSum * inv * 0.45 + gMax * 0.55);
      small[sp + 2] = Math.round(bSum * inv * 0.45 + bMax * 0.55);
      small[sp + 3] = 255;
    }
  }

  const blurR = Math.max(2, Math.round(Math.max(sw, sh) / 22));
  const bgSmall1 = boxBlurRGBA(small, sw, sh, blurR);
  const bgSmall = boxBlurRGBA(bgSmall1, sw, sh, blurR);

  const invStrength = 1 - strength;
  const hist = new Uint32Array(256);

  for (let y = 0; y < h; y++) {
    const fy = ((y + 0.5) / h) * sh - 0.5;
    const y0 = Math.max(0, Math.min(sh - 1, Math.floor(fy)));
    const y1 = Math.min(sh - 1, y0 + 1);
    const wy = Math.max(0, Math.min(1, fy - y0));
    const wy0 = 1 - wy;

    for (let x = 0; x < w; x++) {
      const fx = ((x + 0.5) / w) * sw - 0.5;
      const x0 = Math.max(0, Math.min(sw - 1, Math.floor(fx)));
      const x1 = Math.min(sw - 1, x0 + 1);
      const wx = Math.max(0, Math.min(1, fx - x0));
      const wx0 = 1 - wx;

      const p00 = (y0 * sw + x0) * 4;
      const p10 = (y0 * sw + x1) * 4;
      const p01 = (y1 * sw + x0) * 4;
      const p11 = (y1 * sw + x1) * 4;

      const bgR = Math.max(
        20,
        (bgSmall[p00] * wx0 + bgSmall[p10] * wx) * wy0 +
          (bgSmall[p01] * wx0 + bgSmall[p11] * wx) * wy
      );
      const bgG = Math.max(
        20,
        (bgSmall[p00 + 1] * wx0 + bgSmall[p10 + 1] * wx) * wy0 +
          (bgSmall[p01 + 1] * wx0 + bgSmall[p11 + 1] * wx) * wy
      );
      const bgB = Math.max(
        20,
        (bgSmall[p00 + 2] * wx0 + bgSmall[p10 + 2] * wx) * wy0 +
          (bgSmall[p01 + 2] * wx0 + bgSmall[p11 + 2] * wx) * wy
      );

      const p = (y * w + x) * 4;
      const r = clamp255(data[p] * invStrength + ((data[p] * 255) / bgR) * strength);
      const g = clamp255(data[p + 1] * invStrength + ((data[p + 1] * 255) / bgG) * strength);
      const b = clamp255(data[p + 2] * invStrength + ((data[p + 2] * 255) / bgB) * strength);

      if (grayscale) {
        const lum = (r * 77 + g * 150 + b * 29) >> 8;
        data[p] = lum;
        data[p + 1] = lum;
        data[p + 2] = lum;
        hist[lum]++;
      } else {
        data[p] = r;
        data[p + 1] = g;
        data[p + 2] = b;
        hist[(r * 77 + g * 150 + b * 29) >> 8]++;
      }
    }
  }

  const total = w * h;
  const loTarget = total * (0.015 * strength);
  const hiTarget = total * (1 - 0.04 * strength);
  let acc = 0;
  let lo = 0;
  let hi = 255;
  for (let i = 0; i < 256; i++) {
    acc += hist[i];
    if (acc >= loTarget) {
      lo = i;
      break;
    }
  }
  acc = 0;
  for (let i = 0; i < 256; i++) {
    acc += hist[i];
    if (acc >= hiTarget) {
      hi = i;
      break;
    }
  }

  lo = Math.min(lo, 90);
  if (hi > lo + 8) {
    const lut = new Uint8Array(256);
    const span = hi - lo;
    for (let i = 0; i < 256; i++) {
      lut[i] = clamp255(((i - lo) * 255) / span + 0.5);
    }
    const len = data.length;
    for (let i = 0; i < len; i += 4) {
      data[i] = lut[data[i]];
      data[i + 1] = lut[data[i + 1]];
      data[i + 2] = lut[data[i + 2]];
    }
  }

  if (sharpen > 0) {
    applyUnsharpMask(data, w, h, sharpen);
  }

  return imageData;
}

function applyBradleyRoth(imageData: ImageData, params: Partial<BradleyParams>): ImageData {
  const { width: w, height: h, data } = imageData;
  const t = params.t ?? 15;
  const winPct = params.window ?? 6;
  const pixelCount = w * h;
  const gray = toLuminance(data, pixelCount);

  const stride = w + 1;
  const sat = new Float64Array(stride * (h + 1));
  for (let y = 0; y < h; y++) {
    let rowSum = 0;
    const gRow = y * w;
    const sRow = (y + 1) * stride;
    const pRow = y * stride;
    for (let x = 0; x < w; x++) {
      rowSum += gray[gRow + x];
      sat[sRow + x + 1] = sat[pRow + x + 1] + rowSum;
    }
  }

  const half = Math.max(3, Math.round((Math.min(w, h) * winPct) / 200));
  const factor = (100 - t) / 100;

  for (let y = 0; y < h; y++) {
    const y1 = y - half < 0 ? 0 : y - half;
    const y2 = y + half >= h ? h - 1 : y + half;
    const r1 = y1 * stride;
    const r2 = (y2 + 1) * stride;
    const gRow = y * w;

    for (let x = 0; x < w; x++) {
      const x1 = x - half < 0 ? 0 : x - half;
      const x2 = x + half >= w ? w - 1 : x + half;
      const count = (x2 - x1 + 1) * (y2 - y1 + 1);
      const sum = sat[r2 + x2 + 1] - sat[r1 + x2 + 1] - sat[r2 + x1] + sat[r1 + x1];
      const v = gray[gRow + x] * count < sum * factor ? 0 : 255;

      const p = (gRow + x) * 4;
      data[p] = v;
      data[p + 1] = v;
      data[p + 2] = v;
    }
  }

  return imageData;
}

function applySauvola(imageData: ImageData, params: Partial<SauvolaParams>): ImageData {
  const { width: w, height: h, data } = imageData;
  const k = params.k ?? 0.2;
  const winPct = params.window ?? 5;
  const R = 128;
  const pixelCount = w * h;
  const gray = toLuminance(data, pixelCount);

  const stride = w + 1;
  const sat1 = new Float64Array(stride * (h + 1));
  const sat2 = new Float64Array(stride * (h + 1));

  for (let y = 0; y < h; y++) {
    let rowSum1 = 0;
    let rowSum2 = 0;
    const gRow = y * w;
    const sRow = (y + 1) * stride;
    const pRow = y * stride;
    for (let x = 0; x < w; x++) {
      const val = gray[gRow + x];
      rowSum1 += val;
      rowSum2 += val * val;
      sat1[sRow + x + 1] = sat1[pRow + x + 1] + rowSum1;
      sat2[sRow + x + 1] = sat2[pRow + x + 1] + rowSum2;
    }
  }

  const half = Math.max(3, Math.round((Math.min(w, h) * winPct) / 200));

  for (let y = 0; y < h; y++) {
    const y1 = y - half < 0 ? 0 : y - half;
    const y2 = y + half >= h ? h - 1 : y + half;
    const r1 = y1 * stride;
    const r2 = (y2 + 1) * stride;
    const gRow = y * w;

    for (let x = 0; x < w; x++) {
      const x1 = x - half < 0 ? 0 : x - half;
      const x2 = x + half >= w ? w - 1 : x + half;
      const count = (x2 - x1 + 1) * (y2 - y1 + 1);
      const sum1 = sat1[r2 + x2 + 1] - sat1[r1 + x2 + 1] - sat1[r2 + x1] + sat1[r1 + x1];
      const sum2 = sat2[r2 + x2 + 1] - sat2[r1 + x2 + 1] - sat2[r2 + x1] + sat2[r1 + x1];

      const mean = sum1 / count;
      const variance = Math.max(0, sum2 / count - mean * mean);
      const std = Math.sqrt(variance);
      const thresh = mean * (1 + k * (std / R - 1));
      const v = gray[gRow + x] < thresh ? 0 : 255;

      const p = (gRow + x) * 4;
      data[p] = v;
      data[p + 1] = v;
      data[p + 2] = v;
    }
  }

  return imageData;
}

function applyCLAHE(imageData: ImageData, params: Partial<ClaheParams>): ImageData {
  const { width: w, height: h, data } = imageData;
  const clipFactor = params.clipLimit ?? 2.5;
  const tiles = Math.max(2, Math.min(16, Math.round(params.tiles ?? 8)));
  const sharpen = params.sharpen ?? 50;
  const grayscale = Boolean(params.grayscale);
  const pixelCount = w * h;
  const gray = toLuminance(data, pixelCount);

  const tileW = w / tiles;
  const tileH = h / tiles;
  const luts: Uint8Array[] = new Array(tiles * tiles);

  for (let ty = 0; ty < tiles; ty++) {
    const y0 = Math.floor(ty * tileH);
    const y1 = ty === tiles - 1 ? h : Math.floor((ty + 1) * tileH);
    for (let tx = 0; tx < tiles; tx++) {
      const x0 = Math.floor(tx * tileW);
      const x1 = tx === tiles - 1 ? w : Math.floor((tx + 1) * tileW);

      const hist = new Uint32Array(256);
      let tilePixels = 0;
      for (let y = y0; y < y1; y++) {
        const row = y * w;
        for (let x = x0; x < x1; x++) {
          hist[gray[row + x]]++;
          tilePixels++;
        }
      }

      const clipLimit = Math.max(1, Math.round((clipFactor * tilePixels) / 256));
      let excess = 0;
      for (let i = 0; i < 256; i++) {
        if (hist[i] > clipLimit) {
          excess += hist[i] - clipLimit;
          hist[i] = clipLimit;
        }
      }

      const avgAdd = Math.floor(excess / 256);
      const rem = excess - avgAdd * 256;
      for (let i = 0; i < 256; i++) {
        hist[i] += avgAdd;
      }
      if (rem > 0) {
        const step = Math.max(1, Math.floor(256 / rem));
        let added = 0;
        for (let i = 0; i < 256 && added < rem; i += step) {
          hist[i]++;
          added++;
        }
      }

      const lut = new Uint8Array(256);
      const scale = tilePixels > 0 ? 255 / tilePixels : 0;
      let cdf = 0;
      for (let i = 0; i < 256; i++) {
        cdf += hist[i];
        lut[i] = clamp255(Math.round(cdf * scale));
      }
      luts[ty * tiles + tx] = lut;
    }
  }

  for (let y = 0; y < h; y++) {
    const fy = (y + 0.5) / tileH - 0.5;
    const ty0 = Math.max(0, Math.min(tiles - 1, Math.floor(fy)));
    const ty1 = Math.min(tiles - 1, ty0 + 1);
    const wy = Math.max(0, Math.min(1, fy - ty0));
    const wy0 = 1 - wy;
    const row = y * w;

    for (let x = 0; x < w; x++) {
      const fx = (x + 0.5) / tileW - 0.5;
      const tx0 = Math.max(0, Math.min(tiles - 1, Math.floor(fx)));
      const tx1 = Math.min(tiles - 1, tx0 + 1);
      const wx = Math.max(0, Math.min(1, fx - tx0));
      const wx0 = 1 - wx;

      const g = gray[row + x];
      const v00 = luts[ty0 * tiles + tx0][g];
      const v10 = luts[ty0 * tiles + tx1][g];
      const v01 = luts[ty1 * tiles + tx0][g];
      const v11 = luts[ty1 * tiles + tx1][g];
      const newY = (v00 * wx0 + v10 * wx) * wy0 + (v01 * wx0 + v11 * wx) * wy;

      const p = (row + x) * 4;
      if (grayscale) {
        const lum = clamp255(newY + 0.5);
        data[p] = lum;
        data[p + 1] = lum;
        data[p + 2] = lum;
      } else if (g > 0) {
        const ratio = newY / g;
        data[p] = clamp255(data[p] * ratio + 0.5);
        data[p + 1] = clamp255(data[p + 1] * ratio + 0.5);
        data[p + 2] = clamp255(data[p + 2] * ratio + 0.5);
      } else {
        const lum = clamp255(newY + 0.5);
        data[p] = lum;
        data[p + 1] = lum;
        data[p + 2] = lum;
      }
    }
  }

  if (sharpen > 0) {
    applyUnsharpMask(data, w, h, sharpen);
  }

  return imageData;
}

export function applyScanner(
  imageData: ImageData,
  mode: EnhanceMode,
  params: Record<string, any> = {}
): ImageData {
  switch (mode) {
    case 'clean-doc':
      return applyCleanDoc(imageData, params);
    case 'bradley':
      return applyBradleyRoth(imageData, params);
    case 'sauvola':
      return applySauvola(imageData, params);
    case 'clahe':
      return applyCLAHE(imageData, params);
    default:
      return imageData;
  }
}
