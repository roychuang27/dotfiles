import { Camera, ChevronLeft, ChevronRight, ImagePlus, Trash2 } from 'lucide-react';
import type { PageItem } from '../lib/types';

interface PageStripProps {
  pages: PageItem[];
  activeIndex: number;
  onSelect: (index: number) => void;
  onMove: (index: number, delta: -1 | 1) => void;
  onDelete: (index: number) => void;
  onAddCamera: () => void;
  onAddGallery: () => void;
}

export function PageStrip({
  pages,
  activeIndex,
  onSelect,
  onMove,
  onDelete,
  onAddCamera,
  onAddGallery,
}: PageStripProps) {
  if (pages.length === 0) return null;

  return (
    <div className="shrink-0 bg-ctp-base/95 border-t border-ctp-surface1 px-2.5 py-1.5 flex items-center justify-between gap-2">
      {/* Scrollable thumbnail list */}
      <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5 flex-1 min-w-0">
        {pages.map((p, idx) => {
          const active = idx === activeIndex;
          const thumbSrc = p.processed?.url || p.originalUrl;
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => onSelect(idx)}
              className={`relative shrink-0 w-10 h-12 rounded-lg overflow-hidden border-2 transition cursor-pointer ${
                active
                  ? 'border-ctp-mauve shadow-[0_0_0_1px_rgba(97,212,255,0.45)]'
                  : 'border-ctp-surface1 opacity-75 hover:opacity-100'
              }`}
              title={`Page ${idx + 1}: ${p.name}`}
            >
              <img
                src={thumbSrc}
                alt={`Page ${idx + 1}`}
                className="w-full h-full object-cover"
                style={
                  !p.processed && p.rotation !== 0
                    ? { transform: `rotate(${p.rotation}deg)` }
                    : undefined
                }
              />
              <span className="absolute bottom-0.5 left-0.5 rounded bg-ctp-crust/85 px-1 text-[9px] font-bold tabular-nums text-ctp-text leading-tight">
                {idx + 1}
              </span>
              {p.processed && (
                <span
                  className={`absolute top-0.5 right-0.5 w-2 h-2 rounded-full ring-1 ring-ctp-crust ${
                    p.stale ? 'bg-ctp-yellow' : 'bg-ctp-green'
                  }`}
                />
              )}
            </button>
          );
        })}

        <button
          type="button"
          onClick={onAddCamera}
          aria-label="Take photo with camera"
          title="Take photo with camera"
          className="shrink-0 w-10 h-12 rounded-lg border border-dashed border-ctp-surface2 hover:border-ctp-mauve bg-ctp-surface0/50 hover:bg-ctp-surface0 flex flex-col items-center justify-center gap-0.5 text-ctp-mauve transition cursor-pointer"
        >
          <Camera className="w-4 h-4" />
          <span className="text-[8px] font-medium leading-none text-ctp-subtext0">Cam</span>
        </button>

        <button
          type="button"
          onClick={onAddGallery}
          aria-label="Add photos from gallery"
          title="Add photos from gallery"
          className="shrink-0 w-10 h-12 rounded-lg border border-dashed border-ctp-surface2 hover:border-ctp-lavender bg-ctp-surface0/50 hover:bg-ctp-surface0 flex flex-col items-center justify-center gap-0.5 text-ctp-lavender transition cursor-pointer"
        >
          <ImagePlus className="w-4 h-4" />
          <span className="text-[8px] font-medium leading-none text-ctp-subtext0">Photos</span>
        </button>
      </div>

      {/* Active page reorder & delete controls */}
      <div className="shrink-0 flex items-center gap-1 pl-1.5 border-l border-ctp-surface1">
        <button
          type="button"
          disabled={activeIndex <= 0}
          onClick={() => onMove(activeIndex, -1)}
          aria-label="Move page left"
          title="Move page left"
          className="p-1.5 rounded-lg bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text disabled:opacity-35 transition cursor-pointer"
        >
          <ChevronLeft className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          disabled={activeIndex >= pages.length - 1}
          onClick={() => onMove(activeIndex, 1)}
          aria-label="Move page right"
          title="Move page right"
          className="p-1.5 rounded-lg bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text disabled:opacity-35 transition cursor-pointer"
        >
          <ChevronRight className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={() => onDelete(activeIndex)}
          aria-label="Delete page"
          title="Delete page"
          className="p-1.5 rounded-lg bg-ctp-surface0 hover:bg-ctp-red/20 border border-ctp-surface1 hover:border-ctp-red/50 text-ctp-subtext0 hover:text-ctp-red transition cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
}
