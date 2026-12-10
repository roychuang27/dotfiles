import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Camera,
  Check,
  ClipboardCopy,
  Crop,
  Download,
  Eye,
  FlipHorizontal2,
  FlipVertical2,
  ImagePlus,
  Loader2,
  RotateCcw,
  RotateCw,
  SlidersHorizontal,
  Sparkles,
  Terminal,
  Upload,
} from 'lucide-react';
import {
  ALGORITHMS,
  createDefaultEnhanceParams,
  ENHANCE_CONTROL_SPECS,
  type EnhanceMode,
  type EnhanceParamsMap,
} from './lib/scanner';
import {
  applyEnhanceToCanvas,
  clamp,
  formatBytes,
  formatExt,
  formatLabel,
  getOutputDims,
  getRotatedDims,
  renderCroppedPreviewCanvas,
  renderOutputBlob,
  renderTransformedCanvas,
  uploadBlobWithProgress,
  type CompressSettings,
  type NormCrop,
  type OutputFormat,
} from './lib/imagePipeline';
import { CropStage } from './components/CropStage';
import { PreviewStage } from './components/PreviewStage';
import { LogDrawer, type LogEntry } from './components/LogDrawer';

type EditorTab = 'crop' | 'preview' | 'enhance' | 'export';

interface LoadedImage {
  el: HTMLImageElement;
  url: string;
  name: string;
  size: number;
  mime: string;
}

interface ProgressState {
  visible: boolean;
  label: string;
  meta: string;
  percent: number;
  indeterminate: boolean;
  status: '' | 'success' | 'error';
}

interface ToastState {
  msg: string;
  type: 'info' | 'success' | 'error';
}

const COMPRESS_STORAGE_KEY = 'clip_drop_compress_v1';

const ASPECT_PRESETS: Array<{ label: string; value: number | null }> = [
  { label: 'Free', value: null },
  { label: '1:1', value: 1 },
  { label: '4:3', value: 4 / 3 },
  { label: '3:2', value: 3 / 2 },
  { label: '16:9', value: 16 / 9 },
  { label: 'A4', value: 1 / Math.SQRT2 },
];

const MAX_DIM_PRESETS: Array<{ label: string; value: number }> = [
  { label: 'Orig', value: 0 },
  { label: '2560', value: 2560 },
  { label: '1920', value: 1920 },
  { label: '1280', value: 1280 },
  { label: '800', value: 800 },
];

const ENHANCE_MODES: EnhanceMode[] = ['none', 'clean-doc', 'bradley', 'sauvola', 'clahe'];
const FORMAT_OPTIONS: OutputFormat[] = ['image/png', 'image/jpeg', 'image/webp'];

function detectDefaultFormat(): OutputFormat {
  try {
    const c = document.createElement('canvas');
    c.width = 1;
    c.height = 1;
    if (c.toDataURL('image/webp').startsWith('data:image/webp')) {
      return 'image/webp';
    }
  } catch {
    // ignore
  }
  return 'image/jpeg';
}

function loadSavedCompress(): CompressSettings {
  const defaults: CompressSettings = {
    format: detectDefaultFormat(),
    quality: 0.85,
    maxDim: 0,
    optimizePng: false,
  };
  try {
    const raw = localStorage.getItem(COMPRESS_STORAGE_KEY);
    if (!raw) return defaults;
    const parsed = JSON.parse(raw);
    return {
      format: FORMAT_OPTIONS.includes(parsed.format) ? parsed.format : defaults.format,
      quality:
        typeof parsed.quality === 'number' && parsed.quality >= 0.1 && parsed.quality <= 1
          ? parsed.quality
          : defaults.quality,
      maxDim: Number.isInteger(parsed.maxDim) && parsed.maxDim >= 0 ? parsed.maxDim : defaults.maxDim,
      optimizePng: Boolean(parsed.optimizePng),
    };
  } catch {
    return defaults;
  }
}

function formatTimestamp(): string {
  const d = new Date();
  const pad = (n: number, len = 2) => String(n).padStart(len, '0');
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
}

export default function App() {
  const inputCameraRef = useRef<HTMLInputElement>(null);
  const inputGalleryRef = useRef<HTMLInputElement>(null);

  const [image, setImage] = useState<LoadedImage | null>(null);
  const [activeTab, setActiveTab] = useState<EditorTab>('crop');

  // Transform & crop state
  const [rot90, setRot90] = useState(0);
  const [fineAngle, setFineAngle] = useState(0);
  const [flipH, setFlipH] = useState(false);
  const [flipV, setFlipV] = useState(false);
  const [aspectRatio, setAspectRatio] = useState<number | null>(null);
  const [crop, setCrop] = useState<NormCrop>({ x: 0, y: 0, w: 1, h: 1 });

  // Enhance state
  const [enhanceMode, setEnhanceMode] = useState<EnhanceMode>('none');
  const [enhanceParams, setEnhanceParams] = useState<EnhanceParamsMap>(() => createDefaultEnhanceParams());
  const [enhanceMs, setEnhanceMs] = useState<number | null>(null);
  const [enhancedPreviewCanvas, setEnhancedPreviewCanvas] = useState<HTMLCanvasElement | null>(null);

  // Compression / Export state
  const [compress, setCompress] = useState<CompressSettings>(() => loadSavedCompress());
  const [estimateText, setEstimateText] = useState<string>('Est: —');

  // UI state
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [copiedFlash, setCopiedFlash] = useState(false);
  const [logOpen, setLogOpen] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [progress, setProgress] = useState<ProgressState>({
    visible: false,
    label: '',
    meta: '',
    percent: 0,
    indeterminate: false,
    status: '',
  });

  const logIdRef = useRef(0);
  const toastTimerRef = useRef<number | null>(null);
  const progressHideRef = useRef<number | null>(null);
  const estimateSeqRef = useRef(0);

  const addLog = useCallback((msg: string, level: LogEntry['level'] = 'info') => {
    const time = formatTimestamp();
    const id = ++logIdRef.current;
    setLogs((prev) => [...prev.slice(-199), { id, time, msg, level }]);
    const fn = level === 'error' ? console.error : level === 'warn' ? console.warn : console.log;
    fn(`[ClipDrop ${time}] ${msg}`);
  }, []);

  const showToast = useCallback((msg: string, type: ToastState['type'] = 'info', duration = 3200) => {
    setToast({ msg, type });
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    if (duration > 0) {
      toastTimerRef.current = window.setTimeout(() => setToast(null), duration);
    }
  }, []);

  const hideProgress = useCallback((delayMs = 0) => {
    if (progressHideRef.current) window.clearTimeout(progressHideRef.current);
    if (delayMs <= 0) {
      setProgress((p) => ({ ...p, visible: false }));
      return;
    }
    progressHideRef.current = window.setTimeout(() => {
      setProgress((p) => ({ ...p, visible: false }));
    }, delayMs);
  }, []);

  // Save compression settings to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(COMPRESS_STORAGE_KEY, JSON.stringify(compress));
    } catch {
      // ignore
    }
  }, [compress]);

  // Query backend health on mount
  useEffect(() => {
    fetch('/health')
      .then((r) => r.json())
      .then((h) => {
        addLog(`Connected to Clip Drop server (converter=${h.converter}, clipboard=${h.clipboard})`);
      })
      .catch(() => {
        addLog('Could not reach /health endpoint', 'warn');
      });
  }, [addLog]);

  // Derived flags & output dimensions
  const outputDims = useMemo(() => {
    if (!image) return null;
    return getOutputDims(image.el, rot90, fineAngle, crop, compress.maxDim);
  }, [image, rot90, fineAngle, crop, compress.maxDim]);

  const isCropped = useMemo(
    () =>
      crop.x > 0.004 ||
      crop.y > 0.004 ||
      crop.w < 0.996 ||
      crop.h < 0.996 ||
      rot90 !== 0 ||
      Math.abs(fineAngle) > 0.05 ||
      flipH ||
      flipV,
    [crop, rot90, fineAngle, flipH, flipV]
  );

  const isEnhanceActive = enhanceMode !== 'none';
  const isCompressActive =
    compress.format !== 'image/png' || compress.maxDim > 0 || compress.optimizePng;

  const compressionSummary = useMemo(() => {
    const parts = [formatLabel(compress.format)];
    if (compress.format !== 'image/png') {
      parts.push(`q=${Math.round(compress.quality * 100)}%`);
    } else if (compress.optimizePng) {
      parts.push('opt');
    }
    if (compress.maxDim > 0) parts.push(`max=${compress.maxDim}px`);
    if (isEnhanceActive) parts.push(`scan=${enhanceMode}`);
    return parts.join(' ');
  }, [compress, enhanceMode, isEnhanceActive]);

  // 1. Transformed (uncropped) canvas for the interactive Crop stage
  const transformedCanvas = useMemo(() => {
    if (!image) return null;
    return renderTransformedCanvas(image.el, rot90, fineAngle, flipH, flipV);
  }, [image, rot90, fineAngle, flipH, flipV]);

  // 2. Cropped base canvas for Preview / Enhance / Export stages (100% WYSIWYG!)
  const croppedBaseCanvas = useMemo(() => {
    if (!image || activeTab === 'crop') return null;
    const fillWhite = compress.format === 'image/jpeg' || enhanceMode !== 'none';
    return renderCroppedPreviewCanvas(image.el, rot90, fineAngle, flipH, flipV, crop, fillWhite);
  }, [image, activeTab, rot90, fineAngle, flipH, flipV, crop, compress.format, enhanceMode]);

  // 3. Apply scanner enhancement to the CROPPED preview canvas (debounced for smooth sliders)
  useEffect(() => {
    if (!croppedBaseCanvas) {
      setEnhancedPreviewCanvas(null);
      setEnhanceMs(null);
      return;
    }
    if (enhanceMode === 'none') {
      setEnhancedPreviewCanvas(croppedBaseCanvas);
      setEnhanceMs(null);
      return;
    }
    const timer = window.setTimeout(() => {
      const { canvas, ms } = applyEnhanceToCanvas(croppedBaseCanvas, enhanceMode, enhanceParams);
      setEnhancedPreviewCanvas(canvas);
      setEnhanceMs(ms);
    }, 35);
    return () => window.clearTimeout(timer);
  }, [croppedBaseCanvas, enhanceMode, enhanceParams]);

  // 4. Live estimated file size when on Preview or Export tab
  useEffect(() => {
    if (!image || (activeTab !== 'preview' && activeTab !== 'export')) return;
    setEstimateText('Est: ...');
    const seq = ++estimateSeqRef.current;
    const timer = window.setTimeout(async () => {
      try {
        const res = await renderOutputBlob(image.el, {
          rot90,
          fineAngle,
          flipH,
          flipV,
          crop,
          enhanceMode,
          enhanceParams,
          compress,
        });
        if (seq !== estimateSeqRef.current) return;
        let text = `Est: ${formatBytes(res.blob.size)}`;
        if (image.size > 0) {
          const delta = ((res.blob.size - image.size) / image.size) * 100;
          const sign = delta > 0 ? '+' : '';
          text += ` (${sign}${delta.toFixed(0)}%)`;
        }
        setEstimateText(text);
      } catch {
        if (seq === estimateSeqRef.current) setEstimateText('Est: —');
      }
    }, 240);
    return () => window.clearTimeout(timer);
  }, [image, activeTab, rot90, fineAngle, flipH, flipV, crop, enhanceMode, enhanceParams, compress]);

  // Load image file
  const loadFile = useCallback(
    (file: File | null | undefined) => {
      if (!file || !file.type.startsWith('image/')) {
        showToast('Please choose an image file', 'error');
        addLog(`Rejected non-image file: ${file ? file.name : 'unknown'}`, 'warn');
        return;
      }

      const t0 = performance.now();
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => {
        setImage((prev) => {
          if (prev?.url) URL.revokeObjectURL(prev.url);
          return {
            el: img,
            url,
            name: file.name || 'pasted-image',
            size: file.size || 0,
            mime: file.type || 'image/*',
          };
        });
        setRot90(0);
        setFineAngle(0);
        setFlipH(false);
        setFlipV(false);
        setAspectRatio(null);
        setCrop({ x: 0, y: 0, w: 1, h: 1 });
        setEnhanceMode('none');
        setActiveTab('crop');
        hideProgress(0);

        const decodeMs = (performance.now() - t0).toFixed(0);
        addLog(
          `Loaded "${file.name || 'pasted-image'}" (${img.naturalWidth}×${img.naturalHeight}, ` +
            `${formatBytes(file.size || 0)}, ${file.type || 'image/*'}) in ${decodeMs} ms`
        );
      };
      img.onerror = () => {
        URL.revokeObjectURL(url);
        showToast('Could not decode image', 'error');
        addLog(`Failed to decode "${file.name || 'image'}" (${file.type})`, 'error');
      };
      img.src = url;
    },
    [addLog, hideProgress, showToast]
  );

  const resetAll = useCallback(() => {
    setRot90(0);
    setFineAngle(0);
    setFlipH(false);
    setFlipV(false);
    setAspectRatio(null);
    setCrop({ x: 0, y: 0, w: 1, h: 1 });
    setEnhanceMode('none');
    addLog('Reset crop, transforms, and scanner filter');
    showToast('Reset all edits', 'info', 1800);
  }, [addLog, showToast]);

  const applyAspectPreset = useCallback(
    (ratio: number | null) => {
      setAspectRatio(ratio);
      if (!image || !ratio) return;
      const { rotW, rotH } = getRotatedDims(image.el, rot90, fineAngle);
      let w = rotW;
      let h = w / ratio;
      if (h > rotH) {
        h = rotH;
        w = h * ratio;
      }
      setCrop({
        x: (rotW - w) / 2 / rotW,
        y: (rotH - h) / 2 / rotH,
        w: w / rotW,
        h: h / rotH,
      });
    },
    [image, rot90, fineAngle]
  );

  const rotate90 = useCallback(
    (dir: 1 | -1) => {
      if (!image) return;
      const nextRot = (rot90 + (dir > 0 ? 90 : 270)) % 360;
      setRot90(nextRot);

      if (flipH !== flipV) {
        setFlipH(flipV);
        setFlipV(flipH);
      }

      setCrop((c) => {
        if (dir > 0) {
          return {
            x: clamp(1 - (c.y + c.h), 0, 1),
            y: clamp(c.x, 0, 1),
            w: clamp(c.h, 0.01, 1),
            h: clamp(c.w, 0.01, 1),
          };
        }
        return {
          x: clamp(c.y, 0, 1),
          y: clamp(1 - (c.x + c.w), 0, 1),
          w: clamp(c.h, 0.01, 1),
          h: clamp(c.w, 0.01, 1),
        };
      });

      if (aspectRatio) {
        const { rotW, rotH } = getRotatedDims(image.el, nextRot, fineAngle);
        let w = rotW;
        let h = w / aspectRatio;
        if (h > rotH) {
          h = rotH;
          w = h * aspectRatio;
        }
        setCrop({
          x: (rotW - w) / 2 / rotW,
          y: (rotH - h) / 2 / rotH,
          w: w / rotW,
          h: h / rotH,
        });
      }
    },
    [image, rot90, fineAngle, flipH, flipV, aspectRatio]
  );

  const toggleFlip = useCallback((axis: 'h' | 'v') => {
    if (axis === 'h') {
      setFlipH((prev) => !prev);
      setCrop((c) => ({ ...c, x: clamp(1 - (c.x + c.w), 0, 1 - c.w) }));
    } else {
      setFlipV((prev) => !prev);
      setCrop((c) => ({ ...c, y: clamp(1 - (c.y + c.h), 0, 1 - c.h) }));
    }
  }, []);

  const sendToClipboard = useCallback(async () => {
    if (!image || !outputDims || uploading) return;
    setUploading(true);

    const totalStart = performance.now();
    const { outW, outH } = outputDims;

    setProgress({
      visible: true,
      label: `1/3 Rendering ${outW}×${outH}...`,
      meta: compressionSummary,
      percent: 0,
      indeterminate: true,
      status: '',
    });
    addLog(`Starting copy: target=${outW}×${outH}, settings=[${compressionSummary}]`);

    try {
      const rendered = await renderOutputBlob(image.el, {
        rot90,
        fineAngle,
        flipH,
        flipV,
        crop,
        enhanceMode,
        enhanceParams,
        compress,
      });

      const { blob, renderMs, scaled, cropW, cropH } = rendered;
      let savingsNote = '';
      if (image.size > 0) {
        const pct = ((image.size - blob.size) / image.size) * 100;
        savingsNote =
          pct >= 0
            ? ` (${pct.toFixed(0)}% smaller than source)`
            : ` (+${Math.abs(pct).toFixed(0)}% vs source)`;
      }
      const resizeNote = scaled ? ` (resized from ${cropW}×${cropH})` : '';
      addLog(
        `Rendered ${rendered.outW}×${rendered.outH}${resizeNote} as ${formatLabel(rendered.format)} ` +
          `→ ${formatBytes(blob.size)}${savingsNote} in ${renderMs.toFixed(0)} ms`
      );

      setProgress({
        visible: true,
        label: `2/3 Uploading ${formatBytes(blob.size)}...`,
        meta: '0%',
        percent: 0,
        indeterminate: false,
        status: '',
      });

      const res = await uploadBlobWithProgress(
        blob,
        {
          'X-Original-Size': image.size || '',
          'X-Output-Dimensions': `${rendered.outW}x${rendered.outH}`,
          'X-Compress-Summary': compressionSummary,
          'X-Optimize-Png': compress.optimizePng ? 'true' : 'false',
        },
        {
          onProgress: ({ loaded, total, percent, speedBps }) => {
            setProgress({
              visible: true,
              label: `2/3 Uploading (${Math.round(percent)}%)`,
              meta: `${formatBytes(loaded)} / ${formatBytes(total)} · ${formatBytes(speedBps)}/s`,
              percent,
              indeterminate: false,
              status: '',
            });
          },
          onUploadComplete: ({ elapsedMs }) => {
            const speed = blob.size / Math.max(elapsedMs / 1000, 0.001);
            addLog(`Upload complete: ${formatBytes(blob.size)} in ${elapsedMs.toFixed(0)} ms (${formatBytes(speed)}/s)`);
            setProgress({
              visible: true,
              label: '3/3 Copying to Linux clipboard...',
              meta: 'Server processing',
              percent: 100,
              indeterminate: true,
              status: '',
            });
          },
        }
      );

      const totalMs = performance.now() - totalStart;
      if (res.ok) {
        const d = res.data;
        const msg = (d && d.message) || res.text || 'Copied to Linux clipboard!';
        if (d) {
          addLog(
            `Server done: png=${formatBytes(d.png_bytes)} [${d.converter}, ${d.convert_ms} ms] | ` +
              `clipboard=${d.clipboard_backend} (${d.copy_ms} ms) | total=${totalMs.toFixed(0)} ms`,
            'success'
          );
        } else {
          addLog(`Server response: ${msg} (${totalMs.toFixed(0)} ms)`, 'success');
        }
        setProgress({
          visible: true,
          label: 'Copied to Linux clipboard!',
          meta: d ? `${formatBytes(d.png_bytes)} PNG · ${totalMs.toFixed(0)} ms` : `${totalMs.toFixed(0)} ms`,
          percent: 100,
          indeterminate: false,
          status: 'success',
        });
        setCopiedFlash(true);
        window.setTimeout(() => setCopiedFlash(false), 1800);
        showToast(msg, 'success', 3600);
        hideProgress(2400);
      } else {
        const errMsg = (res.data && res.data.error) || res.text || `Upload failed (${res.status})`;
        addLog(`Server error (${res.status}): ${errMsg}`, 'error');
        setProgress({
          visible: true,
          label: `Upload failed (${res.status})`,
          meta: errMsg,
          percent: 100,
          indeterminate: false,
          status: 'error',
        });
        showToast(errMsg, 'error', 4500);
        hideProgress(4000);
      }
    } catch (err: any) {
      const msg = err?.message || String(err);
      addLog(`Upload error: ${msg}`, 'error');
      setProgress({
        visible: true,
        label: 'Upload failed',
        meta: msg,
        percent: 100,
        indeterminate: false,
        status: 'error',
      });
      showToast(`Upload failed: ${msg}`, 'error', 4500);
      hideProgress(4000);
    } finally {
      setUploading(false);
    }
  }, [
    image,
    outputDims,
    uploading,
    compressionSummary,
    addLog,
    rot90,
    fineAngle,
    flipH,
    flipV,
    crop,
    enhanceMode,
    enhanceParams,
    compress,
    showToast,
    hideProgress,
  ]);

  const downloadImage = useCallback(async () => {
    if (!image) return;
    try {
      const rendered = await renderOutputBlob(image.el, {
        rot90,
        fineAngle,
        flipH,
        flipV,
        crop,
        enhanceMode,
        enhanceParams,
        compress,
      });
      const ext = formatExt(rendered.format);
      const filename = `clip-drop-${Date.now()}.${ext}`;
      const url = URL.createObjectURL(rendered.blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);

      addLog(
        `Saved "${filename}" (${rendered.outW}×${rendered.outH}, ` +
          `${formatBytes(rendered.blob.size)}, ${formatLabel(rendered.format)}) in ${rendered.renderMs.toFixed(0)} ms`,
        'success'
      );
      showToast(`Saved ${filename} (${formatBytes(rendered.blob.size)})`, 'success', 2800);
    } catch (err: any) {
      addLog(`Save failed: ${err?.message || err}`, 'error');
      showToast(`Save failed: ${err?.message || err}`, 'error');
    }
  }, [image, rot90, fineAngle, flipH, flipV, crop, enhanceMode, enhanceParams, compress, addLog, showToast]);

  // Global drag-drop, paste, and keyboard shortcuts
  useEffect(() => {
    const onDragOver = (e: DragEvent) => {
      e.preventDefault();
      setDragOver(true);
    };
    const onDragLeave = (e: DragEvent) => {
      if (e.relatedTarget === null) setDragOver(false);
    };
    const onDrop = (e: DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const file = e.dataTransfer?.files?.[0];
      if (file) loadFile(file);
    };
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of Array.from(items)) {
        if (item.type.startsWith('image/')) {
          const file = item.getAsFile();
          if (file) {
            loadFile(file);
            return;
          }
        }
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (!image) return;
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (e.key === 'l' || e.key === 'L' || e.key === '[') rotate90(-1);
      else if (e.key === 'r' || e.key === 'R' || e.key === ']') rotate90(1);
      else if (e.key === 'Enter') sendToClipboard();
      else if (e.key === '1') setActiveTab('crop');
      else if (e.key === '2') setActiveTab('preview');
      else if (e.key === '3') setActiveTab('enhance');
      else if (e.key === '4') setActiveTab('export');
    };

    window.addEventListener('dragover', onDragOver);
    window.addEventListener('dragleave', onDragLeave);
    window.addEventListener('drop', onDrop);
    window.addEventListener('paste', onPaste);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('dragover', onDragOver);
      window.removeEventListener('dragleave', onDragLeave);
      window.removeEventListener('drop', onDrop);
      window.removeEventListener('paste', onPaste);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [image, loadFile, rotate90, sendToClipboard]);

  const updateEnhanceParam = (mode: Exclude<EnhanceMode, 'none'>, key: string, value: number | boolean) => {
    setEnhanceParams((prev) => ({
      ...prev,
      [mode]: {
        ...prev[mode],
        [key]: value,
      },
    }));
  };

  const resetCurrentEnhanceParams = () => {
    if (enhanceMode === 'none') return;
    setEnhanceParams((prev) => ({
      ...prev,
      [enhanceMode]: { ...ALGORITHMS[enhanceMode].defaults },
    }));
    addLog(`Reset ${ALGORITHMS[enhanceMode].label} parameters to defaults`);
  };

  return (
    <div className="h-dvh w-full flex flex-col bg-ctp-base text-ctp-text overflow-hidden">
      {/* Hidden native file pickers */}
      <input
        ref={inputCameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.[0]) loadFile(e.target.files[0]);
          e.target.value = '';
        }}
      />
      <input
        ref={inputGalleryRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.[0]) loadFile(e.target.files[0]);
          e.target.value = '';
        }}
      />

      {/* Top App Bar */}
      <header
        className="shrink-0 z-20 flex items-center justify-between gap-2 px-3 sm:px-4 py-2 bg-ctp-mantle border-b border-ctp-surface0"
        style={{ paddingTop: 'max(0.5rem, env(safe-area-inset-top, 0px))' }}
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className="w-2.5 h-2.5 rounded-full bg-ctp-mauve shadow-[0_0_10px_rgba(97,212,255,0.75)] shrink-0" />
          <h1 className="text-[15px] sm:text-base font-semibold tracking-tight text-ctp-text truncate">
            Clip Drop
          </h1>
          {outputDims && (
            <span className="hidden sm:inline-flex items-center rounded-full bg-ctp-surface0 border border-ctp-surface1 px-2.5 py-0.5 text-[11px] font-medium tabular-nums text-ctp-lavender truncate">
              {outputDims.outW} × {outputDims.outH}
              {isEnhanceActive ? ` · ${ALGORITHMS[enhanceMode].shortLabel}` : ''}
              {isCompressActive ? ` · ${formatLabel(compress.format)}` : ''}
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => setLogOpen((o) => !o)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1.5 text-xs font-medium transition active:scale-95 cursor-pointer ${
              logOpen
                ? 'bg-ctp-mauve/15 border-ctp-mauve text-ctp-mauve'
                : 'bg-transparent border-ctp-surface1 text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text'
            }`}
            title="Toggle verbose output log"
            aria-expanded={logOpen}
          >
            <Terminal className="w-3.5 h-3.5" />
            <span className="hidden xs:inline">Log</span>
            {logs.length > 0 && (
              <span className="rounded-full bg-ctp-surface0 px-1.5 text-[10px] tabular-nums text-ctp-subtext1">
                {logs.length}
              </span>
            )}
          </button>

          {image && (
            <>
              <button
                type="button"
                onClick={() => {
                  setImage(null);
                  hideProgress(0);
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-ctp-surface1 px-2.5 py-1.5 text-xs font-medium text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text transition active:scale-95 cursor-pointer"
                title="Load another image"
              >
                <ImagePlus className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">New</span>
              </button>

              <button
                type="button"
                onClick={downloadImage}
                className="inline-flex items-center gap-1 rounded-lg border border-ctp-surface1 px-2.5 py-1.5 text-xs font-medium text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text transition active:scale-95 cursor-pointer"
                title="Download image"
              >
                <Download className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Save</span>
              </button>

              <button
                type="button"
                disabled={uploading}
                onClick={sendToClipboard}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs sm:text-sm font-semibold transition active:scale-95 disabled:opacity-55 cursor-pointer ${
                  copiedFlash
                    ? 'bg-ctp-green text-ctp-crust'
                    : 'bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust'
                }`}
              >
                {uploading ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : copiedFlash ? (
                  <Check className="w-4 h-4" />
                ) : (
                  <ClipboardCopy className="w-4 h-4" />
                )}
                <span>{copiedFlash ? 'Copied' : 'Copy'}</span>
              </button>
            </>
          )}
        </div>
      </header>

      {/* Upload Progress Bar */}
      {progress.visible && (
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(progress.percent)}
          className="shrink-0 z-18 bg-ctp-base border-b border-ctp-surface1 px-3.5 py-2"
        >
          <div className="flex items-center justify-between gap-3 text-xs mb-1.5">
            <span className="font-medium text-ctp-text truncate">{progress.label}</span>
            <span className="text-ctp-subtext0 tabular-nums shrink-0">{progress.meta}</span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-ctp-surface0 overflow-hidden relative">
            <div
              className={`h-full rounded-full transition-[width] duration-150 ${
                progress.status === 'success'
                  ? 'bg-ctp-green'
                  : progress.status === 'error'
                  ? 'bg-ctp-red'
                  : 'bg-gradient-to-r from-ctp-mauve to-ctp-blue'
              } ${progress.indeterminate ? 'w-[35%] animate-progress-slide' : ''}`}
              style={progress.indeterminate ? undefined : { width: `${clamp(progress.percent, 0, 100)}%` }}
            />
          </div>
        </div>
      )}

      {/* Main Workspace */}
      {!image ? (
        <main
          className="flex-1 flex items-center justify-center p-5"
          style={{
            background: 'radial-gradient(circle at center, #131313 0%, #000000 100%)',
          }}
        >
          <div
            className={`w-full max-w-md rounded-2xl border-2 border-dashed p-7 sm:p-9 text-center transition-colors ${
              dragOver
                ? 'border-ctp-mauve bg-ctp-mauve/10'
                : 'border-ctp-surface1 bg-ctp-mantle/90 shadow-xl'
            }`}
          >
            <div className="mx-auto mb-4 w-14 h-14 rounded-2xl bg-ctp-surface0/80 border border-ctp-surface1 flex items-center justify-center text-ctp-mauve">
              <Upload className="w-7 h-7" />
            </div>
            <h2 className="text-lg font-semibold text-ctp-text mb-1.5">
              Capture, drop, or paste an image
            </h2>
            <p className="text-xs sm:text-sm text-ctp-subtext0 mb-6 leading-relaxed">
              Crop with live preview, sharpen text like a document scanner, compress, and copy straight to your Linux clipboard.
            </p>
            <div className="flex flex-col sm:flex-row gap-3">
              <button
                type="button"
                onClick={() => inputCameraRef.current?.click()}
                className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust font-semibold py-3.5 px-5 text-sm transition active:scale-[0.98] cursor-pointer shadow-md"
              >
                <Camera className="w-4 h-4" />
                <span>Take Photo</span>
              </button>
              <button
                type="button"
                onClick={() => inputGalleryRef.current?.click()}
                className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 text-ctp-text font-medium py-3.5 px-5 text-sm transition active:scale-[0.98] cursor-pointer"
              >
                <ImagePlus className="w-4 h-4 text-ctp-lavender" />
                <span>Choose Image</span>
              </button>
            </div>
          </div>
        </main>
      ) : (
        <section className="flex-1 min-h-0 flex flex-col">
          {/* Interactive Stage: CropStage vs Cropped PreviewStage */}
          {activeTab === 'crop' ? (
            <CropStage
              sourceCanvas={transformedCanvas}
              crop={crop}
              aspectRatio={aspectRatio}
              outputW={outputDims?.outW ?? 1}
              outputH={outputDims?.outH ?? 1}
              onCropChange={setCrop}
              onCropComplete={() => {}}
            />
          ) : (
            <PreviewStage
              previewCanvas={enhancedPreviewCanvas ?? croppedBaseCanvas}
              originalCanvas={croppedBaseCanvas}
              outputW={outputDims?.outW ?? 1}
              outputH={outputDims?.outH ?? 1}
              hasEnhance={isEnhanceActive}
              enhanceLabel={ALGORITHMS[enhanceMode].label}
              showEditCropButton={activeTab === 'preview'}
              onEditCrop={() => setActiveTab('crop')}
            />
          )}

          {/* Context-sensitive Compact Tool Drawer */}
          <div className="shrink-0 bg-ctp-base border-t border-ctp-surface0">
            {activeTab === 'crop' && (
              <div className="max-w-2xl mx-auto px-3 pt-2.5 pb-2 space-y-2.5">
                {/* Straighten slider */}
                <div className="flex items-center gap-2.5">
                  <span className="text-[11px] font-medium text-ctp-subtext0 w-16 shrink-0">
                    Straighten
                  </span>
                  <input
                    type="range"
                    min={-45}
                    max={45}
                    step={0.5}
                    value={fineAngle}
                    onChange={(e) => setFineAngle(parseFloat(e.target.value) || 0)}
                    aria-label="Straighten angle"
                    className="ctp-slider flex-1"
                  />
                  <button
                    type="button"
                    onClick={() => setFineAngle(0)}
                    title="Reset straighten angle to 0°"
                    className="min-w-[50px] rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-1 text-[11px] font-medium tabular-nums text-ctp-text hover:border-ctp-mauve hover:text-ctp-mauve transition cursor-pointer"
                  >
                    {fineAngle.toFixed(1)}°
                  </button>
                </div>

                {/* Transform buttons */}
                <div className="grid grid-cols-5 gap-1.5">
                  <button
                    type="button"
                    onClick={() => rotate90(-1)}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>-90°</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => rotate90(1)}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <RotateCw className="w-4 h-4" />
                    <span>+90°</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleFlip('h')}
                    className={`flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl border py-2 px-2 text-[11px] sm:text-xs font-medium active:scale-95 transition cursor-pointer ${
                      flipH
                        ? 'bg-ctp-mauve/15 border-ctp-mauve text-ctp-mauve'
                        : 'bg-ctp-surface0 hover:bg-ctp-surface1 border-ctp-surface1 text-ctp-text'
                    }`}
                  >
                    <FlipHorizontal2 className="w-4 h-4" />
                    <span>Flip H</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleFlip('v')}
                    className={`flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl border py-2 px-2 text-[11px] sm:text-xs font-medium active:scale-95 transition cursor-pointer ${
                      flipV
                        ? 'bg-ctp-mauve/15 border-ctp-mauve text-ctp-mauve'
                        : 'bg-ctp-surface0 hover:bg-ctp-surface1 border-ctp-surface1 text-ctp-text'
                    }`}
                  >
                    <FlipVertical2 className="w-4 h-4" />
                    <span>Flip V</span>
                  </button>
                  <button
                    type="button"
                    onClick={resetAll}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-subtext0 hover:text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>Reset</span>
                  </button>
                </div>

                {/* Aspect ratio pills (horizontally scrollable on small phones) */}
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5 sm:justify-center">
                  {ASPECT_PRESETS.map((preset) => {
                    const active =
                      preset.value === null
                        ? aspectRatio === null
                        : aspectRatio !== null && Math.abs(aspectRatio - preset.value) < 0.001;
                    return (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => applyAspectPreset(preset.value)}
                        className={`shrink-0 rounded-full px-3.5 py-1 text-xs font-medium border transition active:scale-95 cursor-pointer ${
                          active
                            ? 'bg-ctp-mauve border-ctp-mauve text-ctp-crust font-semibold'
                            : 'bg-transparent border-ctp-surface1 text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text'
                        }`}
                      >
                        {preset.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {activeTab === 'preview' && (
              <div className="max-w-2xl mx-auto px-3.5 py-2.5 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-xs font-medium text-ctp-text truncate">
                    Final Cropped Output
                  </div>
                  <div className="text-[11px] text-ctp-subtext0 tabular-nums truncate">
                    {outputDims ? `${outputDims.outW} × ${outputDims.outH} px` : ''}
                    {isEnhanceActive ? ` · ${ALGORITHMS[enhanceMode].shortLabel}` : ''}
                    {' · '}
                    {formatLabel(compress.format)}
                    {' · '}
                    <span className="text-ctp-sky">{estimateText}</span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => setActiveTab('enhance')}
                    className="inline-flex items-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 px-3 py-2 text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-ctp-teal" />
                    <span>Enhance</span>
                  </button>
                  <button
                    type="button"
                    disabled={uploading}
                    onClick={sendToClipboard}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust px-3.5 py-2 text-xs font-semibold active:scale-95 transition disabled:opacity-55 cursor-pointer"
                  >
                    <ClipboardCopy className="w-3.5 h-3.5" />
                    <span>Copy</span>
                  </button>
                </div>
              </div>
            )}

            {activeTab === 'enhance' && (
              <div className="max-w-2xl mx-auto px-3 pt-2.5 pb-2 space-y-2">
                {/* Algorithm selector pills */}
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5">
                    {ENHANCE_MODES.map((mode) => {
                      const active = enhanceMode === mode;
                      return (
                        <button
                          key={mode}
                          type="button"
                          onClick={() => {
                            setEnhanceMode(mode);
                            addLog(`Scanner mode set to ${ALGORITHMS[mode].label}`);
                          }}
                          className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium border transition active:scale-95 cursor-pointer ${
                            active
                              ? 'bg-ctp-mauve border-ctp-mauve text-ctp-crust font-semibold'
                              : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:bg-ctp-surface1 hover:text-ctp-text'
                          }`}
                        >
                          {ALGORITHMS[mode].label}
                        </button>
                      );
                    })}
                  </div>
                  {isEnhanceActive && (
                    <div className="flex items-center gap-1.5 shrink-0">
                      {enhanceMs !== null && (
                        <span className="text-[11px] tabular-nums text-ctp-sky">
                          {enhanceMs.toFixed(0)} ms
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={resetCurrentEnhanceParams}
                        className="rounded-lg bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 px-2 py-1 text-[11px] text-ctp-subtext0 hover:text-ctp-text transition cursor-pointer"
                      >
                        Defaults
                      </button>
                    </div>
                  )}
                </div>

                <p className="text-[11px] text-ctp-overlay1 leading-snug">
                  {ALGORITHMS[enhanceMode].desc}
                </p>

                {/* Dynamic per-algorithm sliders & checkboxes */}
                {enhanceMode !== 'none' && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2 pt-1.5 border-t border-ctp-surface1/60">
                    {ENHANCE_CONTROL_SPECS[enhanceMode].map((spec) => {
                      const currentParams = enhanceParams[enhanceMode] as unknown as Record<string, any>;
                      if (spec.type === 'checkbox') {
                        const checked = Boolean(currentParams[spec.key]);
                        return (
                          <label
                            key={spec.key}
                            className="inline-flex items-center gap-2 text-xs text-ctp-text cursor-pointer select-none py-1"
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => updateEnhanceParam(enhanceMode, spec.key, e.target.checked)}
                              className="w-4 h-4 accent-ctp-mauve rounded cursor-pointer"
                            />
                            <span>{spec.label}</span>
                          </label>
                        );
                      }
                      const val = Number(currentParams[spec.key]);
                      return (
                        <div key={spec.key} className="flex items-center gap-2">
                          <span className="text-[11px] text-ctp-subtext0 w-20 shrink-0">
                            {spec.label}
                          </span>
                          <input
                            type="range"
                            min={spec.min}
                            max={spec.max}
                            step={spec.step}
                            value={val}
                            onChange={(e) =>
                              updateEnhanceParam(enhanceMode, spec.key, parseFloat(e.target.value))
                            }
                            aria-label={spec.label}
                            className="ctp-slider flex-1"
                          />
                          <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-1.5 py-0.5 text-[11px] tabular-nums text-ctp-text">
                            {spec.format(val)}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {activeTab === 'export' && (
              <div className="max-w-2xl mx-auto px-3 pt-2.5 pb-2 space-y-2.5">
                {/* Format + Size estimate */}
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px] text-ctp-subtext0 mr-1">Format</span>
                    {FORMAT_OPTIONS.map((fmt) => {
                      const active = compress.format === fmt;
                      return (
                        <button
                          key={fmt}
                          type="button"
                          onClick={() => setCompress((c) => ({ ...c, format: fmt }))}
                          className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition active:scale-95 cursor-pointer ${
                            active
                              ? 'bg-ctp-mauve border-ctp-mauve text-ctp-crust font-semibold'
                              : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:bg-ctp-surface1 hover:text-ctp-text'
                          }`}
                        >
                          {formatLabel(fmt)}
                        </button>
                      );
                    })}
                  </div>
                  <span className="text-xs font-medium tabular-nums text-ctp-sky">
                    {estimateText}
                  </span>
                </div>

                {/* Max Dimension pills */}
                <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                  <span className="text-[11px] text-ctp-subtext0 shrink-0 mr-1">Max px</span>
                  {MAX_DIM_PRESETS.map((preset) => {
                    const active = compress.maxDim === preset.value;
                    return (
                      <button
                        key={preset.value}
                        type="button"
                        onClick={() => setCompress((c) => ({ ...c, maxDim: preset.value }))}
                        className={`shrink-0 rounded-lg px-2.5 py-1 text-xs font-medium border transition active:scale-95 cursor-pointer ${
                          active
                            ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve font-semibold'
                            : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
                        }`}
                      >
                        {preset.label}
                      </button>
                    );
                  })}
                </div>

                {/* Quality slider OR Optimize PNG toggle */}
                {compress.format === 'image/png' ? (
                  <label className="inline-flex items-center gap-2 text-xs text-ctp-text cursor-pointer select-none py-1">
                    <input
                      type="checkbox"
                      checked={compress.optimizePng}
                      onChange={(e) => setCompress((c) => ({ ...c, optimizePng: e.target.checked }))}
                      className="w-4 h-4 accent-ctp-mauve rounded cursor-pointer"
                    />
                    <span>Optimize PNG on server (smaller file, slightly slower)</span>
                  </label>
                ) : (
                  <div className="flex items-center gap-2.5">
                    <span className="text-[11px] text-ctp-subtext0 w-14 shrink-0">Quality</span>
                    <input
                      type="range"
                      min={10}
                      max={100}
                      step={5}
                      value={Math.round(compress.quality * 100)}
                      onChange={(e) =>
                        setCompress((c) => ({ ...c, quality: (parseInt(e.target.value, 10) || 85) / 100 }))
                      }
                      aria-label="Compression quality"
                      className="ctp-slider flex-1"
                    />
                    <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-0.5 text-[11px] tabular-nums text-ctp-text">
                      {Math.round(compress.quality * 100)}%
                    </span>
                  </div>
                )}
              </div>
            )}

            {/* Mobile-First 4-Tab Bottom Navigation Bar */}
            <nav
              aria-label="Editor tools"
              className="grid grid-cols-4 bg-ctp-mantle border-t border-ctp-surface0"
              style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
            >
              {[
                { id: 'crop' as const, label: 'Crop', Icon: Crop, dot: isCropped },
                { id: 'preview' as const, label: 'Preview', Icon: Eye, dot: false },
                { id: 'enhance' as const, label: 'Enhance', Icon: Sparkles, dot: isEnhanceActive },
                { id: 'export' as const, label: 'Export', Icon: SlidersHorizontal, dot: isCompressActive },
              ].map(({ id, label, Icon, dot }) => {
                const active = activeTab === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setActiveTab(id)}
                    className={`relative flex flex-col items-center justify-center gap-0.5 py-2.5 transition cursor-pointer ${
                      active ? 'text-ctp-mauve' : 'text-ctp-subtext0 hover:text-ctp-text'
                    }`}
                  >
                    {active && (
                      <span className="absolute top-0 left-1/2 -translate-x-1/2 w-10 h-0.5 rounded-b-full bg-ctp-mauve" />
                    )}
                    <div className="relative">
                      <Icon className="w-5 h-5" />
                      {dot && (
                        <span className="absolute -top-0.5 -right-1.5 w-2 h-2 rounded-full bg-ctp-teal ring-2 ring-ctp-base" />
                      )}
                    </div>
                    <span className="text-[11px] font-medium">{label}</span>
                  </button>
                );
              })}
            </nav>
          </div>
        </section>
      )}

      {/* Verbose Log Overlay Drawer */}
      <LogDrawer
        open={logOpen}
        entries={logs}
        onClear={() => setLogs([])}
        onClose={() => setLogOpen(false)}
      />

      {/* Toast Notification */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`fixed top-15 left-1/2 -translate-x-1/2 z-50 max-w-[calc(100vw-24px)] rounded-full px-4 py-2 text-xs sm:text-sm font-semibold shadow-xl text-center pointer-events-none border ${
            toast.type === 'success'
              ? 'bg-ctp-green border-ctp-green text-ctp-crust'
              : toast.type === 'error'
              ? 'bg-ctp-red border-ctp-red text-ctp-crust'
              : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-text'
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
}
