"""Image loading, rotation, document corner detection, and perspective warp."""

from __future__ import annotations

import importlib.util
import io
import threading
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

FULL_FRAME_CORNERS: list[list[float]] = [
    [0.0, 0.0],
    [1.0, 0.0],
    [1.0, 1.0],
    [0.0, 1.0],
]

_docaligner_lock = threading.Lock()
_docaligner_model = None
_docaligner_device = "cpu"


def _cuda_available() -> bool:
    """Return True if ONNX Runtime CUDAExecutionProvider is available."""
    try:
        import onnxruntime as ort

        return ort.get_device() == "GPU" and "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def get_detect_device() -> str:
    """Return active device for DocAligner ('cuda' or 'cpu')."""
    if _docaligner_model is not None:
        return _docaligner_device
    return "cuda" if _cuda_available() else "cpu"


def is_docaligner_available() -> bool:
    """Return True if docaligner-docsaid is importable."""
    return importlib.util.find_spec("docaligner") is not None


def _get_docaligner():
    """Lazy-load and cache the DocAligner heatmap singleton (using CUDA when available)."""
    global _docaligner_model, _docaligner_device
    if _docaligner_model is not None:
        return _docaligner_model
    with _docaligner_lock:
        if _docaligner_model is None:
            import capybara as cb
            from docaligner import DocAligner, ModelType

            if _cuda_available():
                try:
                    _docaligner_model = DocAligner(
                        model_type=ModelType.heatmap,
                        backend=cb.Backend.cuda,
                    )
                    _docaligner_device = "cuda"
                except Exception:
                    _docaligner_model = DocAligner(
                        model_type=ModelType.heatmap,
                        backend=cb.Backend.cpu,
                    )
                    _docaligner_device = "cpu"
            else:
                _docaligner_model = DocAligner(
                    model_type=ModelType.heatmap,
                    backend=cb.Backend.cpu,
                )
                _docaligner_device = "cpu"
    return _docaligner_model


def load_image_bgr(data: bytes | Path) -> np.ndarray:
    """Load JPEG/PNG/WebP/HEIC bytes or path with EXIF orientation applied as BGR uint8."""
    src: io.BytesIO | Path = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else Path(data)
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA"):
            rgba = im.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            rgb = bg
        elif im.mode != "RGB":
            rgb = im.convert("RGB")
        else:
            rgb = im
        arr = np.asarray(rgb, dtype=np.uint8)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def rotate_bgr(img: np.ndarray, degrees: int) -> np.ndarray:
    """Rotate BGR image clockwise by 0, 90, 180, or 270 degrees."""
    angle = int(degrees) % 360
    if angle == 0:
        return img
    if angle == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if angle == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    if angle == 270:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    raise ValueError(f"Unsupported rotation angle: {degrees} (expected 0, 90, 180, or 270)")


def order_corners(pts: np.ndarray) -> np.ndarray:
    """Order 4 (x, y) points consistently as [TL, TR, BR, BL]."""
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)

    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()  # y - x
    idx_tl = int(np.argmin(s))
    idx_br = int(np.argmax(s))
    idx_tr = int(np.argmin(d))
    idx_bl = int(np.argmax(d))

    if len({idx_tl, idx_tr, idx_br, idx_bl}) == 4:
        return np.array([pts[idx_tl], pts[idx_tr], pts[idx_br], pts[idx_bl]], dtype=np.float32)

    # Fallback for heavily rotated quads: sort clockwise around centroid starting at TL.
    cx, cy = pts.mean(axis=0)
    angles = np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx)
    cw_order = pts[np.argsort(angles)]
    tl_pos = int(np.argmin(cw_order.sum(axis=1)))
    return np.roll(cw_order, -tl_pos, axis=0).astype(np.float32)


def _validate_and_normalize_quad(
    quad: np.ndarray, width: int, height: int, min_area_ratio: float = 0.05
) -> list[list[float]] | None:
    """Validate pixel-space quad (4, 2) and return normalized [TL, TR, BR, BL] list."""
    arr = np.asarray(quad, dtype=np.float32)
    if arr.shape != (4, 2) or not np.isfinite(arr).all():
        return None

    arr[:, 0] = np.clip(arr[:, 0], 0.0, float(width))
    arr[:, 1] = np.clip(arr[:, 1], 0.0, float(height))
    ordered = order_corners(arr)

    area = float(cv2.contourArea(ordered))
    if area < min_area_ratio * float(width * height):
        return None
    if not cv2.isContourConvex(ordered):
        return None

    norm = np.column_stack([ordered[:, 0] / float(width), ordered[:, 1] / float(height)])
    norm = np.clip(norm, 0.0, 1.0)
    return [[float(x), float(y)] for x, y in norm]


def _detect_opencv_quad(img_bgr: np.ndarray) -> list[list[float]] | None:
    """Fallback document quad detector using Canny + morphological close + contour approx."""
    h, w = img_bgr.shape[:2]
    max_dim = max(h, w)
    scale = min(1.0, 800.0 / float(max_dim))
    if scale < 1.0:
        small = cv2.resize(img_bgr, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))))
    else:
        small = img_bgr
    sh, sw = small.shape[:2]

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)

    median_val = float(np.median(blurred))
    low = max(10.0, 0.5 * median_val)
    high = min(250.0, max(low + 30.0, 1.5 * median_val))
    edges = cv2.Canny(blurred, low, high)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)
    closed = cv2.dilate(closed, kernel, iterations=1)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for cnt in contours:
        peri = cv2.arcLength(cnt, True)
        if peri <= 0:
            continue
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4:
            pts = approx.reshape(4, 2).astype(np.float32) / float(scale)
            norm = _validate_and_normalize_quad(pts, w, h)
            if norm is not None:
                return norm
    return None


def detect_corners(img_bgr: np.ndarray) -> tuple[list[list[float]], str]:
    """Detect document corners as normalized [TL, TR, BR, BL] coordinates in [0, 1].

    Returns (corners, method) where method is "docaligner" | "opencv" | "full-frame".
    """
    h, w = img_bgr.shape[:2]

    if is_docaligner_available():
        try:
            model = _get_docaligner()
            with _docaligner_lock:
                poly = model(img_bgr)
            if poly is not None and len(poly) == 4:
                norm = _validate_and_normalize_quad(poly, w, h)
                if norm is not None:
                    return norm, "docaligner"
        except Exception:
            pass

    opencv_norm = _detect_opencv_quad(img_bgr)
    if opencv_norm is not None:
        return opencv_norm, "opencv"

    return [list(pt) for pt in FULL_FRAME_CORNERS], "full-frame"


def warp_perspective(img_bgr: np.ndarray, norm_corners: list[list[float]]) -> np.ndarray:
    """Perspective-rectify img_bgr using normalized [TL, TR, BR, BL] corners."""
    pts_norm = np.asarray(norm_corners, dtype=np.float32).reshape(4, 2)
    unit_square = np.asarray(FULL_FRAME_CORNERS, dtype=np.float32)
    if np.all(np.abs(pts_norm - unit_square) <= 0.005):
        return img_bgr.copy()

    h, w = img_bgr.shape[:2]
    src = np.column_stack([pts_norm[:, 0] * float(w), pts_norm[:, 1] * float(h)])
    src = order_corners(src)

    tl, tr, br, bl = src
    width_top = float(np.linalg.norm(tr - tl))
    width_bottom = float(np.linalg.norm(br - bl))
    out_w = max(1, int(round(max(width_top, width_bottom))))

    height_left = float(np.linalg.norm(bl - tl))
    height_right = float(np.linalg.norm(br - tr))
    out_h = max(1, int(round(max(height_left, height_right))))

    dst = np.array(
        [[0.0, 0.0], [float(out_w - 1), 0.0], [float(out_w - 1), float(out_h - 1)], [0.0, float(out_h - 1)]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(
        img_bgr,
        matrix,
        (out_w, out_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
