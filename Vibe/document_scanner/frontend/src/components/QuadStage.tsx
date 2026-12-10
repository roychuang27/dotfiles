import { useEffect, useRef, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { clamp01, type Corners, type Point2D, type RotationDeg } from '../lib/types';

interface QuadStageProps {
  imageUrl: string;
  rotation: RotationDeg;
  corners: Corners;
  detecting?: boolean;
  detectMethod?: string;
  onChange: (corners: Corners) => void;
}

const CORNER_LABELS = ['TL', 'TR', 'BR', 'BL'] as const;
const LOUPE_SIZE = 128;
const LOUPE_ZOOM = 3.0;

export function QuadStage({
  imageUrl,
  rotation,
  corners,
  detecting = false,
  detectMethod,
  onChange,
}: QuadStageProps) {
  const outerRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const loupeRef = useRef<HTMLCanvasElement>(null);

  const [imgEl, setImgEl] = useState<HTMLImageElement | null>(null);
  const [availSize, setAvailSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [rotDims, setRotDims] = useState<{ w: number; h: number }>({ w: 1, h: 1 });
  const [draggingIdx, setDraggingIdx] = useState<number | null>(null);
  const [redrawTick, setRedrawTick] = useState(0);

  // Load image element when imageUrl changes
  useEffect(() => {
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (!cancelled) setImgEl(img);
    };
    img.src = imageUrl;
    return () => {
      cancelled = true;
    };
  }, [imageUrl]);

  // Measure available stage space (and re-measure/redraw when returning to a backgrounded tab)
  useEffect(() => {
    const el = outerRef.current;
    if (!el) return;
    const update = () => {
      const rect = el.getBoundingClientRect();
      setAvailSize({
        w: Math.max(0, rect.width - 24),
        h: Math.max(0, rect.height - 24),
      });
    };
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        update();
        setRedrawTick((t) => t + 1);
      }
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      ro.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, []);

  // Draw rotated image onto canvas
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !imgEl) return;

    const natW = imgEl.naturalWidth || 1;
    const natH = imgEl.naturalHeight || 1;
    const swapped = rotation === 90 || rotation === 270;
    const rW = swapped ? natH : natW;
    const rH = swapped ? natW : natH;
    setRotDims({ w: rW, h: rH });

    const maxSide = 1600;
    const scale = Math.min(1, maxSide / Math.max(rW, rH));
    const cW = Math.max(1, Math.round(rW * scale));
    const cH = Math.max(1, Math.round(rH * scale));

    canvas.width = cW;
    canvas.height = cH;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, cW, cH);
    ctx.save();
    ctx.translate(cW / 2, cH / 2);
    ctx.rotate((rotation * Math.PI) / 180);

    const drawW = swapped ? cH : cW;
    const drawH = swapped ? cW : cH;
    ctx.drawImage(imgEl, -drawW / 2, -drawH / 2, drawW, drawH);
    ctx.restore();
  }, [imgEl, rotation, redrawTick]);

  // Compute fitted display dimensions preserving rotated aspect ratio
  let displayW = 0;
  let displayH = 0;
  if (availSize.w > 0 && availSize.h > 0 && rotDims.w > 0 && rotDims.h > 0) {
    const scale = Math.min(availSize.w / rotDims.w, availSize.h / rotDims.h);
    displayW = Math.max(1, Math.floor(rotDims.w * scale));
    displayH = Math.max(1, Math.floor(rotDims.h * scale));
  }

  // Draw zoomed magnifier loupe while dragging a corner handle
  useEffect(() => {
    if (draggingIdx === null) return;
    const src = canvasRef.current;
    const loupe = loupeRef.current;
    if (!src || !loupe || src.width <= 0 || src.height <= 0 || displayW <= 0 || displayH <= 0) return;

    const dpr = window.devicePixelRatio || 1;
    const targetPx = Math.round(LOUPE_SIZE * dpr);
    if (loupe.width !== targetPx || loupe.height !== targetPx) {
      loupe.width = targetPx;
      loupe.height = targetPx;
    }

    const ctx = loupe.getContext('2d');
    if (!ctx) return;

    ctx.save();
    ctx.scale(dpr, dpr);

    // Fill background for corners near image border
    ctx.fillStyle = '#000000';
    ctx.fillRect(0, 0, LOUPE_SIZE, LOUPE_SIZE);

    const [nx, ny] = corners[draggingIdx];
    const cx = nx * src.width;
    const cy = ny * src.height;

    // Map screen zoom factor to source canvas pixels
    const pxPerScreenPxX = src.width / displayW;
    const pxPerScreenPxY = src.height / displayH;
    const sampleW = (LOUPE_SIZE / LOUPE_ZOOM) * pxPerScreenPxX;
    const sampleH = (LOUPE_SIZE / LOUPE_ZOOM) * pxPerScreenPxY;

    const sx = cx - sampleW / 2;
    const sy = cy - sampleH / 2;

    // Clip source rect to valid canvas bounds while preserving exact centering
    const clipX0 = Math.max(0, sx);
    const clipY0 = Math.max(0, sy);
    const clipX1 = Math.min(src.width, sx + sampleW);
    const clipY1 = Math.min(src.height, sy + sampleH);

    if (clipX1 > clipX0 && clipY1 > clipY0) {
      const dx = ((clipX0 - sx) / sampleW) * LOUPE_SIZE;
      const dy = ((clipY0 - sy) / sampleH) * LOUPE_SIZE;
      const dw = ((clipX1 - clipX0) / sampleW) * LOUPE_SIZE;
      const dh = ((clipY1 - clipY0) / sampleH) * LOUPE_SIZE;
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'high';
      ctx.drawImage(src, clipX0, clipY0, clipX1 - clipX0, clipY1 - clipY0, dx, dy, dw, dh);
    }

    // Draw the two adjacent quad edges radiating from the center of the loupe
    const prevIdx = (draggingIdx + 3) % 4;
    const nextIdx = (draggingIdx + 1) % 4;
    const center = LOUPE_SIZE / 2;
    ctx.strokeStyle = 'rgba(97, 212, 255, 0.9)';
    ctx.lineWidth = 2;
    for (const adjIdx of [prevIdx, nextIdx]) {
      const [ax, ay] = corners[adjIdx];
      const vx = ((ax - nx) * src.width / sampleW) * LOUPE_SIZE;
      const vy = ((ay - ny) * src.height / sampleH) * LOUPE_SIZE;
      ctx.beginPath();
      ctx.moveTo(center, center);
      ctx.lineTo(center + vx, center + vy);
      ctx.stroke();
    }

    // Crisp crosshair & center target ring
    ctx.strokeStyle = 'rgba(0, 0, 0, 0.85)';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(center - 14, center);
    ctx.lineTo(center - 5, center);
    ctx.moveTo(center + 5, center);
    ctx.lineTo(center + 14, center);
    ctx.moveTo(center, center - 14);
    ctx.lineTo(center, center - 5);
    ctx.moveTo(center, center + 5);
    ctx.lineTo(center, center + 14);
    ctx.stroke();

    ctx.strokeStyle = '#61d4ff';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(center - 14, center);
    ctx.lineTo(center - 5, center);
    ctx.moveTo(center + 5, center);
    ctx.lineTo(center + 14, center);
    ctx.moveTo(center, center - 14);
    ctx.lineTo(center, center - 5);
    ctx.moveTo(center, center + 5);
    ctx.lineTo(center, center + 14);
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(center, center, 4, 0, Math.PI * 2);
    ctx.strokeStyle = '#000000';
    ctx.lineWidth = 2.5;
    ctx.stroke();
    ctx.strokeStyle = '#e2e2e2';
    ctx.lineWidth = 1.25;
    ctx.stroke();

    ctx.restore();
  }, [draggingIdx, corners, displayW, displayH, imgEl, rotation]);

  const updateCornerFromPointer = (idx: number, clientX: number, clientY: number) => {
    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0 || rect.height <= 0) return;
    const nx = clamp01((clientX - rect.left) / rect.width);
    const ny = clamp01((clientY - rect.top) / rect.height);
    const next: Corners = [
      [...corners[0]] as Point2D,
      [...corners[1]] as Point2D,
      [...corners[2]] as Point2D,
      [...corners[3]] as Point2D,
    ];
    next[idx] = [nx, ny];
    onChange(next);
  };

  const svgPoints = corners
    .map(([x, y]) => `${(x * 1000).toFixed(1)},${(y * 1000).toFixed(1)}`)
    .join(' ');

  const maskPath = `M0,0 H1000 V1000 H0 Z M${corners
    .map(([x, y]) => `${(x * 1000).toFixed(1)},${(y * 1000).toFixed(1)}`)
    .join(' L')} Z`;

  return (
    <div
      ref={outerRef}
      className="relative flex-1 min-h-0 flex items-center justify-center p-3 overflow-hidden select-none"
      style={{
        background: 'radial-gradient(circle at center, #0a0a0a 0%, #000000 100%)',
      }}
    >
      <div
        ref={stageRef}
        className="relative shrink-0 rounded-lg overflow-visible shadow-2xl"
        style={{
          width: displayW || 'auto',
          height: displayH || 'auto',
          opacity: imgEl ? 1 : 0,
        }}
      >
        <canvas
          ref={canvasRef}
          className="block w-full h-full rounded-lg pointer-events-none select-none"
        />

        {/* Quad overlay & outer dim mask */}
        <svg
          className="absolute inset-0 w-full h-full pointer-events-none rounded-lg"
          viewBox="0 0 1000 1000"
          preserveAspectRatio="none"
        >
          <path d={maskPath} fill="rgba(0, 0, 0, 0.58)" fillRule="evenodd" />
          <polygon
            points={svgPoints}
            fill="rgba(97, 212, 255, 0.08)"
            stroke="#61d4ff"
            strokeWidth={2.5}
            vectorEffect="non-scaling-stroke"
          />
          {/* Subtle diagonal guides when dragging */}
          {draggingIdx !== null && (
            <>
              <line
                x1={corners[0][0] * 1000}
                y1={corners[0][1] * 1000}
                x2={corners[2][0] * 1000}
                y2={corners[2][1] * 1000}
                stroke="rgba(97, 212, 255, 0.35)"
                strokeWidth={1}
                strokeDasharray="6 6"
                vectorEffect="non-scaling-stroke"
              />
              <line
                x1={corners[1][0] * 1000}
                y1={corners[1][1] * 1000}
                x2={corners[3][0] * 1000}
                y2={corners[3][1] * 1000}
                stroke="rgba(97, 212, 255, 0.35)"
                strokeWidth={1}
                strokeDasharray="6 6"
                vectorEffect="non-scaling-stroke"
              />
            </>
          )}
        </svg>

        {/* 4 draggable 44px touch-target corner handles */}
        {corners.map(([x, y], idx) => {
          const isDragging = draggingIdx === idx;
          return (
            <button
              key={CORNER_LABELS[idx]}
              type="button"
              aria-label={`Drag ${CORNER_LABELS[idx]} corner`}
              onPointerDown={(e) => {
                e.preventDefault();
                e.currentTarget.setPointerCapture(e.pointerId);
                setDraggingIdx(idx);
                updateCornerFromPointer(idx, e.clientX, e.clientY);
              }}
              onPointerMove={(e) => {
                if (draggingIdx !== idx) return;
                updateCornerFromPointer(idx, e.clientX, e.clientY);
              }}
              onPointerUp={(e) => {
                if (draggingIdx === idx) {
                  setDraggingIdx(null);
                  try {
                    e.currentTarget.releasePointerCapture(e.pointerId);
                  } catch {
                    // ignore
                  }
                }
              }}
              onPointerCancel={() => setDraggingIdx(null)}
              className="absolute w-11 h-11 -translate-x-1/2 -translate-y-1/2 flex items-center justify-center touch-none cursor-grab active:cursor-grabbing focus:outline-none z-10"
              style={{
                left: `${x * 100}%`,
                top: `${y * 100}%`,
              }}
            >
              <span
                className={`w-4 h-4 rounded-full border-2 border-ctp-crust shadow-[0_2px_8px_rgba(0,0,0,0.85)] transition-transform ${
                  isDragging
                    ? 'scale-135 bg-ctp-lavender ring-4 ring-ctp-mauve/35'
                    : 'bg-ctp-mauve hover:scale-115'
                }`}
              />
            </button>
          );
        })}

        {/* Detection method badge */}
        {detectMethod && !detecting && (
          <div className="absolute top-2 left-2 pointer-events-none rounded-full bg-ctp-crust/80 backdrop-blur-xs border border-ctp-surface1 px-2.5 py-0.5 text-[10px] font-medium text-ctp-subtext1">
            {detectMethod}
          </div>
        )}
      </div>

      {/* Magnifier loupe while dragging a corner */}
      {draggingIdx !== null && (
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute top-3 z-30 flex flex-col items-center gap-1 transition-[left,right] duration-75 ${
            corners[draggingIdx][0] < 0.5 ? 'right-3' : 'left-3'
          }`}
        >
          <div
            className="relative rounded-full overflow-hidden border-2 border-ctp-mauve shadow-[0_8px_28px_rgba(0,0,0,0.9)] ring-2 ring-ctp-crust bg-ctp-crust"
            style={{ width: LOUPE_SIZE, height: LOUPE_SIZE }}
          >
            <canvas
              ref={loupeRef}
              className="block w-full h-full"
              style={{ width: LOUPE_SIZE, height: LOUPE_SIZE }}
            />
          </div>
          <span className="rounded-full bg-ctp-crust/90 border border-ctp-surface1 px-2 py-0.5 text-[10px] font-semibold tabular-nums text-ctp-lavender shadow">
            {CORNER_LABELS[draggingIdx]} · {LOUPE_ZOOM.toFixed(0)}×
          </span>
        </div>
      )}

      {/* Detecting overlay */}
      {detecting && (
        <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20 inline-flex items-center gap-1.5 rounded-full bg-ctp-base/90 backdrop-blur-xs border border-ctp-mauve/40 px-3 py-1 text-xs font-medium text-ctp-mauve shadow-lg">
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
          <span>Detecting document edges…</span>
        </div>
      )}
    </div>
  );
}
