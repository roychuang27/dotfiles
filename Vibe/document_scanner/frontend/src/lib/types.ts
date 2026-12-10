export type Point2D = [number, number];
export type Corners = [Point2D, Point2D, Point2D, Point2D]; // [TL, TR, BR, BL]
export type RotationDeg = 0 | 90 | 180 | 270;

export type StackType = 'classical' | 'neural';
export type ClassicalMode = 'magic' | 'grayscale' | 'bw' | 'raw';
export type DeblurMode = 'none' | 'bilateral' | 'nafdpm';
export type PageSize = 'fit' | 'a4' | 'letter';
export type EditorTab = 'corners' | 'stack' | 'compare' | 'pdf';

export interface ClassicalParams {
  mode: ClassicalMode;
  lightBalance: number;
  shadowStrength: number;
  contrast: number;
  sharpen: number;
}

export interface NeuralParams {
  dewarp: boolean;
  unshadow: boolean;
  flattenLighting: boolean;
  deblur: DeblurMode;
  polishWhite: boolean;
}

export interface HealthResponse {
  status: string;
  stacks: {
    classical: { available: boolean };
    neural: { available: boolean; loaded: boolean };
  };
  detector: {
    docaligner: boolean;
    opencv: boolean;
  };
  gpu: boolean;
}

export interface DetectResponse {
  width: number;
  height: number;
  corners: Corners;
  method: string;
  elapsed_ms: number;
}

export interface ProcessResult {
  blob: Blob;
  url: string;
  elapsedMs: number;
  width: number;
  height: number;
  stack: string;
  steps: string;
  detectMethod: string;
  cornersUsed: string;
}

export interface PageItem {
  id: string;
  file: File;
  name: string;
  originalUrl: string;
  width: number;
  height: number;
  rotation: RotationDeg;
  corners: Corners;
  autoCrop: boolean;
  cornersReady?: boolean;
  detectFailed?: boolean;
  detectMethod?: string;
  detectMs?: number;
  detecting?: boolean;
  processing?: boolean;
  processed?: ProcessResult;
  stale?: boolean;
}

export const FULL_FRAME_CORNERS: Corners = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
];

export const DEFAULT_CLASSICAL_PARAMS: ClassicalParams = {
  mode: 'magic',
  lightBalance: 0.9,
  shadowStrength: 0.85,
  contrast: 1.15,
  sharpen: 0.6,
};

export const DEFAULT_NEURAL_PARAMS: NeuralParams = {
  dewarp: true,
  unshadow: true,
  flattenLighting: true,
  deblur: 'none',
  polishWhite: true,
};

export function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v));
}

export function rotateCorners(corners: Corners, delta: 1 | -1): Corners {
  const [tl, tr, br, bl] = corners;
  if (delta === 1) {
    const rot = ([x, y]: Point2D): Point2D => [clamp01(1 - y), clamp01(x)];
    return [rot(bl), rot(tl), rot(tr), rot(br)];
  }
  const rot = ([x, y]: Point2D): Point2D => [clamp01(y), clamp01(1 - x)];
  return [rot(tr), rot(br), rot(bl), rot(tl)];
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
