import { useEffect, useRef } from 'react';
import { Trash2, X } from 'lucide-react';

export interface LogEntry {
  id: number;
  time: string;
  msg: string;
  level: 'info' | 'success' | 'warn' | 'error';
}

interface LogDrawerProps {
  open: boolean;
  entries: LogEntry[];
  onClear: () => void;
  onClose: () => void;
}

export function LogDrawer({ open, entries, onClear, onClose }: LogDrawerProps) {
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open && listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [open, entries.length]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-40 flex flex-col justify-end sm:justify-start sm:items-end bg-ctp-crust/60 backdrop-blur-xs">
      <div
        className="flex-1 sm:hidden"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        aria-label="Verbose output log"
        className="w-full sm:w-[440px] sm:mt-14 sm:mr-3 max-h-[55dvh] sm:max-h-[65dvh] flex flex-col bg-ctp-mantle border-t sm:border border-ctp-surface1 rounded-t-2xl sm:rounded-2xl shadow-2xl overflow-hidden"
        style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
      >
        <div className="flex items-center justify-between px-4 py-2.5 bg-ctp-base border-b border-ctp-surface1">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-ctp-subtext0">
              Verbose Log
            </span>
            <span className="rounded-full bg-ctp-surface0 px-2 py-0.5 text-[11px] tabular-nums text-ctp-subtext1">
              {entries.length}
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onClear}
              className="inline-flex items-center gap-1 rounded-lg bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 px-2.5 py-1 text-xs text-ctp-subtext0 hover:text-ctp-text transition cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Clear</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="inline-flex items-center justify-center rounded-lg bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 p-1.5 text-ctp-subtext0 hover:text-ctp-text transition cursor-pointer"
              aria-label="Close log"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div
          ref={listRef}
          role="log"
          aria-live="polite"
          className="flex-1 overflow-y-auto px-3.5 py-2 font-mono text-[11.5px] leading-relaxed"
        >
          {entries.length === 0 ? (
            <div className="py-6 text-center text-ctp-overlay1">No log entries yet.</div>
          ) : (
            entries.map((entry) => {
              const colorClass =
                entry.level === 'success'
                  ? 'text-ctp-green'
                  : entry.level === 'warn'
                  ? 'text-ctp-yellow'
                  : entry.level === 'error'
                  ? 'text-ctp-red'
                  : 'text-ctp-text';
              return (
                <div
                  key={entry.id}
                  className="flex gap-2 py-1 border-b border-ctp-surface1/40 last:border-b-0 break-words"
                >
                  <span className="text-ctp-overlay1 shrink-0 tabular-nums">{entry.time}</span>
                  <span className={colorClass}>{entry.msg}</span>
                </div>
              );
            })
          )}
        </div>
      </aside>
    </div>
  );
}
