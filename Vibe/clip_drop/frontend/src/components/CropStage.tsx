import { useEffect, useMemo, useRef, useState } from 'react';
import ReactCrop, { type PercentCrop } from 'react-image-crop';
import { clamp, type NormCrop } from '../lib/imagePipeline';

interface CropStageProps {
  sourceCanvas: HTMLCanvasElement | null;
  crop: NormCrop;
  aspectRatio: number | null;
  outputW: number;
  outputH: number;
  onCropChange: (next: NormCrop) => void;
  onCropComplete: () => void;
}

export function CropStage({
  sourceCanvas,
  crop,
  aspectRatio,
  outputW,
  outputH,
  onCropChange,
  onCropComplete,
}: CropStageProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const displayCanvasRef = useRef<HTMLCanvasElement>(null);
  const [stageSize, setStageSize] = useState({ width: 0, height: 0 });
  const [isDragging, setIsDragging] = useState(false);

  useEffect(() => {
    const el = containerRef.current;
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

  // Compute exact fitted CSS dimensions for the rotated image canvas
  const fitted = useMemo(() => {
    if (!sourceCanvas || stageSize.width <= 0 || stageSize.height <= 0) {
      return { width: 0, height: 0 };
    }
    const padX = stageSize.width < 500 ? 20 : 36;
    const padY = stageSize.width < 500 ? 24 : 36;
    const availW = Math.max(80, stageSize.width - padX * 2);
    const availH = Math.max(80, stageSize.height - padY * 2);
    const scale = Math.min(availW / sourceCanvas.width, availH / sourceCanvas.height);
    return {
      width: Math.max(1, Math.floor(sourceCanvas.width * scale)),
      height: Math.max(1, Math.floor(sourceCanvas.height * scale)),
    };
  }, [sourceCanvas, stageSize]);

  // Paint sourceCanvas into displayCanvas whenever source changes
  useEffect(() => {
    const target = displayCanvasRef.current;
    if (!target || !sourceCanvas) return;
    if (target.width !== sourceCanvas.width || target.height !== sourceCanvas.height) {
      target.width = sourceCanvas.width;
      target.height = sourceCanvas.height;
    }
    const ctx = target.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, target.width, target.height);
    ctx.drawImage(sourceCanvas, 0, 0);
  }, [sourceCanvas, fitted.width, fitted.height]);

  const percentCrop: PercentCrop = useMemo(
    () => ({
      unit: '%',
      x: crop.x * 100,
      y: crop.y * 100,
      width: crop.w * 100,
      height: crop.h * 100,
    }),
    [crop]
  );

  return (
    <div
      ref={containerRef}
      className="relative flex-1 min-h-0 w-full flex items-center justify-center overflow-hidden select-none"
      style={{
        background: 'radial-gradient(circle at center, #131313 0%, #000000 100%)',
      }}
    >
      {/* Top-left live crop dimensions HUD */}
      <div className="pointer-events-none absolute top-2.5 left-3 z-10 flex items-center gap-1.5">
        <span className="rounded-full bg-ctp-base/85 backdrop-blur-md border border-ctp-surface1/80 px-2.5 py-1 text-[11px] font-medium tabular-nums text-ctp-subtext1 shadow-sm">
          {isDragging ? 'Cropping · ' : ''}
          {outputW} × {outputH} px
        </span>
      </div>

      {/* Interactive ReactCrop canvas */}
      {sourceCanvas && fitted.width > 0 && fitted.height > 0 && (
        <ReactCrop
          crop={percentCrop}
          aspect={aspectRatio ?? undefined}
          ruleOfThirds
          minWidth={24}
          minHeight={24}
          keepSelection
          onDragStart={() => setIsDragging(true)}
          onDragEnd={() => setIsDragging(false)}
          onChange={(_px, pct) => {
            if (pct.width <= 0 || pct.height <= 0) return;
            const x = clamp(pct.x / 100, 0, 1);
            const y = clamp(pct.y / 100, 0, 1);
            const w = clamp(pct.width / 100, 0.01, 1 - x);
            const h = clamp(pct.height / 100, 0.01, 1 - y);
            onCropChange({ x, y, w, h });
          }}
          onComplete={() => {
            onCropComplete();
          }}
        >
          <canvas
            ref={displayCanvasRef}
            style={{
              width: `${fitted.width}px`,
              height: `${fitted.height}px`,
              display: 'block',
            }}
          />
        </ReactCrop>
      )}
    </div>
  );
}
