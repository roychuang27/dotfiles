import type {
  ClassicalParams,
  Corners,
  DetectResponse,
  HealthResponse,
  NeuralParams,
  PageSize,
  ProcessResult,
  RotationDeg,
  StackType,
} from './types';

async function extractErrorMessage(res: Response): Promise<string> {
  const text = await res.text().catch(() => '');
  if (!text) return `HTTP ${res.status} ${res.statusText}`;
  try {
    const parsed = JSON.parse(text);
    if (typeof parsed?.detail === 'string') return parsed.detail;
    if (typeof parsed?.error === 'string') return parsed.error;
  } catch {
    // ignore JSON parse error
  }
  return text.slice(0, 200);
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch('/api/health');
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return res.json();
}

export async function detectCorners(
  file: File,
  rotation: RotationDeg
): Promise<DetectResponse> {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('rotation', String(rotation));

  const res = await fetch('/api/detect', {
    method: 'POST',
    body: fd,
  });
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return res.json();
}

export interface ProcessPageOptions {
  file: File;
  stack: StackType;
  autoCrop: boolean;
  corners?: Corners;
  rotation: RotationDeg;
  classical: ClassicalParams;
  neural: NeuralParams;
  jpegQuality?: number;
  signal?: AbortSignal;
}

export async function processPage(opts: ProcessPageOptions): Promise<ProcessResult> {
  const fd = new FormData();
  fd.append('file', opts.file);
  fd.append('stack', opts.stack);
  fd.append('auto_crop', opts.autoCrop ? 'true' : 'false');
  if (opts.corners) {
    fd.append('corners', JSON.stringify(opts.corners));
  }
  fd.append('rotation', String(opts.rotation));

  // Classical params
  fd.append('mode', opts.classical.mode);
  fd.append('light_balance', String(opts.classical.lightBalance));
  fd.append('shadow_strength', String(opts.classical.shadowStrength));
  fd.append('contrast', String(opts.classical.contrast));
  fd.append('sharpen', String(opts.classical.sharpen));

  // Neural params
  fd.append('dewarp', opts.neural.dewarp ? 'true' : 'false');
  fd.append('unshadow', opts.neural.unshadow ? 'true' : 'false');
  fd.append('flatten_lighting', opts.neural.flattenLighting ? 'true' : 'false');
  fd.append('deblur', opts.neural.deblur);
  fd.append('polish_white', opts.neural.polishWhite ? 'true' : 'false');

  fd.append('jpeg_quality', String(opts.jpegQuality ?? 92));

  const res = await fetch('/api/process', {
    method: 'POST',
    body: fd,
    cache: 'no-store',
    signal: opts.signal,
  });
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);

  const elapsedHeader = parseFloat(res.headers.get('X-Elapsed-Ms') || '0');
  const outW = parseInt(res.headers.get('X-Output-Width') || '0', 10);
  const outH = parseInt(res.headers.get('X-Output-Height') || '0', 10);

  return {
    blob,
    url,
    elapsedMs: Number.isFinite(elapsedHeader) ? elapsedHeader : 0,
    width: Number.isFinite(outW) ? outW : 0,
    height: Number.isFinite(outH) ? outH : 0,
    stack: res.headers.get('X-Stack') || opts.stack,
    steps: res.headers.get('X-Steps') || '',
    detectMethod: res.headers.get('X-Detect-Method') || '',
    cornersUsed: res.headers.get('X-Corners-Used') || '',
  };
}

export async function exportPdf(
  blobs: Blob[],
  options: { pageSize: PageSize; jpegQuality: number; filename: string }
): Promise<Blob> {
  const fd = new FormData();
  blobs.forEach((blob, idx) => {
    fd.append('files', blob, `page_${idx + 1}.jpg`);
  });
  fd.append('page_size', options.pageSize);
  fd.append('jpeg_quality', String(options.jpegQuality));
  fd.append('filename', options.filename);

  const res = await fetch('/api/pdf', {
    method: 'POST',
    body: fd,
  });
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return res.blob();
}
