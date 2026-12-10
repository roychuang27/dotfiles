import { useEffect, useMemo, useRef, useState } from 'react';
import { Crop, Eye, RotateCcw, ZoomIn } from 'lucide-react';
import { clamp } from '../lib/imagePipeline';

interface PreviewStageProps {
  previewCanvas: HTMLCanvasElement | null;
  originalCanvas: HTMLCanvasElement | null;
  outputW: number;
  outputH: number;
  hasEnhance: boolean;
  enhanceLabel: string;
  showEditCropButton: boolean;
  onEditCrop: () => void;
}

interface Point {
  x: number;
  y: number;
}

export function PreviewStage({
  previewCanvas,
  originalCanvas,
  outputW,
  outputH,
  hasEnhance,
  enhanceLabel,
  showEditCropButton,
  onEditCrop,
}: PreviewStageProps) {
  const stageRef = useRef<HTMLDivElement>(null);
  const displayCanvasRef = useRef<HTMLCanvasElement>(null);

  const [comparingOriginal, setComparingOriginal] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Point>({ x: 0, y: 0 });
  const [stageSize, setStageSize] = useState({ width: 0, height: 0 });

  // Multi-touch pinch & pan state
  const pointersRef = useRef<Map<number, Point>>(new Map());
  const pinchStartRef = useRef<{ dist: number; zoom: number } | null>(null);
  const panStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const lastTapRef = useRef<number>(0);

  const activeCanvas = comparingOriginal && originalCanvas ? originalCanvas : previewCanvas;

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const update = () => {
      const rect = el.getBoundingClientRect();
      setStageSize({ width: rect.width, height: rect.height });
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const fitted = useMemo(() => {
    if (!activeCanvas || stageSize.width <= 0 || stageSize.height <= 0) {
      return { width: 0, height: 0 };
    }
    const padX = stageSize.width < 500 ? 16 : 32;
    const padY = stageSize.width < 500 ? 20 : 32;
    const availW = Math.max(80, stageSize.width - padX * 2);
    const availH = Math.max(80, stageSize.height - padY * 2);
    const scale = Math.min(availW / activeCanvas.width, availH / activeCanvas.height);
    return {
      width: Math.max(1, Math.floor(activeCanvas.width * scale)),
      height: Math.max(1, Math.floor(activeCanvas.height * scale)),
    };
  }, [activeCanvas, stageSize]);

  // Reset compare if enhance is turned off
  useEffect(() => {
    if (!hasEnhance) setComparingOriginal(false);
  }, [hasEnhance]);

  // Reset zoom/pan if the cropped aspect ratio changes dramatically
  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, [outputW, outputH]);

  // Paint activeCanvas into the visible <canvas>
  useEffect(() => {
    const target = displayCanvasRef.current;
    if (!target || !activeCanvas) return;
    if (target.width !== activeCanvas.width || target.height !== activeCanvas.height) {
      target.width = activeCanvas.width;
      target.height = activeCanvas.height;
    }
    const ctx = target.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, target.width, target.height);
    ctx.drawImage(activeCanvas, 0, 0);
  }, [activeCanvas]);

  const resetZoom = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    // Ignore clicks on floating HUD buttons
    if ((e.target as HTMLElement).closest('button')) return;

    const el = stageRef.current;
    if (!el) return;
    el.setPointerCapture(e.pointerId);
    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointersRef.current.size === 2) {
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
      pinchStartRef.current = { dist: Math.max(1, dist), zoom };
      panStartRef.current = null;
    } else if (pointersRef.current.size === 1) {
      // Detect double-tap to toggle zoom
      const now = Date.now();
      if (now - lastTapRef.current < 280) {
        lastTapRef.current = 0;
        if (zoom > 1.05) {
          resetZoom();
        } else {
          setZoom(2.5);
          setPan({ x: 0, y: 0 });
        }
        return;
      }
      lastTapRef.current = now;

      if (zoom > 1.02) {
        panStartRef.current = {
          x: e.clientX,
          y: e.clientY,
          panX: pan.x,
          panY: pan.y,
        };
      }
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!pointersRef.current.has(e.pointerId)) return;
    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointersRef.current.size === 2 && pinchStartRef.current) {
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
      const nextZoom = clamp(pinchStartRef.current.zoom * (dist / pinchStartRef.current.dist), 1, 5);
      setZoom(nextZoom);
      if (nextZoom <= 1.02) setPan({ x: 0, y: 0 });
    } else if (pointersRef.current.size === 1 && panStartRef.current && zoom > 1.02) {
      const dx = e.clientX - panStartRef.current.x;
      const dy = e.clientY - panStartRef.current.y;
      setPan({
        x: panStartRef.current.panX + dx,
        y: panStartRef.current.panY + dy,
      });
    }
  };

  const handlePointerUpOrCancel = (e: React.PointerEvent<HTMLDivElement>) => {
    pointersRef.current.delete(e.pointerId);
    if (pointersRef.current.size < 2) {
      pinchStartRef.current = null;
    }
    if (pointersRef.current.size === 0) {
      panStartRef.current = null;
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    const nextZoom = clamp(zoom * factor, 1, 5);
    setZoom(nextZoom);
    if (nextZoom <= 1.02) setPan({ x: 0, y: 0 });
  };

  const startCompare = (e: React.SyntheticEvent) => {
    if (!hasEnhance) return;
    e.stopPropagation();
    setComparingOriginal(true);
  };

  const stopCompare = () => {
    setComparingOriginal(false);
  };

  return (
    <div
      ref={stageRef}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUpOrCancel}
      onPointerCancel={handlePointerUpOrCancel}
      onWheel={handleWheel}
      className="relative flex-1 min-h-0 w-full flex items-center justify-center overflow-hidden touch-none select-none p-3 sm:p-5"
      style={{
        background: 'radial-gradient(circle at center, #131313 0%, #000000 100%)',
      }}
    >
      {/* Top-left status pills */}
      <div className="pointer-events-none absolute top-2.5 left-3 z-10 flex flex-wrap items-center gap-1.5">
        <span className="rounded-full bg-ctp-base/85 backdrop-blur-md border border-ctp-surface1/80 px-2.5 py-1 text-[11px] font-medium tabular-nums text-ctp-subtext1 shadow-sm">
          {outputW} × {outputH} px
        </span>
        {hasEnhance && (
          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold shadow-sm backdrop-blur-md border ${
              comparingOriginal
                ? 'bg-ctp-peach text-ctp-crust border-ctp-peach'
                : 'bg-ctp-base/85 text-ctp-teal border-ctp-teal/40'
            }`}
          >
            {comparingOriginal ? 'Original' : enhanceLabel}
          </span>
        )}
      </div>

      {/* Top-right Edit Crop / Reset Zoom quick buttons */}
      <div className="absolute top-2.5 right-3 z-10 flex items-center gap-1.5">
        {zoom > 1.05 && (
          <button
            type="button"
            onClick={resetZoom}
            className="inline-flex items-center gap-1 rounded-full bg-ctp-base/90 backdrop-blur-md border border-ctp-surface1 px-2.5 py-1 text-[11px] font-medium tabular-nums text-ctp-text hover:bg-ctp-surface0 active:scale-95 transition cursor-pointer"
            title="Reset zoom"
          >
            <RotateCcw className="w-3 h-3" />
            <span>{Math.round(zoom * 100)}%</span>
          </button>
        )}
        {showEditCropButton && (
          <button
            type="button"
            onClick={onEditCrop}
            className="inline-flex items-center gap-1.5 rounded-full bg-ctp-base/90 backdrop-blur-md border border-ctp-surface1 px-3 py-1.5 text-xs font-medium text-ctp-text hover:bg-ctp-surface0 active:scale-95 transition cursor-pointer shadow-sm"
          >
            <Crop className="w-3.5 h-3.5 text-ctp-mauve" />
            <span>Edit Crop</span>
          </button>
        )}
      </div>

      {/* Cropped & Enhanced Preview Canvas */}
      <div
        className="w-full h-full flex items-center justify-center transition-transform duration-75 ease-out will-change-transform"
        style={{
          transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
        }}
      >
        <canvas
          ref={displayCanvasRef}
          style={
            fitted.width > 0 && fitted.height > 0
              ? { width: `${fitted.width}px`, height: `${fitted.height}px` }
              : undefined
          }
          className="block rounded-lg shadow-2xl ring-1 ring-ctp-surface1/60"
        />
      </div>

      {/* Bottom HUD: Zoom hint & Hold-to-Compare Original */}
      <div className="absolute bottom-3 left-3 right-3 z-10 flex items-center justify-between pointer-events-none">
        {zoom <= 1.05 ? (
          <span className="hidden sm:inline-flex items-center gap-1 rounded-full bg-ctp-base/75 backdrop-blur-md border border-ctp-surface1/60 px-2.5 py-1 text-[11px] text-ctp-subtext0">
            <ZoomIn className="w-3 h-3" />
            Double-tap or pinch to zoom
          </span>
        ) : (
          <span />
        )}

        {hasEnhance && (
          <button
            type="button"
            onPointerDown={startCompare}
            onPointerUp={stopCompare}
            onPointerCancel={stopCompare}
            onPointerLeave={stopCompare}
            onBlur={stopCompare}
            className={`pointer-events-auto ml-auto inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold shadow-lg transition select-none cursor-pointer ${
              comparingOriginal
                ? 'bg-ctp-peach text-ctp-crust scale-95'
                : 'bg-ctp-base/90 backdrop-blur-md text-ctp-text border border-ctp-surface1 hover:bg-ctp-surface0'
            }`}
            title="Press and hold to compare original cropped image"
          >
            <Eye className="w-3.5 h-3.5" />
            <span>{comparingOriginal ? 'Showing Original' : 'Hold: Original'}</span>
          </button>
        )}
      </div>
    </div>
  );
}
