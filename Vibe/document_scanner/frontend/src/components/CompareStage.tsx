import { useCallback, useEffect, useRef, useState } from 'react';
import { Columns2, Download, Eye, Loader2, Sparkles, ZoomIn, ZoomOut } from 'lucide-react';
import type { PageItem, RotationDeg } from '../lib/types';

interface CompareStageProps {
  page: PageItem;
  stackLabel: string;
  onProcessNow: () => void;
  onDownloadJpg: () => void;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 5;
const DOUBLE_TAP_ZOOM = 2.5;
const ZOOM_STEP = 1.4;

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

function RotatedOriginalCanvas({
  imageUrl,
  rotation,
  className = '',
}: {
  imageUrl: string;
  rotation: RotationDeg;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (cancelled) return;
      const canvas = canvasRef.current;
      if (!canvas) return;
      const natW = img.naturalWidth || 1;
      const natH = img.naturalHeight || 1;
      const swapped = rotation === 90 || rotation === 270;
      const rW = swapped ? natH : natW;
      const rH = swapped ? natW : natH;
      const scale = Math.min(1, 2000 / Math.max(rW, rH));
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
      ctx.drawImage(img, -drawW / 2, -drawH / 2, drawW, drawH);
      ctx.restore();
    };
    img.src = imageUrl;
    return () => {
      cancelled = true;
    };
  }, [imageUrl, rotation]);

  return <canvas ref={canvasRef} className={className} />;
}

export function CompareStage({
  page,
  stackLabel,
  onProcessNow,
  onDownloadJpg,
}: CompareStageProps) {
  const [holdOriginal, setHoldOriginal] = useState(false);
  const [splitMode, setSplitMode] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);

  const viewportRef = useRef<HTMLDivElement>(null);
  const zoomRef = useRef(zoom);
  const panRef = useRef(pan);
  zoomRef.current = zoom;
  panRef.current = pan;

  const pointersRef = useRef<Map<number, { x: number; y: number }>>(new Map());
  const dragStartRef = useRef<{
    x: number;
    y: number;
    panX: number;
    panY: number;
    moved: boolean;
  } | null>(null);
  const pinchStartRef = useRef<{
    dist: number;
    midX: number;
    midY: number;
    zoom: number;
    panX: number;
    panY: number;
  } | null>(null);
  const lastTapRef = useRef<{ time: number; x: number; y: number } | null>(null);
  const didDoubleTapRef = useRef(false);

  const processed = page.processed;

  // Reset zoom/pan when switching pages or toggling split mode
  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    pointersRef.current.clear();
    dragStartRef.current = null;
    pinchStartRef.current = null;
    setIsDragging(false);
  }, [page.id, splitMode]);

  const clampPan = useCallback(
    (x: number, y: number, targetZoom: number, rect?: DOMRect | null) => {
      if (targetZoom <= 1) return { x: 0, y: 0 };
      const r = rect ?? viewportRef.current?.getBoundingClientRect();
      if (!r) return { x, y };
      // In split mode each pane is half the viewport width
      const effW = splitMode ? r.width / 2 : r.width;
      const effH = r.height;
      const maxX = ((targetZoom - 1) * effW) / 2;
      const maxY = ((targetZoom - 1) * effH) / 2;
      return {
        x: clamp(x, -maxX, maxX),
        y: clamp(y, -maxY, maxY),
      };
    },
    [splitMode]
  );

  const zoomAtPoint = useCallback(
    (nextZoomRaw: number, clientX?: number, clientY?: number) => {
      const nextZoom = clamp(nextZoomRaw, MIN_ZOOM, MAX_ZOOM);
      const oldZoom = zoomRef.current;
      const oldPan = panRef.current;

      if (nextZoom <= 1.01) {
        setZoom(1);
        setPan({ x: 0, y: 0 });
        return;
      }

      const rect = viewportRef.current?.getBoundingClientRect();
      if (rect && clientX !== undefined && clientY !== undefined) {
        // Compute focal offset relative to the active pane center
        let cx = rect.left + rect.width / 2;
        if (splitMode) {
          const inRightPane = clientX > rect.left + rect.width / 2;
          cx = rect.left + (inRightPane ? rect.width * 0.75 : rect.width * 0.25);
        }
        const cy = rect.top + rect.height / 2;
        const dx = clientX - cx;
        const dy = clientY - cy;
        const ratio = nextZoom / oldZoom;
        const nextPan = clampPan(
          dx - (dx - oldPan.x) * ratio,
          dy - (dy - oldPan.y) * ratio,
          nextZoom,
          rect
        );
        setZoom(nextZoom);
        setPan(nextPan);
      } else {
        const ratio = nextZoom / oldZoom;
        const nextPan = clampPan(oldPan.x * ratio, oldPan.y * ratio, nextZoom, rect);
        setZoom(nextZoom);
        setPan(nextPan);
      }
    },
    [clampPan, splitMode]
  );

  const resetZoom = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  // Non-passive wheel listener for smooth desktop scroll / trackpad pinch zoom
  useEffect(() => {
    const el = viewportRef.current;
    if (!el || !processed) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const factor = e.ctrlKey
        ? Math.exp(-e.deltaY * 0.01)
        : e.deltaY < 0
          ? 1.18
          : 1 / 1.18;
      zoomAtPoint(zoomRef.current * factor, e.clientX, e.clientY);
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [processed, zoomAtPoint]);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    // Ignore interactions starting on overlay buttons
    if ((e.target as HTMLElement).closest('button')) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointersRef.current.size === 1) {
      didDoubleTapRef.current = false;
      const now = Date.now();
      const last = lastTapRef.current;
      if (
        last &&
        now - last.time < 300 &&
        Math.hypot(e.clientX - last.x, e.clientY - last.y) < 32
      ) {
        didDoubleTapRef.current = true;
        lastTapRef.current = null;
        if (zoomRef.current > 1.05) {
          resetZoom();
        } else {
          zoomAtPoint(DOUBLE_TAP_ZOOM, e.clientX, e.clientY);
        }
        dragStartRef.current = null;
        return;
      }

      dragStartRef.current = {
        x: e.clientX,
        y: e.clientY,
        panX: panRef.current.x,
        panY: panRef.current.y,
        moved: false,
      };
      if (zoomRef.current > 1) {
        setIsDragging(true);
      }
    } else if (pointersRef.current.size === 2) {
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.max(1, Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y));
      pinchStartRef.current = {
        dist,
        midX: (pts[0].x + pts[1].x) / 2,
        midY: (pts[0].y + pts[1].y) / 2,
        zoom: zoomRef.current,
        panX: panRef.current.x,
        panY: panRef.current.y,
      };
      dragStartRef.current = null;
      lastTapRef.current = null;
      setIsDragging(true);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!pointersRef.current.has(e.pointerId)) return;
    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointersRef.current.size === 2 && pinchStartRef.current) {
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.max(1, Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y));
      const midX = (pts[0].x + pts[1].x) / 2;
      const midY = (pts[0].y + pts[1].y) / 2;
      const start = pinchStartRef.current;
      const nextZoom = clamp(start.zoom * (dist / start.dist), MIN_ZOOM, MAX_ZOOM);

      if (nextZoom <= 1.01) {
        setZoom(1);
        setPan({ x: 0, y: 0 });
        return;
      }

      const rect = viewportRef.current?.getBoundingClientRect();
      if (rect) {
        let cx = rect.left + rect.width / 2;
        if (splitMode) {
          const inRightPane = start.midX > rect.left + rect.width / 2;
          cx = rect.left + (inRightPane ? rect.width * 0.75 : rect.width * 0.25);
        }
        const cy = rect.top + rect.height / 2;
        const s0x = start.midX - cx;
        const s0y = start.midY - cy;
        const s1x = midX - cx;
        const s1y = midY - cy;
        const ratio = nextZoom / start.zoom;
        const nextPan = clampPan(
          s1x - (s0x - start.panX) * ratio,
          s1y - (s0y - start.panY) * ratio,
          nextZoom,
          rect
        );
        setZoom(nextZoom);
        setPan(nextPan);
      }
    } else if (pointersRef.current.size === 1 && dragStartRef.current) {
      const dx = e.clientX - dragStartRef.current.x;
      const dy = e.clientY - dragStartRef.current.y;
      if (Math.hypot(dx, dy) > 4) {
        dragStartRef.current.moved = true;
      }
      if (zoomRef.current > 1) {
        const nextPan = clampPan(
          dragStartRef.current.panX + dx,
          dragStartRef.current.panY + dy,
          zoomRef.current
        );
        setPan(nextPan);
      }
    }
  };

  const handlePointerEnd = (e: React.PointerEvent<HTMLDivElement>) => {
    pointersRef.current.delete(e.pointerId);
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore
    }

    if (pointersRef.current.size < 2) {
      pinchStartRef.current = null;
    }

    if (pointersRef.current.size === 1) {
      const remaining = Array.from(pointersRef.current.values())[0];
      dragStartRef.current = {
        x: remaining.x,
        y: remaining.y,
        panX: panRef.current.x,
        panY: panRef.current.y,
        moved: true,
      };
    } else if (pointersRef.current.size === 0) {
      if (
        e.type === 'pointerup' &&
        !didDoubleTapRef.current &&
        dragStartRef.current &&
        !dragStartRef.current.moved
      ) {
        lastTapRef.current = { time: Date.now(), x: e.clientX, y: e.clientY };
      }
      dragStartRef.current = null;
      setIsDragging(false);
    }
  };

  const transformStyle: React.CSSProperties = {
    transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
    transformOrigin: 'center center',
    transition: isDragging ? 'none' : 'transform 120ms ease-out',
    willChange: zoom > 1 ? 'transform' : undefined,
  };

  return (
    <div
      className="relative flex-1 min-h-0 flex flex-col items-center justify-center p-2 sm:p-3 overflow-hidden"
      style={{
        background: 'radial-gradient(circle at center, #0a0a0a 0%, #000000 100%)',
      }}
    >
      {!processed ? (
        <div className="w-full max-w-sm rounded-2xl border border-ctp-surface1 bg-ctp-base p-6 text-center shadow-xl">
          <div className="mx-auto mb-3 w-12 h-12 rounded-2xl bg-ctp-surface0 border border-ctp-surface1 flex items-center justify-center text-ctp-mauve">
            <Sparkles className="w-6 h-6" />
          </div>
          <h3 className="text-sm font-semibold text-ctp-text mb-1">
            Page not polished yet
          </h3>
          <p className="text-xs text-ctp-subtext0 mb-4 leading-relaxed">
            Run the <span className="text-ctp-mauve font-medium">{stackLabel}</span> pipeline to crop, flatten, and enhance this page.
          </p>
          <button
            type="button"
            disabled={page.processing}
            onClick={onProcessNow}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust font-semibold py-2.5 px-4 text-sm transition active:scale-[0.98] disabled:opacity-60 cursor-pointer"
          >
            {page.processing ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Sparkles className="w-4 h-4" />
            )}
            <span>{page.processing ? 'Polishing…' : 'Polish Page Now'}</span>
          </button>
        </div>
      ) : (
        <>
          {/* Top metadata + mode toggle */}
          <div className="w-full max-w-3xl flex items-center justify-between gap-2 mb-2 px-1 shrink-0">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-ctp-base/90 border border-ctp-surface1 px-2.5 py-1 text-[11px] text-ctp-subtext1 tabular-nums truncate">
              <span className="w-2 h-2 rounded-full bg-ctp-green shrink-0" />
              <span>
                {processed.width}×{processed.height}
              </span>
              <span className="text-ctp-overlay1">·</span>
              <span>{Math.round(processed.elapsedMs)} ms</span>
              {page.stale && !page.processing && (
                <button
                  type="button"
                  onClick={onProcessNow}
                  className="ml-1 rounded bg-ctp-yellow/20 hover:bg-ctp-yellow/30 text-ctp-yellow px-1.5 py-0.2 text-[10px] font-semibold transition cursor-pointer"
                  title="Options changed — tap to re-polish"
                >
                  Stale · Refresh
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={() => setSplitMode((s) => !s)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition cursor-pointer ${
                splitMode
                  ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve'
                  : 'bg-ctp-base/90 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
              }`}
            >
              <Columns2 className="w-3.5 h-3.5" />
              <span>{splitMode ? 'Side-by-Side' : 'Single'}</span>
            </button>
          </div>

          {/* Zoomable & pannable image comparison area */}
          <div
            ref={viewportRef}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerEnd}
            onPointerCancel={handlePointerEnd}
            className={`relative flex-1 min-h-0 w-full max-w-4xl flex items-center justify-center overflow-hidden rounded-xl touch-none select-none ${
              zoom > 1
                ? isDragging
                  ? 'cursor-grabbing'
                  : 'cursor-grab'
                : 'cursor-zoom-in'
            }`}
          >
            {splitMode ? (
              <div className="w-full h-full grid grid-cols-2 gap-2.5 items-center justify-items-center">
                <div className="relative w-full h-full flex items-center justify-center overflow-hidden rounded-xl bg-ctp-mantle/60 border border-ctp-surface1/60 p-1.5">
                  <div
                    className="w-full h-full flex items-center justify-center"
                    style={transformStyle}
                  >
                    <RotatedOriginalCanvas
                      imageUrl={page.originalUrl}
                      rotation={page.rotation}
                      className="max-w-full max-h-full object-contain rounded-lg pointer-events-none"
                    />
                  </div>
                  <span className="absolute top-2 left-2 pointer-events-none rounded-full bg-ctp-crust/85 border border-ctp-surface1 px-2 py-0.5 text-[10px] font-medium text-ctp-subtext0">
                    Original
                  </span>
                </div>
                <div className="relative w-full h-full flex items-center justify-center overflow-hidden rounded-xl bg-ctp-mantle/60 border border-ctp-surface1/60 p-1.5">
                  <div
                    className="w-full h-full flex items-center justify-center"
                    style={transformStyle}
                  >
                    <img
                      key={processed.url}
                      src={processed.url}
                      alt="Polished scan"
                      draggable={false}
                      className="max-w-full max-h-full object-contain rounded-lg pointer-events-none"
                    />
                  </div>
                  <span className="absolute top-2 left-2 pointer-events-none rounded-full bg-ctp-mauve/90 px-2 py-0.5 text-[10px] font-semibold text-ctp-crust">
                    Polished
                  </span>
                </div>
              </div>
            ) : (
              <div className="relative w-full h-full flex items-center justify-center overflow-hidden">
                <div
                  className="w-full h-full flex items-center justify-center"
                  style={transformStyle}
                >
                  {holdOriginal ? (
                    <RotatedOriginalCanvas
                      imageUrl={page.originalUrl}
                      rotation={page.rotation}
                      className="max-w-full max-h-full object-contain rounded-lg shadow-2xl pointer-events-none"
                    />
                  ) : (
                    <img
                      key={processed.url}
                      src={processed.url}
                      alt="Polished scan"
                      draggable={false}
                      className="max-w-full max-h-full object-contain rounded-lg shadow-2xl select-none pointer-events-none"
                    />
                  )}
                </div>
                <span
                  className={`absolute top-2 left-2 pointer-events-none rounded-full px-2.5 py-0.5 text-[10px] font-semibold shadow ${
                    holdOriginal
                      ? 'bg-ctp-surface0/95 text-ctp-text border border-ctp-surface1'
                      : 'bg-ctp-mauve/90 text-ctp-crust'
                  }`}
                >
                  {holdOriginal ? 'Original' : `Polished · ${processed.stack}`}
                </span>
              </div>
            )}

            {/* Live re-polishing overlay pill */}
            {page.processing && (
              <div className="pointer-events-none absolute top-3 left-1/2 -translate-x-1/2 z-30 inline-flex items-center gap-1.5 rounded-full bg-ctp-crust/90 backdrop-blur-xs border border-ctp-mauve/50 px-3 py-1 text-xs font-medium text-ctp-mauve shadow-lg">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Updating preview…</span>
              </div>
            )}

            {/* Floating zoom controls (bottom-right) */}
            <div className="absolute bottom-2.5 right-2.5 z-20 inline-flex items-center rounded-full bg-ctp-crust/90 backdrop-blur-xs border border-ctp-surface1 p-0.5 shadow-lg">
              <button
                type="button"
                aria-label="Zoom out"
                disabled={zoom <= MIN_ZOOM + 0.01}
                onClick={() => zoomAtPoint(zoom / ZOOM_STEP)}
                className="w-7 h-7 rounded-full inline-flex items-center justify-center text-ctp-subtext1 hover:text-ctp-text hover:bg-ctp-surface0 disabled:opacity-35 transition cursor-pointer"
              >
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                aria-label="Reset zoom"
                title={zoom > 1 ? 'Tap to reset to 1×' : 'Double-tap or pinch to zoom'}
                onClick={resetZoom}
                className={`min-w-[44px] h-7 px-1.5 rounded-full text-[11px] font-semibold tabular-nums transition cursor-pointer ${
                  zoom > 1.01
                    ? 'text-ctp-mauve hover:bg-ctp-mauve/15'
                    : 'text-ctp-subtext0 hover:text-ctp-text'
                }`}
              >
                {zoom.toFixed(1)}×
              </button>
              <button
                type="button"
                aria-label="Zoom in"
                disabled={zoom >= MAX_ZOOM - 0.01}
                onClick={() => zoomAtPoint(zoom * ZOOM_STEP)}
                className="w-7 h-7 rounded-full inline-flex items-center justify-center text-ctp-subtext1 hover:text-ctp-text hover:bg-ctp-surface0 disabled:opacity-35 transition cursor-pointer"
              >
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Floating action bar: Hold to Compare + Re-Polish + Download JPG */}
          <div className="shrink-0 mt-2 flex items-center justify-center gap-1.5 sm:gap-2 flex-wrap">
            {!splitMode && (
              <button
                type="button"
                onPointerDown={() => setHoldOriginal(true)}
                onPointerUp={() => setHoldOriginal(false)}
                onPointerLeave={() => setHoldOriginal(false)}
                onPointerCancel={() => setHoldOriginal(false)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 sm:py-2 text-xs font-medium select-none touch-none transition cursor-pointer ${
                  holdOriginal
                    ? 'bg-ctp-mauve border-ctp-mauve text-ctp-crust font-semibold'
                    : 'bg-ctp-surface0 hover:bg-ctp-surface1 border-ctp-surface1 text-ctp-text'
                }`}
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Hold Original</span>
              </button>
            )}

            <button
              type="button"
              disabled={page.processing}
              onClick={onProcessNow}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 sm:py-2 text-xs font-semibold transition active:scale-95 disabled:opacity-60 cursor-pointer ${
                page.stale
                  ? 'bg-ctp-mauve hover:bg-ctp-lavender border-ctp-mauve text-ctp-crust'
                  : 'bg-ctp-surface0 hover:bg-ctp-surface1 border-ctp-surface1 text-ctp-text'
              }`}
            >
              {page.processing ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Sparkles className={`w-3.5 h-3.5 ${page.stale ? '' : 'text-ctp-mauve'}`} />
              )}
              <span>Re-Polish</span>
            </button>

            <button
              type="button"
              onClick={onDownloadJpg}
              className="inline-flex items-center gap-1.5 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 px-3 py-1.5 sm:py-2 text-xs font-medium text-ctp-text transition active:scale-95 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5 text-ctp-sky" />
              <span>JPG</span>
            </button>
          </div>
        </>
      )}
    </div>
  );
}
