import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Camera,
  Check,
  Crop,
  Eye,
  FileDown,
  FileText,
  ImagePlus,
  Loader2,
  Maximize2,
  RotateCcw,
  RotateCw,
  ScanLine,
  Sparkles,
  Terminal,
  Upload,
} from 'lucide-react';
import {
  detectCorners,
  exportPdf,
  fetchHealth,
  processPage,
} from './lib/api';
import {
  DEFAULT_CLASSICAL_PARAMS,
  DEFAULT_NEURAL_PARAMS,
  FULL_FRAME_CORNERS,
  formatBytes,
  rotateCorners,
  type ClassicalMode,
  type ClassicalParams,
  type Corners,
  type DeblurMode,
  type EditorTab,
  type HealthResponse,
  type NeuralParams,
  type PageItem,
  type PageSize,
  type RotationDeg,
  type StackType,
} from './lib/types';
import { QuadStage } from './components/QuadStage';
import { CompareStage } from './components/CompareStage';
import { PageStrip } from './components/PageStrip';
import { LogDrawer, type LogEntry } from './components/LogDrawer';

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

const CLASSICAL_MODES: Array<{ id: ClassicalMode; label: string }> = [
  { id: 'magic', label: 'Magic Color' },
  { id: 'grayscale', label: 'Grayscale' },
  { id: 'bw', label: 'B&W' },
  { id: 'raw', label: 'Raw' },
];

const DEBLUR_MODES: Array<{ id: DeblurMode; label: string }> = [
  { id: 'none', label: 'None' },
  { id: 'bilateral', label: 'Bilateral' },
  { id: 'nafdpm', label: 'NAFDPM' },
];

const PAGE_SIZES: Array<{ id: PageSize; label: string }> = [
  { id: 'fit', label: 'Fit' },
  { id: 'a4', label: 'A4' },
  { id: 'letter', label: 'Letter' },
];

function formatTimestamp(): string {
  const d = new Date();
  const pad = (n: number, len = 2) => String(n).padStart(len, '0');
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
}

function makePageId(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function readImageDimensions(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth || 0, height: img.naturalHeight || 0 });
    img.onerror = () => resolve({ width: 0, height: 0 });
    img.src = url;
  });
}

function parseCornersHeader(raw: string): Corners | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed) || parsed.length !== 4) return null;
    const pts = parsed.map((pt) => {
      if (!Array.isArray(pt) || pt.length !== 2) return null;
      const x = Number(pt[0]);
      const y = Number(pt[1]);
      if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
      return [Math.max(0, Math.min(1, x)), Math.max(0, Math.min(1, y))] as [number, number];
    });
    if (pts.some((p) => p === null)) return null;
    return pts as Corners;
  } catch {
    return null;
  }
}

export default function App() {
  const inputCameraRef = useRef<HTMLInputElement>(null);
  const inputGalleryRef = useRef<HTMLInputElement>(null);

  const [pages, setPages] = useState<PageItem[]>([]);
  const pagesRef = useRef<PageItem[]>([]);
  pagesRef.current = pages;

  const [activeIndex, setActiveIndex] = useState(0);
  const [activeTab, setActiveTab] = useState<EditorTab>('corners');

  // Dual-stack settings
  const [stack, setStack] = useState<StackType>('classical');
  const [classical, setClassical] = useState<ClassicalParams>(DEFAULT_CLASSICAL_PARAMS);
  const [neural, setNeural] = useState<NeuralParams>(DEFAULT_NEURAL_PARAMS);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const stackRef = useRef(stack);
  const classicalRef = useRef(classical);
  const neuralRef = useRef(neural);
  stackRef.current = stack;
  classicalRef.current = classical;
  neuralRef.current = neural;

  const abortControllersRef = useRef<Map<string, AbortController>>(new Map());
  const processSeqRef = useRef<Map<string, number>>(new Map());
  const detectPromisesRef = useRef<Map<string, Promise<void>>>(new Map());
  const detectSeqRef = useRef<Map<string, number>>(new Map());

  // PDF settings
  const [pdfFilename, setPdfFilename] = useState('scanned_document.pdf');
  const [pageSize, setPageSize] = useState<PageSize>('a4');
  const [pdfQuality, setPdfQuality] = useState(90);
  const [exportingPdf, setExportingPdf] = useState(false);

  // UI state
  const [dragOver, setDragOver] = useState(false);
  const [batchBusy, setBatchBusy] = useState(false);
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

  const addLog = useCallback((msg: string, level: LogEntry['level'] = 'info') => {
    const time = formatTimestamp();
    const id = ++logIdRef.current;
    setLogs((prev) => [...prev.slice(-199), { id, time, msg, level }]);
  }, []);

  const showToast = useCallback(
    (msg: string, type: ToastState['type'] = 'info', duration = 3000) => {
      setToast({ msg, type });
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
      if (duration > 0) {
        toastTimerRef.current = window.setTimeout(() => setToast(null), duration);
      }
    },
    []
  );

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

  // Query backend health on mount
  useEffect(() => {
    fetchHealth()
      .then((h) => {
        setHealth(h);
        const det = h.detector.docaligner ? 'DocAligner' : h.detector.opencv ? 'OpenCV' : 'none';
        const neuralLabel = h.stacks.neural.available
          ? h.stacks.neural.loaded
            ? 'ready (loaded)'
            : 'available'
          : 'unavailable';
        addLog(
          `Connected to DocScan API | detector=${det} | neural=${neuralLabel} | gpu=${h.gpu}`,
          'success'
        );
      })
      .catch((err) => {
        addLog(`Could not reach /api/health: ${err?.message || err}`, 'warn');
      });
  }, [addLog]);

  // Mark existing processed pages stale when stack settings change
  const markAllProcessedStale = useCallback(() => {
    setPages((prev) =>
      prev.map((p) => (p.processed ? { ...p, stale: true } : p))
    );
  }, []);

  const runDetectForPage = useCallback(
    async (pageId: string, file: File, rotation: RotationDeg) => {
      const seq = (detectSeqRef.current.get(pageId) ?? 0) + 1;
      detectSeqRef.current.set(pageId, seq);

      setPages((prev) =>
        prev.map((p) =>
          p.id === pageId ? { ...p, detecting: true, detectFailed: false } : p
        )
      );

      const job = (async () => {
        try {
          const res = await detectCorners(file, rotation);
          if (detectSeqRef.current.get(pageId) !== seq) return;
          setPages((prev) =>
            prev.map((p) =>
              p.id === pageId
                ? {
                    ...p,
                    width: res.width || p.width,
                    height: res.height || p.height,
                    corners: res.corners,
                    autoCrop: true,
                    cornersReady: true,
                    detectFailed: false,
                    detectMethod: res.method,
                    detectMs: res.elapsed_ms,
                    detecting: false,
                    stale: p.processed ? true : p.stale,
                  }
                : p
            )
          );
          addLog(
            `Detected corners for "${file.name}" (${res.width}×${res.height}) via ${res.method} in ${Math.round(res.elapsed_ms)} ms`,
            'info'
          );
        } catch (err: unknown) {
          if (detectSeqRef.current.get(pageId) !== seq) return;
          const msg = err instanceof Error ? err.message : String(err);
          setPages((prev) =>
            prev.map((p) =>
              p.id === pageId
                ? { ...p, detecting: false, detectFailed: !p.cornersReady }
                : p
            )
          );
          addLog(`Corner detection failed for "${file.name}": ${msg}`, 'warn');
        } finally {
          if (detectSeqRef.current.get(pageId) === seq) {
            detectPromisesRef.current.delete(pageId);
          }
        }
      })();

      detectPromisesRef.current.set(pageId, job);
      return job;
    },
    [addLog]
  );

  const addFiles = useCallback(
    async (fileList: FileList | File[]) => {
      const imageFiles = Array.from(fileList).filter((f) =>
        f.type.startsWith('image/') || /\.(jpe?g|png|webp|bmp|tiff?|heic)$/i.test(f.name)
      );
      if (imageFiles.length === 0) {
        showToast('Please select image files', 'error');
        return;
      }

      const startIdx = pagesRef.current.length;
      const newPages: PageItem[] = [];

      for (const file of imageFiles) {
        const pageName = file.name || `page_${startIdx + newPages.length + 1}.jpg`;
        // Buffer bytes in RAM so mobile camera/gallery Files remain readable across unlimited re-polishes
        let stableFile = file;
        try {
          const buf = await file.arrayBuffer();
          stableFile = new File([buf], pageName, { type: file.type || 'image/jpeg' });
        } catch {
          // fallback to original File handle
        }
        const originalUrl = URL.createObjectURL(stableFile);
        const dims = await readImageDimensions(originalUrl);
        newPages.push({
          id: makePageId(),
          file: stableFile,
          name: pageName,
          originalUrl,
          width: dims.width,
          height: dims.height,
          rotation: 0,
          corners: FULL_FRAME_CORNERS.map((pt) => [...pt]) as Corners,
          autoCrop: true,
          cornersReady: false,
          detectFailed: false,
          detecting: true,
        });
      }

      setPages((prev) => [...prev, ...newPages]);
      setActiveIndex(startIdx);
      setActiveTab('corners');
      addLog(`Added ${newPages.length} page${newPages.length > 1 ? 's' : ''}`);

      // Auto-detect corners sequentially to avoid overloading mobile/server
      for (const p of newPages) {
        await runDetectForPage(p.id, p.file, p.rotation);
      }
    },
    [addLog, runDetectForPage, showToast]
  );

  const processSinglePage = useCallback(
    async (pageId: string, opts?: { switchToCompare?: boolean; silent?: boolean }) => {
      let target = pagesRef.current.find((p) => p.id === pageId);
      if (!target) return null;

      // Cancel any earlier in-flight polish for this page so the newest options always win
      const prevController = abortControllersRef.current.get(pageId);
      if (prevController) prevController.abort();
      const controller = new AbortController();
      abortControllersRef.current.set(pageId, controller);

      const seq = (processSeqRef.current.get(pageId) ?? 0) + 1;
      processSeqRef.current.set(pageId, seq);

      setPages((prev) =>
        prev.map((p) => (p.id === pageId ? { ...p, processing: true } : p))
      );

      // If auto-detect is still running (e.g., user switched tabs quickly), wait for it first
      const pendingDetect = detectPromisesRef.current.get(pageId);
      if (pendingDetect) {
        if (!opts?.silent) {
          setProgress({
            visible: true,
            label: `Detecting edges for "${target.name}"…`,
            meta: 'Waiting for auto-crop',
            percent: 0,
            indeterminate: true,
            status: '',
          });
        }
        await pendingDetect;
        if (processSeqRef.current.get(pageId) !== seq || controller.signal.aborted) {
          return null;
        }
        target = pagesRef.current.find((p) => p.id === pageId);
        if (!target) return null;
      }

      const currentStack = stackRef.current;
      const currentClassical = classicalRef.current;
      const currentNeural = neuralRef.current;
      const detectSeqBefore = detectSeqRef.current.get(pageId) ?? 0;

      if (!opts?.silent) {
        setProgress({
          visible: true,
          label: `Polishing "${target.name}" (${currentStack})…`,
          meta: 'Server processing',
          percent: 0,
          indeterminate: true,
          status: '',
        });
      }

      try {
        // Only send explicit corners if auto-detect succeeded or user adjusted them;
        // otherwise let /api/process auto-detect as a fallback.
        const cornersToSend = target.cornersReady ? target.corners : undefined;

        const result = await processPage({
          file: target.file,
          stack: currentStack,
          autoCrop: target.autoCrop,
          corners: cornersToSend,
          rotation: target.rotation,
          classical: currentClassical,
          neural: currentNeural,
          jpegQuality: 92,
          signal: controller.signal,
        });

        // Ignore superseded responses
        if (processSeqRef.current.get(pageId) !== seq) {
          URL.revokeObjectURL(result.url);
          return null;
        }

        const oldUrl = pagesRef.current.find((p) => p.id === pageId)?.processed?.url;
        const cornersChangedDuringProcess =
          (detectSeqRef.current.get(pageId) ?? 0) !== detectSeqBefore;
        const serverDetectedCorners = !target.cornersReady
          ? parseCornersHeader(result.cornersUsed)
          : null;

        setPages((prev) =>
          prev.map((p) => {
            if (p.id !== pageId) return p;
            const applyFallbackCorners =
              Boolean(serverDetectedCorners) && !cornersChangedDuringProcess && !p.cornersReady;
            return {
              ...p,
              ...(applyFallbackCorners && serverDetectedCorners
                ? {
                    corners: serverDetectedCorners,
                    cornersReady: true,
                    detectFailed: false,
                    detectMethod: result.detectMethod || p.detectMethod,
                  }
                : {}),
              processing: false,
              processed: result,
              stale: cornersChangedDuringProcess,
            };
          })
        );

        if (oldUrl && oldUrl !== result.url) {
          window.setTimeout(() => URL.revokeObjectURL(oldUrl), 1000);
        }

        addLog(
          `Polished "${target.name}" [${result.stack}] → ${result.width}×${result.height} (${formatBytes(result.blob.size)}) in ${Math.round(result.elapsedMs)} ms | steps=${result.steps}`,
          'success'
        );

        if (!opts?.silent) {
          setProgress({
            visible: true,
            label: `Polished ${result.width}×${result.height}`,
            meta: `${Math.round(result.elapsedMs)} ms`,
            percent: 100,
            indeterminate: false,
            status: 'success',
          });
          hideProgress(2000);
          showToast(`Polished in ${Math.round(result.elapsedMs)} ms`, 'success', 2400);
        }

        if (opts?.switchToCompare) {
          setActiveTab('compare');
        }
        return result;
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') {
          return null;
        }
        if (processSeqRef.current.get(pageId) !== seq) {
          return null;
        }
        const msg = err instanceof Error ? err.message : String(err);
        setPages((prev) =>
          prev.map((p) => (p.id === pageId ? { ...p, processing: false } : p))
        );
        addLog(`Process error for "${target.name}": ${msg}`, 'error');
        if (!opts?.silent) {
          setProgress({
            visible: true,
            label: 'Processing failed',
            meta: msg,
            percent: 100,
            indeterminate: false,
            status: 'error',
          });
          hideProgress(3500);
          showToast(msg, 'error', 4000);
        }
        return null;
      } finally {
        if (abortControllersRef.current.get(pageId) === controller) {
          abortControllersRef.current.delete(pageId);
        }
      }
    },
    [addLog, hideProgress, showToast]
  );

  const processAllPages = useCallback(async () => {
    const list = pagesRef.current;
    if (list.length === 0 || batchBusy) return;
    setBatchBusy(true);

    let done = 0;
    for (const p of list) {
      setProgress({
        visible: true,
        label: `Polishing page ${done + 1} of ${list.length}…`,
        meta: `${Math.round((done / list.length) * 100)}%`,
        percent: (done / list.length) * 100,
        indeterminate: false,
        status: '',
      });
      await processSinglePage(p.id, { silent: true });
      done += 1;
    }

    setBatchBusy(false);
    setProgress({
      visible: true,
      label: `Polished ${done} page${done > 1 ? 's' : ''}`,
      meta: '100%',
      percent: 100,
      indeterminate: false,
      status: 'success',
    });
    hideProgress(2200);
    showToast(`Polished all ${done} pages`, 'success');
  }, [batchBusy, processSinglePage, hideProgress, showToast]);

  const handleExportPdf = useCallback(async () => {
    const list = pagesRef.current;
    if (list.length === 0 || exportingPdf) return;
    setExportingPdf(true);

    try {
      const blobs: Blob[] = [];
      for (let i = 0; i < list.length; i += 1) {
        const page = list[i];
        if (!page.processed || page.stale) {
          setProgress({
            visible: true,
            label: `Polishing page ${i + 1}/${list.length} before PDF…`,
            meta: `${Math.round((i / list.length) * 80)}%`,
            percent: (i / list.length) * 80,
            indeterminate: false,
            status: '',
          });
          const res = await processSinglePage(page.id, { silent: true });
          if (!res) {
            throw new Error(`Failed to polish page ${i + 1}`);
          }
          blobs.push(res.blob);
        } else {
          blobs.push(page.processed.blob);
        }
      }

      setProgress({
        visible: true,
        label: `Building PDF (${blobs.length} page${blobs.length > 1 ? 's' : ''})…`,
        meta: pageSize.toUpperCase(),
        percent: 90,
        indeterminate: true,
        status: '',
      });

      const cleanName = pdfFilename.trim()
        ? pdfFilename.trim().endsWith('.pdf')
          ? pdfFilename.trim()
          : `${pdfFilename.trim()}.pdf`
        : 'scanned_document.pdf';

      const pdfBlob = await exportPdf(blobs, {
        pageSize,
        jpegQuality: pdfQuality,
        filename: cleanName,
      });

      const url = URL.createObjectURL(pdfBlob);
      const a = document.createElement('a');
      a.href = url;
      a.download = cleanName;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);

      addLog(
        `Exported "${cleanName}" (${blobs.length}p, ${pageSize}, q=${pdfQuality}%) → ${formatBytes(pdfBlob.size)}`,
        'success'
      );
      setProgress({
        visible: true,
        label: `Exported ${cleanName}`,
        meta: formatBytes(pdfBlob.size),
        percent: 100,
        indeterminate: false,
        status: 'success',
      });
      hideProgress(2500);
      showToast(`Saved ${cleanName} (${formatBytes(pdfBlob.size)})`, 'success', 3200);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      addLog(`PDF export failed: ${msg}`, 'error');
      setProgress({
        visible: true,
        label: 'PDF export failed',
        meta: msg,
        percent: 100,
        indeterminate: false,
        status: 'error',
      });
      hideProgress(4000);
      showToast(msg, 'error', 4200);
    } finally {
      setExportingPdf(false);
    }
  }, [exportingPdf, pageSize, pdfFilename, pdfQuality, processSinglePage, addLog, hideProgress, showToast]);

  const activePage = pages[activeIndex] ?? null;

  // Auto-refresh full-size Compare view when switching to Compare after tweaking Classical options
  const activePageId = activePage?.id ?? null;
  const activePageDetecting = activePage?.detecting ?? false;
  const activePageProcessing = activePage?.processing ?? false;
  const activePageNeedsRefresh = Boolean(activePage && (!activePage.processed || activePage.stale));

  useEffect(() => {
    if (
      !activePageId ||
      activeTab !== 'compare' ||
      activePageDetecting ||
      activePageProcessing ||
      batchBusy ||
      !activePageNeedsRefresh ||
      stack !== 'classical'
    ) {
      return;
    }
    processSinglePage(activePageId, { silent: true });
  }, [
    activePageId,
    activeTab,
    activePageDetecting,
    activePageProcessing,
    activePageNeedsRefresh,
    batchBusy,
    stack,
    processSinglePage,
  ]);

  // Auto-retry any corner detection that failed while the browser tab was backgrounded
  useEffect(() => {
    const retryFailedDetections = () => {
      if (document.visibilityState !== 'visible') return;
      const pending = pagesRef.current.filter(
        (p) => p.detectFailed && !p.cornersReady && !p.detecting && p.autoCrop
      );
      if (pending.length === 0) return;
      void (async () => {
        for (const p of pending) {
          const latest = pagesRef.current.find((item) => item.id === p.id);
          if (!latest || latest.cornersReady || latest.detecting) continue;
          await runDetectForPage(latest.id, latest.file, latest.rotation);
        }
      })();
    };
    document.addEventListener('visibilitychange', retryFailedDetections);
    window.addEventListener('focus', retryFailedDetections);
    return () => {
      document.removeEventListener('visibilitychange', retryFailedDetections);
      window.removeEventListener('focus', retryFailedDetections);
    };
  }, [runDetectForPage]);

  const rotateActivePage = useCallback(
    (delta: 1 | -1) => {
      if (!activePage) return;
      const nextRot = (((activePage.rotation + delta * 90) % 360 + 360) % 360) as RotationDeg;
      const needsRedetect = !activePage.cornersReady && activePage.autoCrop;
      detectSeqRef.current.set(
        activePage.id,
        (detectSeqRef.current.get(activePage.id) ?? 0) + 1
      );
      setPages((prev) =>
        prev.map((p) =>
          p.id === activePage.id
            ? {
                ...p,
                rotation: nextRot,
                width: p.height,
                height: p.width,
                corners: rotateCorners(p.corners, delta),
                detecting: needsRedetect ? true : false,
                stale: p.processed ? true : p.stale,
              }
            : p
        )
      );
      if (needsRedetect) {
        void runDetectForPage(activePage.id, activePage.file, nextRot);
      }
    },
    [activePage, runDetectForPage]
  );

  const movePage = useCallback((idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    setPages((prev) => {
      if (target < 0 || target >= prev.length) return prev;
      const copy = [...prev];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      return copy;
    });
    setActiveIndex(target);
  }, []);

  const deletePage = useCallback(
    (idx: number) => {
      const removed = pagesRef.current[idx];
      if (removed) {
        abortControllersRef.current.get(removed.id)?.abort();
        abortControllersRef.current.delete(removed.id);
        processSeqRef.current.delete(removed.id);
        detectSeqRef.current.delete(removed.id);
        detectPromisesRef.current.delete(removed.id);
        URL.revokeObjectURL(removed.originalUrl);
        if (removed.processed?.url) URL.revokeObjectURL(removed.processed.url);
      }
      setPages((prev) => prev.filter((_, i) => i !== idx));
      setActiveIndex((cur) => {
        const nextLen = pagesRef.current.length - 1;
        if (nextLen <= 0) return 0;
        return Math.min(cur, nextLen - 1);
      });
    },
    []
  );

  const downloadActiveJpg = useCallback(() => {
    if (!activePage?.processed) return;
    const baseName = activePage.name.replace(/\.[^.]+$/, '') || `page_${activeIndex + 1}`;
    const filename = `${baseName}_scanned.jpg`;
    const a = document.createElement('a');
    a.href = activePage.processed.url;
    a.download = filename;
    a.click();
    addLog(`Downloaded "${filename}" (${formatBytes(activePage.processed.blob.size)})`, 'success');
    showToast(`Saved ${filename}`, 'success', 2400);
  }, [activePage, activeIndex, addLog, showToast]);

  // Global drag-drop & paste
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
      if (e.dataTransfer?.files?.length) {
        addFiles(e.dataTransfer.files);
      }
    };
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const pasted: File[] = [];
      for (const item of Array.from(items)) {
        if (item.type.startsWith('image/')) {
          const f = item.getAsFile();
          if (f) pasted.push(f);
        }
      }
      if (pasted.length > 0) addFiles(pasted);
    };

    window.addEventListener('dragover', onDragOver);
    window.addEventListener('dragleave', onDragLeave);
    window.addEventListener('drop', onDrop);
    window.addEventListener('paste', onPaste);
    return () => {
      window.removeEventListener('dragover', onDragOver);
      window.removeEventListener('dragleave', onDragLeave);
      window.removeEventListener('drop', onDrop);
      window.removeEventListener('paste', onPaste);
    };
  }, [addFiles]);

  const stackLabel = stack === 'classical' ? 'Classical' : 'Neural';
  const readyCount = pages.filter((p) => Boolean(p.processed) && !p.stale).length;
  const activeDims = activePage?.processed
    ? `${activePage.processed.width}×${activePage.processed.height}`
    : activePage && activePage.width > 0
    ? `${activePage.width}×${activePage.height}`
    : null;

  return (
    <div className="h-dvh w-full flex flex-col bg-ctp-crust text-ctp-text overflow-hidden">
      {/* Hidden native file pickers */}
      <input
        ref={inputCameraRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.length) addFiles(e.target.files);
          e.target.value = '';
        }}
      />
      <input
        ref={inputGalleryRef}
        type="file"
        accept="image/*"
        multiple
        className="hidden"
        onChange={(e) => {
          if (e.target.files?.length) addFiles(e.target.files);
          e.target.value = '';
        }}
      />

      {/* Sticky Top App Bar */}
      <header
        className="shrink-0 z-20 flex items-center justify-between gap-2 px-3 sm:px-4 py-2 bg-ctp-base border-b border-ctp-surface1"
        style={{ paddingTop: 'max(0.5rem, env(safe-area-inset-top, 0px))' }}
      >
        <div className="flex items-center gap-2 min-w-0">
          <span className="w-2.5 h-2.5 rounded-full bg-ctp-mauve shadow-[0_0_10px_rgba(97,212,255,0.75)] shrink-0" />
          <h1 className="text-[15px] sm:text-base font-semibold tracking-tight text-ctp-text truncate">
            DocScan
          </h1>
          {pages.length > 0 && (
            <span className="hidden xs:inline-flex items-center rounded-full bg-ctp-surface0 border border-ctp-surface1 px-2.5 py-0.5 text-[11px] font-medium tabular-nums text-ctp-lavender truncate">
              {activeDims ? `${activeDims} · ` : ''}
              {stackLabel} · {pages.length}p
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
            <span className="hidden sm:inline">Log</span>
            {logs.length > 0 && (
              <span className="rounded-full bg-ctp-surface0 px-1.5 text-[10px] tabular-nums text-ctp-subtext1">
                {logs.length}
              </span>
            )}
          </button>

          {pages.length > 0 && (
            <>
              <button
                type="button"
                onClick={() => inputCameraRef.current?.click()}
                className="inline-flex items-center gap-1 rounded-lg border border-ctp-surface1 px-2 py-1.5 text-xs font-medium text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text transition active:scale-95 cursor-pointer"
                title="Take photo with camera"
                aria-label="Take photo with camera"
              >
                <Camera className="w-3.5 h-3.5 text-ctp-mauve" />
                <span className="hidden sm:inline">Camera</span>
              </button>

              <button
                type="button"
                onClick={() => inputGalleryRef.current?.click()}
                className="inline-flex items-center gap-1 rounded-lg border border-ctp-surface1 px-2 py-1.5 text-xs font-medium text-ctp-subtext0 hover:bg-ctp-surface0 hover:text-ctp-text transition active:scale-95 cursor-pointer"
                title="Add photos from gallery"
                aria-label="Add photos from gallery"
              >
                <ImagePlus className="w-3.5 h-3.5 text-ctp-lavender" />
                <span className="hidden sm:inline">Gallery</span>
              </button>

              <button
                type="button"
                disabled={exportingPdf || batchBusy}
                onClick={handleExportPdf}
                className="inline-flex items-center gap-1.5 rounded-lg bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust px-3 py-1.5 text-xs sm:text-sm font-semibold transition active:scale-95 disabled:opacity-55 cursor-pointer"
              >
                {exportingPdf ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <FileDown className="w-4 h-4" />
                )}
                <span>Export PDF</span>
              </button>
            </>
          )}
        </div>
      </header>

      {/* Progress Bar */}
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
              style={
                progress.indeterminate
                  ? undefined
                  : { width: `${Math.max(0, Math.min(100, progress.percent))}%` }
              }
            />
          </div>
        </div>
      )}

      {/* Main Workspace */}
      {!activePage ? (
        <main
          className="flex-1 flex items-center justify-center p-5"
          style={{
            background: 'radial-gradient(circle at center, #0a0a0a 0%, #000000 100%)',
          }}
        >
          <div
            className={`w-full max-w-md rounded-2xl border-2 border-dashed p-7 sm:p-9 text-center transition-colors ${
              dragOver
                ? 'border-ctp-mauve bg-ctp-mauve/10'
                : 'border-ctp-surface1 bg-ctp-base'
            }`}
          >
            <div className="mx-auto mb-4 w-14 h-14 rounded-2xl bg-ctp-surface0/80 border border-ctp-surface1 flex items-center justify-center text-ctp-mauve">
              <Upload className="w-7 h-7" />
            </div>
            <h2 className="text-lg font-semibold text-ctp-text mb-1.5">
              Scan, drop, or paste pages
            </h2>
            <p className="text-xs sm:text-sm text-ctp-subtext0 mb-6 leading-relaxed">
              Auto-detect document corners, dewarp &amp; remove shadows with Classical or Neural stacks, and export a crisp multi-page PDF.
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
                <span>Choose Photos</span>
              </button>
            </div>
          </div>
        </main>
      ) : (
        <section className="flex-1 min-h-0 flex flex-col">
          {/* Interactive Stage (separated by tab so Compare gets full mobile viewport) */}
          {activeTab === 'stack' ? (
            <div
              className="flex-1 min-h-0 overflow-y-auto px-3.5 sm:px-5 py-4"
              style={{
                background: 'radial-gradient(circle at center, #0a0a0a 0%, #000000 100%)',
              }}
            >
              <div className="max-w-xl mx-auto space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-ctp-text">
                      Polishment Stack
                    </h2>
                    <p className="text-[11px] text-ctp-subtext0">
                      Tune filters for {activePage.name}, then preview full-size in Compare.
                    </p>
                  </div>
                  {activePage.processed && (
                    <span className="shrink-0 rounded-full bg-ctp-surface0 border border-ctp-surface1 px-2.5 py-1 text-[11px] tabular-nums text-ctp-teal font-medium">
                      {Math.round(activePage.processed.elapsedMs)} ms
                    </span>
                  )}
                </div>

                {/* Segmented Stack Toggle */}
                <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-ctp-base border border-ctp-surface1">
                  <button
                    type="button"
                    onClick={() => {
                      if (stack !== 'classical') {
                        setStack('classical');
                        markAllProcessedStale();
                      }
                    }}
                    className={`rounded-lg py-2 px-3 text-left transition cursor-pointer ${
                      stack === 'classical'
                        ? 'bg-ctp-mauve text-ctp-crust shadow'
                        : 'text-ctp-subtext0 hover:text-ctp-text'
                    }`}
                  >
                    <div className="text-xs font-semibold leading-tight">Classical</div>
                    <div
                      className={`text-[10px] leading-tight truncate mt-0.5 ${
                        stack === 'classical' ? 'text-ctp-crust/80' : 'text-ctp-overlay1'
                      }`}
                    >
                      Fast &amp; Sharp — flat pages
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      if (stack !== 'neural') {
                        setStack('neural');
                        markAllProcessedStale();
                      }
                    }}
                    className={`rounded-lg py-2 px-3 text-left transition cursor-pointer ${
                      stack === 'neural'
                        ? 'bg-ctp-mauve text-ctp-crust shadow'
                        : 'text-ctp-subtext0 hover:text-ctp-text'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-xs font-semibold leading-tight">
                      <span>Neural</span>
                      {health && !health.stacks.neural.available && (
                        <span className="rounded bg-ctp-red/20 text-ctp-red px-1 text-[9px]">
                          Off
                        </span>
                      )}
                    </div>
                    <div
                      className={`text-[10px] leading-tight truncate mt-0.5 ${
                        stack === 'neural' ? 'text-ctp-crust/80' : 'text-ctp-overlay1'
                      }`}
                    >
                      Curved &amp; Shadows — UVDoc + GCDRNet
                    </div>
                  </button>
                </div>

                {stack === 'classical' ? (
                  <div className="rounded-2xl bg-ctp-base border border-ctp-surface1 p-3.5 space-y-3.5">
                    {/* Mode Pills */}
                    <div className="flex items-center gap-1.5 flex-wrap">
                      {CLASSICAL_MODES.map((m) => {
                        const active = classical.mode === m.id;
                        return (
                          <button
                            key={m.id}
                            type="button"
                            onClick={() => {
                              setClassical((c) => ({ ...c, mode: m.id }));
                              markAllProcessedStale();
                            }}
                            className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition cursor-pointer ${
                              active
                                ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve font-semibold'
                                : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
                            }`}
                          >
                            {m.label}
                          </button>
                        );
                      })}
                    </div>

                    {/* Sliders */}
                    {classical.mode === 'raw' ? (
                      <div className="text-xs text-ctp-subtext0 bg-ctp-mantle border border-ctp-surface1/60 rounded-xl px-3 py-2.5">
                        Raw mode keeps the perspective-cropped photo without lighting or color filters.
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <div className="flex items-center gap-3">
                          <span className="text-xs text-ctp-subtext0 w-24 shrink-0">
                            Uneven Light
                          </span>
                          <input
                            type="range"
                            min={0}
                            max={1}
                            step={0.05}
                            value={classical.lightBalance}
                            onChange={(e) => {
                              setClassical((c) => ({
                                ...c,
                                lightBalance: parseFloat(e.target.value),
                              }));
                              markAllProcessedStale();
                            }}
                            aria-label="Uneven lighting removal strength"
                            className="ctp-slider flex-1"
                          />
                          <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-1 text-xs tabular-nums">
                            {Math.round(classical.lightBalance * 100)}%
                          </span>
                        </div>

                        <div className="flex items-center gap-3">
                          <span className="text-xs text-ctp-subtext0 w-24 shrink-0">
                            Shadows
                          </span>
                          <input
                            type="range"
                            min={0}
                            max={1}
                            step={0.05}
                            value={classical.shadowStrength}
                            onChange={(e) => {
                              setClassical((c) => ({
                                ...c,
                                shadowStrength: parseFloat(e.target.value),
                              }));
                              markAllProcessedStale();
                            }}
                            aria-label="Shadow removal strength"
                            className="ctp-slider flex-1"
                          />
                          <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-1 text-xs tabular-nums">
                            {Math.round(classical.shadowStrength * 100)}%
                          </span>
                        </div>

                        <div className="flex items-center gap-3">
                          <span className="text-xs text-ctp-subtext0 w-24 shrink-0">
                            Contrast
                          </span>
                          <input
                            type="range"
                            min={0.5}
                            max={2}
                            step={0.05}
                            value={classical.contrast}
                            onChange={(e) => {
                              setClassical((c) => ({
                                ...c,
                                contrast: parseFloat(e.target.value),
                              }));
                              markAllProcessedStale();
                            }}
                            aria-label="Contrast"
                            className="ctp-slider flex-1"
                          />
                          <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-1 text-xs tabular-nums">
                            {classical.contrast.toFixed(2)}
                          </span>
                        </div>

                        <div className="flex items-center gap-3">
                          <span className="text-xs text-ctp-subtext0 w-24 shrink-0">
                            Sharpen
                          </span>
                          <input
                            type="range"
                            min={0}
                            max={2}
                            step={0.1}
                            value={classical.sharpen}
                            onChange={(e) => {
                              setClassical((c) => ({
                                ...c,
                                sharpen: parseFloat(e.target.value),
                              }));
                              markAllProcessedStale();
                            }}
                            aria-label="Sharpen"
                            className="ctp-slider flex-1"
                          />
                          <span className="min-w-[46px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-2 py-1 text-xs tabular-nums">
                            {classical.sharpen.toFixed(1)}
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="rounded-2xl bg-ctp-base border border-ctp-surface1 p-3.5 space-y-3">
                    {/* Neural toggle pills */}
                    <div className="flex items-center gap-2 flex-wrap">
                      {[
                        {
                          key: 'dewarp' as const,
                          label: 'Dewarp (UVDoc)',
                          val: neural.dewarp,
                        },
                        {
                          key: 'unshadow' as const,
                          label: 'Deshadow (GCDRNet)',
                          val: neural.unshadow,
                        },
                        {
                          key: 'flattenLighting' as const,
                          label: 'Uneven Light',
                          val: neural.flattenLighting,
                        },
                        {
                          key: 'polishWhite' as const,
                          label: 'White Polish',
                          val: neural.polishWhite,
                        },
                      ].map((item) => (
                        <button
                          key={item.key}
                          type="button"
                          onClick={() => {
                            setNeural((n) => ({ ...n, [item.key]: !n[item.key] }));
                            markAllProcessedStale();
                          }}
                          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium border transition cursor-pointer ${
                            item.val
                              ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve font-semibold'
                              : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
                          }`}
                        >
                          {item.val && <Check className="w-3.5 h-3.5" />}
                          <span>{item.label}</span>
                        </button>
                      ))}
                    </div>

                    {/* Deblur selector */}
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs text-ctp-subtext0 mr-1">Deblur</span>
                      {DEBLUR_MODES.map((d) => {
                        const active = neural.deblur === d.id;
                        return (
                          <button
                            key={d.id}
                            type="button"
                            onClick={() => {
                              setNeural((n) => ({ ...n, deblur: d.id }));
                              markAllProcessedStale();
                            }}
                            className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition cursor-pointer ${
                              active
                                ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve font-semibold'
                                : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
                            }`}
                          >
                            {d.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Action buttons */}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={batchBusy}
                    onClick={() => processSinglePage(activePage.id, { switchToCompare: true })}
                    className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust font-semibold py-2.5 px-4 text-sm transition active:scale-[0.98] disabled:opacity-60 cursor-pointer"
                  >
                    {activePage.processing ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Sparkles className="w-4 h-4" />
                    )}
                    <span>
                      {activePage.processing
                        ? 'Polishing…'
                        : 'Apply & Preview'}
                    </span>
                  </button>

                  {pages.length > 1 && (
                    <button
                      type="button"
                      disabled={batchBusy}
                      onClick={processAllPages}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 text-ctp-text font-medium py-2.5 px-4 text-sm transition active:scale-[0.98] disabled:opacity-60 cursor-pointer"
                    >
                      {batchBusy && <Loader2 className="w-4 h-4 animate-spin" />}
                      <span>Polish All ({pages.length})</span>
                    </button>
                  )}
                </div>

                {activePage.processed && (
                  <div className="flex items-center justify-between gap-2 text-[11px] text-ctp-subtext0 bg-ctp-base/80 border border-ctp-surface1/60 rounded-xl px-3 py-2">
                    <span className="truncate">
                      Last run: <span className="text-ctp-text">{activePage.processed.steps || 'none'}</span>
                    </span>
                    {activePage.stale && (
                      <span className="shrink-0 rounded bg-ctp-yellow/20 text-ctp-yellow px-1.5 py-0.5 text-[10px] font-semibold">
                        Changed
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          ) : activeTab === 'corners' || (!activePage.processed && activeTab !== 'compare') ? (
            <QuadStage
              imageUrl={activePage.originalUrl}
              rotation={activePage.rotation}
              corners={activePage.corners}
              detecting={activePage.detecting}
              detectMethod={activePage.detectMethod}
              onChange={(nextCorners) => {
                detectSeqRef.current.set(
                  activePage.id,
                  (detectSeqRef.current.get(activePage.id) ?? 0) + 1
                );
                setPages((prev) =>
                  prev.map((p) =>
                    p.id === activePage.id
                      ? {
                          ...p,
                          corners: nextCorners,
                          autoCrop: true,
                          cornersReady: true,
                          detectFailed: false,
                          detecting: false,
                          stale: p.processed ? true : p.stale,
                        }
                      : p
                  )
                );
              }}
            />
          ) : (
            <CompareStage
              page={activePage}
              stackLabel={stackLabel}
              onProcessNow={() => processSinglePage(activePage.id)}
              onDownloadJpg={downloadActiveJpg}
            />
          )}

          {/* Multi-page Thumbnail Strip */}
          <PageStrip
            pages={pages}
            activeIndex={activeIndex}
            onSelect={setActiveIndex}
            onMove={movePage}
            onDelete={deletePage}
            onAddCamera={() => inputCameraRef.current?.click()}
            onAddGallery={() => inputGalleryRef.current?.click()}
          />

          {/* Bottom Tool Drawer */}
          <div className="shrink-0 bg-ctp-mantle border-t border-ctp-surface1">
            {activeTab === 'corners' && (
              <div className="max-w-2xl mx-auto px-3 pt-2.5 pb-2 space-y-2">
                <div className="grid grid-cols-4 gap-1.5">
                  <button
                    type="button"
                    disabled={activePage.detecting}
                    onClick={() =>
                      runDetectForPage(activePage.id, activePage.file, activePage.rotation)
                    }
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 disabled:opacity-50 transition cursor-pointer"
                  >
                    {activePage.detecting ? (
                      <Loader2 className="w-4 h-4 animate-spin text-ctp-mauve" />
                    ) : (
                      <ScanLine className="w-4 h-4 text-ctp-mauve" />
                    )}
                    <span>Auto Detect</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      detectSeqRef.current.set(
                        activePage.id,
                        (detectSeqRef.current.get(activePage.id) ?? 0) + 1
                      );
                      setPages((prev) =>
                        prev.map((p) =>
                          p.id === activePage.id
                            ? {
                                ...p,
                                corners: FULL_FRAME_CORNERS.map((pt) => [...pt]) as Corners,
                                cornersReady: true,
                                detectFailed: false,
                                detecting: false,
                                stale: p.processed ? true : p.stale,
                              }
                            : p
                        )
                      );
                    }}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <Maximize2 className="w-4 h-4" />
                    <span>Full Frame</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => rotateActivePage(-1)}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>-90°</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => rotateActivePage(1)}
                    className="flex flex-col sm:flex-row items-center justify-center gap-1 rounded-xl bg-ctp-surface0 hover:bg-ctp-surface1 border border-ctp-surface1 py-2 px-2 text-[11px] sm:text-xs font-medium text-ctp-text active:scale-95 transition cursor-pointer"
                  >
                    <RotateCw className="w-4 h-4" />
                    <span>+90°</span>
                  </button>
                </div>

                <button
                  type="button"
                  disabled={activePage.processing}
                  onClick={() => processSinglePage(activePage.id, { switchToCompare: true })}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust font-semibold py-2.5 px-4 text-xs sm:text-sm transition active:scale-[0.99] disabled:opacity-60 cursor-pointer"
                >
                  {activePage.processing ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Sparkles className="w-4 h-4" />
                  )}
                  <span>
                    {activePage.processing
                      ? 'Polishing…'
                      : `Apply & Polish (${stackLabel})`}
                  </span>
                </button>
              </div>
            )}

            {activeTab === 'pdf' && (
              <div className="max-w-2xl mx-auto px-3 pt-2.5 pb-2 space-y-2.5">
                {/* Filename + Ready summary */}
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={pdfFilename}
                    onChange={(e) => setPdfFilename(e.target.value)}
                    aria-label="PDF filename"
                    placeholder="scanned_document.pdf"
                    className="flex-1 min-w-0 rounded-xl bg-ctp-base border border-ctp-surface1 focus:border-ctp-mauve focus:outline-none px-3 py-1.5 text-xs text-ctp-text"
                  />
                  <span className="shrink-0 rounded-full bg-ctp-surface0 border border-ctp-surface1 px-2.5 py-1 text-[11px] tabular-nums text-ctp-subtext1">
                    {readyCount}/{pages.length} ready
                  </span>
                </div>

                {/* Page Size + Quality */}
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[11px] text-ctp-subtext0 mr-0.5">Size</span>
                    {PAGE_SIZES.map((sz) => {
                      const active = pageSize === sz.id;
                      return (
                        <button
                          key={sz.id}
                          type="button"
                          onClick={() => setPageSize(sz.id)}
                          className={`rounded-lg px-2.5 py-1 text-xs font-medium border transition cursor-pointer ${
                            active
                              ? 'bg-ctp-mauve/20 border-ctp-mauve text-ctp-mauve font-semibold'
                              : 'bg-ctp-surface0 border-ctp-surface1 text-ctp-subtext0 hover:text-ctp-text'
                          }`}
                        >
                          {sz.label}
                        </button>
                      );
                    })}
                  </div>

                  <div className="flex items-center gap-2 flex-1 min-w-[160px]">
                    <span className="text-[11px] text-ctp-subtext0 shrink-0">Quality</span>
                    <input
                      type="range"
                      min={60}
                      max={100}
                      step={5}
                      value={pdfQuality}
                      onChange={(e) => setPdfQuality(parseInt(e.target.value, 10) || 90)}
                      aria-label="PDF JPEG quality"
                      className="ctp-slider flex-1"
                    />
                    <span className="min-w-[54px] text-center rounded-lg bg-ctp-surface0 border border-ctp-surface1 px-1.5 py-0.5 text-[11px] tabular-nums text-ctp-text">
                      {pdfQuality === 100 ? 'Lossless' : `${pdfQuality}%`}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={exportingPdf || batchBusy}
                  onClick={handleExportPdf}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-ctp-mauve hover:bg-ctp-lavender text-ctp-crust font-semibold py-2.5 px-4 text-xs sm:text-sm transition active:scale-[0.99] disabled:opacity-60 cursor-pointer"
                >
                  {exportingPdf ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <FileDown className="w-4 h-4" />
                  )}
                  <span>
                    {exportingPdf
                      ? 'Building PDF…'
                      : `Export PDF (${pages.length} page${pages.length > 1 ? 's' : ''})`}
                  </span>
                </button>
              </div>
            )}

            {/* Mobile-First 4-Tab Bottom Navigation Bar */}
            <nav
              aria-label="Scanner tools"
              className="grid grid-cols-4 bg-ctp-base border-t border-ctp-surface1"
              style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
            >
              {[
                {
                  id: 'corners' as const,
                  label: 'Corners',
                  Icon: Crop,
                  dot: Boolean(activePage.detectMethod),
                },
                {
                  id: 'stack' as const,
                  label: 'Stack',
                  Icon: Sparkles,
                  dot: stack === 'neural',
                },
                {
                  id: 'compare' as const,
                  label: 'Compare',
                  Icon: Eye,
                  dot: Boolean(activePage.processed),
                },
                {
                  id: 'pdf' as const,
                  label: 'PDF',
                  Icon: FileText,
                  dot: pages.length > 1,
                },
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
