"""High-level dual-stack document scanning pipeline."""

from __future__ import annotations

import io
import time
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from scanner.classical import process_classical
from scanner.detect import (
    FULL_FRAME_CORNERS,
    detect_corners,
    load_image_bgr,
    rotate_bgr,
    warp_perspective,
)
from scanner.neural import process_neural


@dataclass
class ScanOptions:
    stack: str = "classical"  # "classical" | "neural"
    auto_crop: bool = True
    corners: list[list[float]] | None = None
    rotation: int = 0
    # Classical options
    mode: str = "magic"  # "magic" | "grayscale" | "bw" | "raw"
    light_balance: float = 0.90
    shadow_strength: float = 0.85
    contrast: float = 1.15
    sharpen: float = 0.6
    # Neural options
    dewarp: bool = True
    unshadow: bool = True
    flatten_lighting: bool = True
    deblur: str = "bilateral"  # "none" | "bilateral" | "nafdpm"
    polish_white: bool = True
    # Encoding
    jpeg_quality: int = 92


@dataclass
class ScanResult:
    image_bytes: bytes
    media_type: str
    width: int
    height: int
    stack: str
    steps: list[str]
    detect_method: str
    corners_used: list[list[float]]
    elapsed_ms: float


def _expand_corners_margin(corners: list[list[float]], margin: float = 0.02) -> list[list[float]]:
    """Expand normalized quad outward from its centroid by `margin`, clamped to [0, 1]."""
    arr = np.asarray(corners, dtype=np.float32).reshape(4, 2)
    unit = np.asarray(FULL_FRAME_CORNERS, dtype=np.float32)
    if np.all(np.abs(arr - unit) <= 0.005):
        return corners
    centroid = arr.mean(axis=0, keepdims=True)
    expanded = centroid + (arr - centroid) * (1.0 + 2.0 * margin)
    expanded = np.clip(expanded, 0.0, 1.0)
    return [[float(x), float(y)] for x, y in expanded]


def _encode_output(img_bgr: np.ndarray, jpeg_quality: int) -> tuple[bytes, str]:
    """Encode BGR image to JPEG (or lossless PNG if jpeg_quality >= 100)."""
    if jpeg_quality >= 100:
        ok, buf = cv2.imencode(".png", img_bgr)
        if not ok:
            raise RuntimeError("Failed to encode PNG output")
        return buf.tobytes(), "image/png"

    quality = max(1, min(99, int(jpeg_quality)))
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    out = io.BytesIO()
    pil_img.save(out, format="JPEG", quality=quality, subsampling=0, dpi=(300, 300), optimize=True)
    return out.getvalue(), "image/jpeg"


def scan_image_bytes(raw_bytes: bytes, options: ScanOptions | None = None) -> ScanResult:
    """Run the full document scan pipeline on raw image bytes."""
    opts = options or ScanOptions()
    if opts.stack not in ("classical", "neural"):
        raise ValueError(f"Invalid stack {opts.stack!r}; expected 'classical' or 'neural'")

    t0 = time.perf_counter()
    img_bgr = load_image_bgr(raw_bytes)
    if opts.rotation:
        img_bgr = rotate_bgr(img_bgr, opts.rotation)

    if opts.corners is not None:
        corners_used = [[float(x), float(y)] for x, y in opts.corners]
        detect_method = "manual"
    elif opts.auto_crop:
        corners_used, detect_method = detect_corners(img_bgr)
    else:
        corners_used = [list(pt) for pt in FULL_FRAME_CORNERS]
        detect_method = "disabled"

    warp_corners = corners_used
    if opts.stack == "neural" and opts.dewarp:
        # Leave a small 2% margin around the page so UVDoc can see page boundaries cleanly.
        warp_corners = _expand_corners_margin(corners_used, margin=0.02)

    warped = warp_perspective(img_bgr, warp_corners)

    if opts.stack == "classical":
        processed, steps = process_classical(
            warped,
            mode=opts.mode,
            light_balance=opts.light_balance,
            shadow_strength=opts.shadow_strength,
            contrast=opts.contrast,
            sharpen=opts.sharpen,
        )
    else:
        processed, steps = process_neural(
            warped,
            dewarp=opts.dewarp,
            unshadow=opts.unshadow,
            flatten_lighting=opts.flatten_lighting,
            deblur=opts.deblur,
            polish_white=opts.polish_white,
        )

    out_h, out_w = processed.shape[:2]
    encoded_bytes, media_type = _encode_output(processed, opts.jpeg_quality)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    return ScanResult(
        image_bytes=encoded_bytes,
        media_type=media_type,
        width=out_w,
        height=out_h,
        stack=opts.stack,
        steps=steps,
        detect_method=detect_method,
        corners_used=corners_used,
        elapsed_ms=elapsed_ms,
    )
