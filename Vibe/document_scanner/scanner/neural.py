"""Stack 2: Neural document dewarping, unshadowing, and deblurring via rapid-undistorted."""

from __future__ import annotations

import importlib.util
import tempfile
import threading
from pathlib import Path

import cv2
import numpy as np
import yaml

from scanner.classical import remove_uneven_lighting

VALID_DEBLUR = {"none", "bilateral", "nafdpm"}

# Tile images larger than ~2.0 MP when running full-res neural models (GCDRNet / NAFDPM)
# on GPU so 4 GB laptop GPUs (e.g. RTX 3050 Ti) never hit CUDA OOM.
_CUDA_MAX_DIRECT_PIXELS = 2_000_000
_CUDA_TILE_SIZE = 1280
_CUDA_TILE_OVERLAP = 96

_engine_lock = threading.Lock()
_engine = None
_engine_device = "cpu"
_cpu_engine = None
_ep_patched = False


def _cuda_available() -> bool:
    """Return True if ONNX Runtime CUDAExecutionProvider is available."""
    try:
        import onnxruntime as ort

        return ort.get_device() == "GPU" and "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def is_neural_available() -> bool:
    """Return True if rapid_undistorted is installed."""
    return importlib.util.find_spec("rapid_undistorted") is not None


def is_neural_loaded() -> bool:
    """Return True if the neural InferenceEngine singleton has been initialized."""
    return _engine is not None


def get_neural_device() -> str:
    """Return active device for neural inference ('cuda' or 'cpu')."""
    if _engine is not None:
        return _engine_device
    return "cuda" if _cuda_available() else "cpu"


def _patch_rapid_undistorted() -> None:
    """Patch rapid_undistorted for VRAM-friendly CUDA EP and fast OpenCV UVDoc remap."""
    global _ep_patched
    if _ep_patched:
        return

    import rapid_undistorted.unwrap_predictor as uw
    import rapid_undistorted.utils.infer_engine as ie

    def _vram_friendly_get_ep_list(self):
        cpu_opts = {"arena_extend_strategy": "kSameAsRequested"}
        ep_list = [(ie.EP.CPU_EP.value, cpu_opts)]

        self.use_cuda = self._check_cuda()
        if self.use_cuda:
            cuda_opts = {
                "device_id": 0,
                "arena_extend_strategy": "kSameAsRequested",
                "cudnn_conv_algo_search": "HEURISTIC",
                "cudnn_conv_use_max_workspace": "0",
                "do_copy_in_default_stream": True,
            }
            ep_list.insert(0, (ie.EP.CUDA_EP.value, cuda_opts))

        self.use_directml = self._check_dml()
        if self.use_directml:
            dml_opts = {"device_id": 0} if self.use_cuda else cpu_opts
            ep_list.insert(0, (ie.EP.DIRECTML_EP.value, dml_opts))
        return ep_list

    def _fast_uvdoc_postprocess(self, img: np.ndarray, size: tuple[int, int], output: np.ndarray) -> np.ndarray:
        """Replace scipy.ndimage.map_coordinates loops with OpenCV resize + remap (~30x faster)."""
        out_w, out_h = int(size[0]), int(size[1])
        # output shape: (1, 2, grid_h, grid_w) in [-1, 1]
        grid_xy = np.transpose(output[0], (1, 2, 0)).astype(np.float32)
        up_grid = cv2.resize(grid_xy, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
        map_x = (up_grid[:, :, 0] + 1.0) * (float(out_w - 1) * 0.5)
        map_y = (up_grid[:, :, 1] + 1.0) * (float(out_h - 1) * 0.5)
        remapped = cv2.remap(
            img.astype(np.float32),
            map_x,
            map_y,
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0.0, 0.0, 0.0),
        )
        return remapped * 255.0

    ie.OrtInferSession._get_ep_list = _vram_friendly_get_ep_list
    uw.UVDocPredictor.postprocess = _fast_uvdoc_postprocess
    _ep_patched = True


def _build_engine(*, use_cuda: bool):
    """Instantiate rapid_undistorted InferenceEngine with unused models skipped."""
    _patch_rapid_undistorted()
    import rapid_undistorted.inference as rui

    with open(rui.default_config, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    # Drop unused binarize task to save VRAM and startup time.
    cfg.get("tasks", {}).pop("binarize", None)
    for task_cfg in cfg.get("tasks", {}).values():
        for model_cfg in task_cfg.get("models", []):
            if "use_cuda" in model_cfg:
                model_cfg["use_cuda"] = use_cuda
            for sub_cfg in model_cfg.get("sub_models", []):
                if "use_cuda" in sub_cfg:
                    sub_cfg["use_cuda"] = use_cuda

    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as tf:
        yaml.safe_dump(cfg, tf)
        cfg_path = tf.name
    try:
        return rui.InferenceEngine(config_path=cfg_path)
    finally:
        Path(cfg_path).unlink(missing_ok=True)


def _get_engine():
    """Lazy-load and cache the rapid_undistorted InferenceEngine singleton (CUDA when available)."""
    global _engine, _engine_device
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            if _cuda_available():
                try:
                    _engine = _build_engine(use_cuda=True)
                    _engine_device = "cuda"
                except Exception:
                    _engine = _build_engine(use_cuda=False)
                    _engine_device = "cpu"
            else:
                _engine = _build_engine(use_cuda=False)
                _engine_device = "cpu"
    return _engine


def _get_cpu_engine():
    """Lazy-load CPU fallback engine if a CUDA inference call hits OOM."""
    global _cpu_engine
    if _cpu_engine is None:
        _cpu_engine = _build_engine(use_cuda=False)
    return _cpu_engine


def _run_tiled(
    model_fn,
    img_bgr: np.ndarray,
    *,
    tile_size: int = _CUDA_TILE_SIZE,
    overlap: int = _CUDA_TILE_OVERLAP,
) -> np.ndarray:
    """Run a full-res neural model in smoothly feathered overlapping tiles to bound VRAM."""
    h, w = img_bgr.shape[:2]
    step = max(64, tile_size - overlap)
    acc = np.zeros((h, w, 3), dtype=np.float32)
    wgt = np.zeros((h, w, 1), dtype=np.float32)

    ys = list(range(0, max(1, h - tile_size + 1), step))
    if ys[-1] + tile_size < h:
        ys.append(max(0, h - tile_size))
    xs = list(range(0, max(1, w - tile_size + 1), step))
    if xs[-1] + tile_size < w:
        xs.append(max(0, w - tile_size))

    for y0 in ys:
        y1 = min(h, y0 + tile_size)
        for x0 in xs:
            x1 = min(w, x0 + tile_size)
            patch, _ = model_fn(img_bgr[y0:y1, x0:x1])
            ph, pw = patch.shape[:2]
            wy = np.ones(ph, dtype=np.float32)
            wx = np.ones(pw, dtype=np.float32)
            if y0 > 0:
                ramp = min(overlap, ph // 2)
                wy[:ramp] = np.linspace(0.0, 1.0, ramp, dtype=np.float32)
            if y1 < h:
                ramp = min(overlap, ph // 2)
                wy[-ramp:] = np.linspace(1.0, 0.0, ramp, dtype=np.float32)
            if x0 > 0:
                ramp = min(overlap, pw // 2)
                wx[:ramp] = np.linspace(0.0, 1.0, ramp, dtype=np.float32)
            if x1 < w:
                ramp = min(overlap, pw // 2)
                wx[-ramp:] = np.linspace(1.0, 0.0, ramp, dtype=np.float32)
            w2d = (wy[:, None] * wx[None, :])[:, :, None]
            acc[y0:y1, x0:x1] += patch.astype(np.float32) * w2d
            wgt[y0:y1, x0:x1] += w2d

    return np.clip(acc / np.maximum(wgt, 1e-6), 0.0, 255.0).astype(np.uint8)


def _run_tasks(engine, img_bgr: np.ndarray, task_list: list[str | tuple[str, str]], *, is_cuda: bool) -> np.ndarray:
    """Execute neural tasks sequentially, tiling large full-res models on CUDA."""
    out = img_bgr
    for task in task_list:
        if isinstance(task, tuple):
            task_name, model_type = task
        else:
            task_name = task
            model_type = next(iter(engine.models[task_name]))
        model_instance = engine.models[task_name][model_type]

        needs_tiling = (
            is_cuda
            and task_name in ("unshadow", "unblur")
            and model_type in ("GCDnet", "NAFDPM")
            and (out.shape[0] * out.shape[1] > _CUDA_MAX_DIRECT_PIXELS)
        )
        if needs_tiling:
            out = _run_tiled(model_instance, out)
        else:
            out, _ = model_instance(out)
        if out.dtype != np.uint8:
            out = np.clip(out, 0, 255).astype(np.uint8)
    return out


def _polish_white_point(img_bgr: np.ndarray) -> np.ndarray:
    """Gently lift paper highlights to clean white without crushing color ink."""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    low_val = float(np.percentile(l_ch, 0.5))
    high_val = float(np.percentile(l_ch, 98.5))
    if high_val > low_val + 1.0:
        stretched = (l_ch.astype(np.float32) - low_val) * (255.0 / (high_val - low_val))
        l_ch = np.clip(stretched, 0.0, 255.0).astype(np.uint8)
    merged = cv2.merge([l_ch, a_ch, b_ch])
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def process_neural(
    img_bgr: np.ndarray,
    *,
    dewarp: bool = True,
    unshadow: bool = True,
    flatten_lighting: bool = True,
    deblur: str = "bilateral",
    polish_white: bool = True,
) -> tuple[np.ndarray, list[str]]:
    """Process a document image using rapid-undistorted neural models."""
    if deblur not in VALID_DEBLUR:
        raise ValueError(f"Invalid deblur option {deblur!r}; expected one of {sorted(VALID_DEBLUR)}")

    task_list: list[str | tuple[str, str]] = []
    steps: list[str] = []

    if dewarp:
        task_list.append("unwrap")
        steps.append("dewarp(UVDoc)")
    if unshadow:
        task_list.append("unshadow")
        steps.append("unshadow(GCDRNet)")
    if deblur == "bilateral":
        task_list.append(("unblur", "OpenCvBilateral"))
        steps.append("deblur(bilateral)")
    elif deblur == "nafdpm":
        task_list.append(("unblur", "NAFDPM"))
        steps.append("deblur(nafdpm)")

    if task_list:
        engine = _get_engine()
        with _engine_lock:
            is_cuda = _engine_device == "cuda"
            try:
                out = _run_tasks(engine, img_bgr, task_list, is_cuda=is_cuda)
            except Exception:
                if not is_cuda:
                    raise
                # Automatic CPU fallback if CUDA runs out of VRAM
                cpu_eng = _get_cpu_engine()
                out = _run_tasks(cpu_eng, img_bgr, task_list, is_cuda=False)
                steps.append("cpu-fallback")
    else:
        out = img_bgr.copy()

    if out.ndim == 2:
        out = cv2.cvtColor(out, cv2.COLOR_GRAY2BGR)
    elif out.shape[2] == 4:
        out = cv2.cvtColor(out, cv2.COLOR_BGRA2BGR)

    if out.dtype != np.uint8:
        out = np.clip(out, 0, 255).astype(np.uint8)

    if flatten_lighting:
        out, light_steps = remove_uneven_lighting(
            out,
            light_balance=0.95,
            shadow_strength=0.45 if unshadow else 0.85,
        )
        steps.extend(light_steps)

    if polish_white:
        out = _polish_white_point(out)
        steps.append("polish-white")

    return out, steps
