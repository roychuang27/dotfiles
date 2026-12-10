import { applyScanner, type EnhanceMode, type EnhanceParamsMap } from './scanner';

export type OutputFormat = 'image/png' | 'image/jpeg' | 'image/webp';

export interface NormCrop {
  x: number; // 0..1
  y: number; // 0..1
  w: number; // 0..1
  h: number; // 0..1
}

export interface CompressSettings {
  format: OutputFormat;
  quality: number; // 0.1..1.0
  maxDim: number;  // 0 = Original
  optimizePng: boolean;
}

export interface OutputDims {
  rotW: number;
  rotH: number;
  cropW: number;
  cropH: number;
  outW: number;
  outH: number;
  scaled: boolean;
}

export interface RenderBlobResult {
  blob: Blob;
  outW: number;
  outH: number;
  cropW: number;
  cropH: number;
  scaled: boolean;
  format: string;
  quality: number | undefined;
  renderMs: number;
}

export const PREVIEW_MAX_DIM = 1400;

export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B';
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatLabel(mime: string): string {
  if (mime === 'image/jpeg') return 'JPEG';
  if (mime === 'image/webp') return 'WebP';
  return 'PNG';
}

export function formatExt(mime: string): string {
  if (mime === 'image/jpeg') return 'jpg';
  if (mime === 'image/webp') return 'webp';
  return 'png';
}

export function getTotalRadians(rot90: number, fineAngle: number): number {
  return ((rot90 + fineAngle) * Math.PI) / 180;
}

export function getRotatedDims(img: HTMLImageElement, rot90: number, fineAngle: number): { rotW: number; rotH: number } {
  const theta = getTotalRadians(rot90, fineAngle);
  const cos = Math.abs(Math.cos(theta));
  const sin = Math.abs(Math.sin(theta));
  const iw = img.naturalWidth;
  const ih = img.naturalHeight;
  return {
    rotW: iw * cos + ih * sin,
    rotH: iw * sin + ih * cos,
  };
}

export function getOutputDims(
  img: HTMLImageElement,
  rot90: number,
  fineAngle: number,
  crop: NormCrop,
  maxDim: number
): OutputDims {
  const { rotW, rotH } = getRotatedDims(img, rot90, fineAngle);
  const cropW = Math.max(1, Math.round(crop.w * rotW));
  const cropH = Math.max(1, Math.round(crop.h * rotH));
  let outW = cropW;
  let outH = cropH;
  let scaled = false;

  if (maxDim > 0 && Math.max(cropW, cropH) > maxDim) {
    const factor = maxDim / Math.max(cropW, cropH);
    outW = Math.max(1, Math.round(cropW * factor));
    outH = Math.max(1, Math.round(cropH * factor));
    scaled = true;
  }

  return { rotW, rotH, cropW, cropH, outW, outH, scaled };
}

/**
 * Renders the full rotated & flipped image onto an offscreen canvas (capped at maxDim).
 * Used as the backdrop inside the interactive Crop stage.
 */
export function renderTransformedCanvas(
  img: HTMLImageElement,
  rot90: number,
  fineAngle: number,
  flipH: boolean,
  flipV: boolean,
  maxDim = PREVIEW_MAX_DIM
): HTMLCanvasElement {
  const { rotW, rotH } = getRotatedDims(img, rot90, fineAngle);
  const scale = Math.min(1, maxDim / Math.max(rotW, rotH));
  const w = Math.max(1, Math.round(rotW * scale));
  const h = Math.max(1, Math.round(rotH * scale));

  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d')!;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';

  ctx.save();
  ctx.translate(w / 2, h / 2);
  ctx.scale(flipH ? -1 : 1, flipV ? -1 : 1);
  ctx.rotate(getTotalRadians(rot90, fineAngle));
  const iw = img.naturalWidth * scale;
  const ih = img.naturalHeight * scale;
  ctx.drawImage(img, -iw / 2, -ih / 2, iw, ih);
  ctx.restore();

  return c;
}

/**
 * Renders the EXACT cropped, rotated & flipped image onto an offscreen canvas (capped at maxDim).
 * Used for the Cropped Preview stage AND as the WYSIWYG input to scanner filters!
 */
export function renderCroppedPreviewCanvas(
  img: HTMLImageElement,
  rot90: number,
  fineAngle: number,
  flipH: boolean,
  flipV: boolean,
  crop: NormCrop,
  fillWhite: boolean,
  maxDim = PREVIEW_MAX_DIM
): HTMLCanvasElement {
  const { rotW, rotH } = getRotatedDims(img, rot90, fineAngle);
  const cropW = Math.max(1, Math.round(crop.w * rotW));
  const cropH = Math.max(1, Math.round(crop.h * rotH));
  const scale = Math.min(1, maxDim / Math.max(cropW, cropH));
  const outW = Math.max(1, Math.round(cropW * scale));
  const outH = Math.max(1, Math.round(cropH * scale));

  const c = document.createElement('canvas');
  c.width = outW;
  c.height = outH;
  const ctx = c.getContext('2d', { willReadFrequently: true })!;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';

  if (fillWhite) {
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, outW, outH);
  }

  ctx.save();
  ctx.scale(outW / cropW, outH / cropH);
  ctx.translate(-crop.x * rotW + rotW / 2, -crop.y * rotH + rotH / 2);
  ctx.scale(flipH ? -1 : 1, flipV ? -1 : 1);
  ctx.rotate(getTotalRadians(rot90, fineAngle));
  ctx.drawImage(
    img,
    -img.naturalWidth / 2,
    -img.naturalHeight / 2,
    img.naturalWidth,
    img.naturalHeight
  );
  ctx.restore();

  return c;
}

/**
 * Applies the selected document scanner algorithm to a cloned copy of srcCanvas.
 */
export function applyEnhanceToCanvas(
  srcCanvas: HTMLCanvasElement,
  mode: EnhanceMode,
  params: EnhanceParamsMap
): { canvas: HTMLCanvasElement; ms: number } {
  if (mode === 'none') {
    return { canvas: srcCanvas, ms: 0 };
  }
  const t0 = performance.now();
  const w = srcCanvas.width;
  const h = srcCanvas.height;
  const srcCtx = srcCanvas.getContext('2d', { willReadFrequently: true })!;
  const imgData = srcCtx.getImageData(0, 0, w, h);

  applyScanner(imgData, mode, params[mode]);

  const out = document.createElement('canvas');
  out.width = w;
  out.height = h;
  out.getContext('2d')!.putImageData(imgData, 0, 0);

  return { canvas: out, ms: performance.now() - t0 };
}

export function renderOutputBlob(
  img: HTMLImageElement,
  opts: {
    rot90: number;
    fineAngle: number;
    flipH: boolean;
    flipV: boolean;
    crop: NormCrop;
    enhanceMode: EnhanceMode;
    enhanceParams: EnhanceParamsMap;
    compress: CompressSettings;
  }
): Promise<RenderBlobResult> {
  return new Promise((resolve, reject) => {
    const t0 = performance.now();
    const { rotW, rotH, cropW, cropH, outW, outH, scaled } = getOutputDims(
      img,
      opts.rot90,
      opts.fineAngle,
      opts.crop,
      opts.compress.maxDim
    );
    const scaleFactor = outW / cropW;

    const out = document.createElement('canvas');
    out.width = outW;
    out.height = outH;
    const octx = out.getContext('2d', { willReadFrequently: true })!;
    octx.imageSmoothingEnabled = true;
    octx.imageSmoothingQuality = 'high';

    if (opts.compress.format === 'image/jpeg' || opts.enhanceMode !== 'none') {
      octx.fillStyle = '#ffffff';
      octx.fillRect(0, 0, outW, outH);
    }

    octx.save();
    octx.scale(scaleFactor, scaleFactor);
    octx.translate(-opts.crop.x * rotW + rotW / 2, -opts.crop.y * rotH + rotH / 2);
    octx.scale(opts.flipH ? -1 : 1, opts.flipV ? -1 : 1);
    octx.rotate(getTotalRadians(opts.rot90, opts.fineAngle));
    octx.drawImage(
      img,
      -img.naturalWidth / 2,
      -img.naturalHeight / 2,
      img.naturalWidth,
      img.naturalHeight
    );
    octx.restore();

    if (opts.enhanceMode !== 'none') {
      const imgData = octx.getImageData(0, 0, outW, outH);
      applyScanner(imgData, opts.enhanceMode, opts.enhanceParams[opts.enhanceMode]);
      octx.putImageData(imgData, 0, 0);
    }

    const fmt = opts.compress.format;
    const quality = fmt === 'image/png' ? undefined : opts.compress.quality;

    out.toBlob(
      (blob) => {
        if (!blob) return reject(new Error(`Failed to encode ${formatLabel(fmt)}`));
        resolve({
          blob,
          outW,
          outH,
          cropW,
          cropH,
          scaled,
          format: blob.type || fmt,
          quality,
          renderMs: performance.now() - t0,
        });
      },
      fmt,
      quality
    );
  });
}

export interface UploadResponse {
  ok: boolean;
  status: number;
  data: any;
  text: string;
  elapsedMs: number;
}

export function uploadBlobWithProgress(
  blob: Blob,
  headers: Record<string, string | number | undefined>,
  callbacks: {
    onProgress?: (info: {
      loaded: number;
      total: number;
      percent: number;
      speedBps: number;
      elapsedMs: number;
    }) => void;
    onUploadComplete?: (info: { elapsedMs: number }) => void;
  }
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const t0 = performance.now();

    xhr.open('POST', '/upload', true);
    xhr.setRequestHeader('Accept', 'application/json');
    xhr.setRequestHeader('Content-Type', blob.type || 'application/octet-stream');
    for (const [k, v] of Object.entries(headers)) {
      if (v !== undefined && v !== null && v !== '') {
        xhr.setRequestHeader(k, String(v));
      }
    }

    xhr.upload.onprogress = (ev) => {
      if (!ev.lengthComputable) return;
      const elapsedSec = Math.max((performance.now() - t0) / 1000, 0.001);
      const speedBps = ev.loaded / elapsedSec;
      const percent = ev.total > 0 ? (ev.loaded / ev.total) * 100 : 0;
      callbacks.onProgress?.({
        loaded: ev.loaded,
        total: ev.total,
        percent,
        speedBps,
        elapsedMs: performance.now() - t0,
      });
    };

    xhr.upload.onload = () => {
      callbacks.onUploadComplete?.({ elapsedMs: performance.now() - t0 });
    };

    xhr.onload = () => {
      const elapsedMs = performance.now() - t0;
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      resolve({
        ok: xhr.status >= 200 && xhr.status < 300,
        status: xhr.status,
        data,
        text: xhr.responseText,
        elapsedMs,
      });
    };

    xhr.onerror = () => reject(new Error('Network error while uploading'));
    xhr.onabort = () => reject(new Error('Upload aborted'));
    xhr.send(blob);
  });
}
